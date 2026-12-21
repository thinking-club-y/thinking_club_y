"""Offline regression tests. No network, no edits to the ledger."""
import json
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import daily


def sample(i):
    return dict(question_ko="가나다라마바사"[i] + "일까요?", question_en=(
        "Who pays?", "Is sharing fair?", "Why wait?", "When should we vote?",
        "Where can I sit?", "How much is enough?", "What do we value?"
    )[i], hashtags=["#Test", "#Thought", "#Questions"])


def response(status, card=None):
    reply = Mock(status_code=status)
    reply.json.return_value = {"candidates": [{"content": {"parts": [{"text": json.dumps(card)}]}}]}
    return reply


class FallbackTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.target = Path(tmp.name)
        bank = {str(i): [dict(sample(i), id=f"v1-{i+1}-01")] for i in range(7)}
        bank["0"].append(dict(sample(2), id="v1-1-02"))
        self.start(patch.dict(daily.env, dict(GEMINI_MODEL="gemini-test", GEMINI_KEY="test",
                                             FREE_CONFIRMED="YES", TN_RESERVE_V1=json.dumps(bank)), clear=True))
        self.start(patch.multiple(daily, history={}, today=date(2026,12,21), key="2026-12-21",
                                  folder=self.target))
        self.start(patch.object(daily.time, "sleep"))
        self.start(patch.object(daily, "render"))
        self.start(patch.object(daily, "save"))
        self.start(patch.object(daily, "instagram_settings", side_effect=AssertionError("Unexpected IG request")))
        self.post = self.start(patch.object(daily.requests, "post", return_value=response(503)))

    def start(self, patcher):
        self.addCleanup(patcher.stop)
        return patcher.start()

    def test_primary_then_alternate(self):
        self.post.side_effect = [response(503), daily.requests.ReadTimeout(), response(200, sample(4))]
        result = daily.create_card(self.target)
        self.assertEqual(result["source_model"], daily.FALLBACK_MODEL)
        self.assertIn(daily.FALLBACK_MODEL, self.post.call_args.args[0])
        self.assertEqual(3, self.post.call_count)

    def test_weekday_and_no_reuse(self):
        self.assertEqual("v1-1-01",daily.create_card(self.target)["reserve_id"])
        daily.history["old"] = {"card": sample(0)}
        self.assertEqual("v1-1-02",daily.create_card(self.target)["reserve_id"])
        daily.history["used"] = {"card":dict(sample(4),reserve_id="v1-1-02")}
        with self.assertRaisesRegex(SystemExit,"보충"):
            daily.create_card(self.target)
        daily.today = date(2026,12,22)
        self.assertEqual("v1-2-01",daily.create_card(self.target)["reserve_id"])

    def test_quota_and_same_day_retry(self):
        self.post.return_value = response(429)
        daily.run("preview")
        daily.run("preview")
        self.assertEqual(1,self.post.call_count)
        self.assertNotIn("_paused",daily.history)
        self.assertEqual(daily.history[daily.key]["state"],"draft")

    def test_bad_model_data(self):
        self.post.return_value = response(200, {})
        self.assertEqual("v1-1-01",daily.create_card(self.target)["reserve_id"])

    def test_review_hold_and_published(self):
        daily.run("daily")
        daily.history[daily.key] = {"state":"published"}
        daily.run("publish")
        self.post.assert_not_called()

    def test_publish_guard(self):
        daily.run("preview")
        with self.assertRaisesRegex(SystemExit,"승인"):
            daily.run("publish")
