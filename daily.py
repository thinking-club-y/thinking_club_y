import hashlib
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path
from zoneinfo import ZoneInfo
import requests
from cards import THEMES, QuestionTooLong, render

env = os.environ
ledger = Path("history.json")
history = json.loads(ledger.read_text())
today = datetime.now(ZoneInfo("Europe/Oslo")).date()
key = today.isoformat()
folder = Path("editions") / key
def save(message):
    ledger.write_text(json.dumps(history, ensure_ascii=False, indent=2)+"\n")
    for args in (["add","history.json","editions"],["commit","-m",message],["push","origin","HEAD:"+env["DEFAULT_BRANCH"]]):
        subprocess.run(["git",*args],check=True)

def halt(message):
    history["_paused"] = message
    save("Pause automation for review")
    raise SystemExit(message)

def api(label, method, url, **kwargs):
    attempts = 3 if label == "Gemini" else 1
    timeout = (10, 75) if label == "Gemini" else 40
    for attempt in range(1, attempts + 1):
        try:
            response = requests.request(method, url, timeout=timeout, allow_redirects=False, **kwargs)
        except requests.RequestException as exc:
            # Some exception messages contain headers. Log only the exception type.
            reason = type(exc).__name__
            transient = isinstance(exc, (requests.ConnectionError, requests.Timeout))
            if not transient or attempt == attempts:
                raise SystemExit(f"{label} 요청 실패 ({reason}, {attempt}회 시도)") from None
        else:
            status = response.status_code
            if status in (402, 420, 429):
                halt(label + " 무료 한도 또는 호출 제한")
            if 200 <= status < 300:
                try:
                    return response.json()
                except ValueError:
                    raise SystemExit(f"{label} 응답을 JSON으로 읽을 수 없습니다.") from None
            reason = f"HTTP {status}"
            if status not in (502, 503, 504) or attempt == attempts:
                raise SystemExit(f"{label} {reason} ({attempt}회 시도)")
        delay = 15 * attempt
        print(f"{label} {reason}. {delay}초 후 재시도합니다.", flush=True)
        time.sleep(delay)

def normalized(value):
    return re.sub(r"[^\w]","",unicodedata.normalize("NFKC",value).casefold())
def generate(previous_draft=None):
    previous=[r["card"] for r in history.values() if isinstance(r,dict) and "card" in r]
    keys=["question_en","question_ko"]
    guide = Path(__file__).with_name("QUESTION_GUIDE.md").read_text(encoding="utf-8")
    prompt = (guide + "\n오늘의 분야: " + THEMES[today.weekday()][0].replace("\n", " / ")
              + "\n오늘 분야의 기준을 따라 새 질문을 작성한다. "
              + "JSON 객체만 출력한다. 문자열 필드: " + ", ".join(keys)
              + ". 캡션은 생성하지 않는다. hashtags는 한영 해시태그 3~5개의 배열이다. "
              + "이미 사용한 다음 질문과 논점이 겹치지 않게 한다: "
              + json.dumps([c["question_en"] for c in previous[-90:]], ensure_ascii=False))
    if previous_draft:
        prompt += (" Edit this draft to fit a smaller space. Keep the same premise and question, "
                   "remove only redundant wording, and keep captions aligned: "
                   + json.dumps(previous_draft, ensure_ascii=False))
    model=env["GEMINI_MODEL"]
    if not re.fullmatch(r"gemini-[a-z0-9.-]+",model):
        raise ValueError("모델 이름 확인")
    result=api("Gemini","POST",f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
               headers={"x-goog-api-key":env["GEMINI_KEY"]},json={"contents":[{"parts":[{"text":prompt}]}],
               "generationConfig":{"responseMimeType":"application/json"}})
    card=json.loads(result["candidates"][0]["content"]["parts"][-1]["text"])
    for k in keys:
        if not isinstance(card[k],str) or not card[k].strip() or len(card[k])>500:
            raise ValueError("질문 형식 오류")
    if not all(re.search(pattern,card[k]) for k,pattern in zip(keys,["[A-Za-z]","[가-힣]"])):
        raise ValueError("번역 확인 필요")
    if not isinstance(card["hashtags"],list) or not 3<=len(card["hashtags"])<=5 or not all(re.fullmatch(r"#\w+",s) for s in card["hashtags"]):
        raise ValueError("해시태그 형식 오류")
    for old in previous:
        for k in keys[:2]:
            if SequenceMatcher(None,normalized(old[k]),normalized(card[k])).ratio()>=0.82:
                raise ValueError("이전 질문과 유사하여 중단")
    return {k:card[k] for k in [*keys,"hashtags"]} | {"date":key}

CAPTION_KO = "언제부턴가 한 가지 질문을 오래 생각하는 게 어려워졌어요. 다시 깊이 생각하고 싶어 Thinking Note를 시작했어요. 같은 질문이 여러분에겐 어떻게 다가왔는지, 댓글로 들려주세요."
CAPTION_EN = "I started Thinking Note when I realized how rarely I sat with a question long enough to think it through. I’m curious where today’s question takes you. Share your thoughts in the comments."
INVITE_EN = "What came to mind as you read this question? Share your thoughts in the comments."
INVITE_KO = "이 질문을 읽고 어떤 생각이 떠올랐나요? 댓글로 들려주세요."

def post_caption(card):
    return "\n\n".join([CAPTION_KO, CAPTION_EN, " ".join(card["hashtags"])])

def finish_slides(target, card):
    card.update(caption_ko=CAPTION_KO, caption_en=CAPTION_EN)
    invite = dict(card, question_en=INVITE_EN, question_ko=INVITE_KO)
    invite.pop("fixedLines", None)
    render(invite, target/"invite.jpg")
    (target/"caption.txt").write_text(post_caption(card), encoding="utf-8")
    (target/"card.json").write_text(json.dumps([card, invite], ensure_ascii=False, indent=2))

def cloud_url(filename):
    base="https://api.cloudinary.com/v1_1/"+env["CLOUD_NAME"]
    usage=api("Cloudinary","GET",base+"/usage",auth=(env["CLOUD_KEY"],env["CLOUD_SECRET"]))
    credits=usage.get("credits",{})
    if (usage.get("plan","").lower()!="free" or not isinstance(credits.get("usage"),(float,int))
        or not isinstance(credits.get("limit"),(float,int)) or not 0<=credits["usage"]<0.9*credits["limit"]):
        halt("Cloudinary 무료 플랜 또는 90% 여유 기준 확인")
    digest = hashlib.sha256((folder/filename).read_bytes()).hexdigest()[:16]
    data={"public_id":f"thinking-note/{key}-{Path(filename).stem}-{digest}","timestamp":str(int(time.time())),"overwrite":"false"}
    signed="&".join(f"{k}={data[k]}" for k in sorted(data))
    data.update(signature=hashlib.sha1((signed+env["CLOUD_SECRET"]).encode()).hexdigest(),api_key=env["CLOUD_KEY"])
    with (folder/filename).open("rb") as image:
        return api("Cloudinary","POST",base+"/image/upload",files={"file":image},data=data)["secure_url"]

def create_card(target):
    card=generate()
    try:
        render(card,target/"card.jpg")
    except QuestionTooLong:
        print("질문 공간을 초과해 짧은 질문으로 한 번 다시 생성합니다.", flush=True)
        card=generate(previous_draft=card)
        render(card,target/"card.jpg")
    finish_slides(target, card)
    return card

def instagram_settings():
    version = env.get("IG_VERSION", "").strip().lower()
    account = env.get("IG_ID", "").strip()
    errors = []
    if not version:
        errors.append("IG_VERSION 누락: GitHub Actions의 Variables에서 설정하세요.")
    elif not re.fullmatch(r"v?[0-9]+\.[0-9]+", version):
        errors.append("IG_VERSION 형식 오류: Variables에 Meta 버전만 입력하세요 (예: v26.0).")
    if not account:
        errors.append("IG_ID 누락: GitHub Actions의 Secrets에서 설정하세요.")
    elif not re.fullmatch(r"[0-9]+", account):
        errors.append("IG_ID 형식 오류: Secret에는 Instagram 계정의 숫자 ID만 입력하세요.")
    if errors:
        raise SystemExit("\n".join(errors))
    return "v" + version.removeprefix("v"), account

def instagram_base(version, account, headers):
    # Identify the token's API family using only account lookups.
    for host in ("graph.facebook.com", "graph.instagram.com"):
        base = f"https://{host}/{version}/"
        response = requests.get(base + account, headers=headers,
                                params={"fields": "id,username"}, timeout=30,
                                allow_redirects=False)
        if response.status_code in (400, 401, 403):
            try:
                error = response.json().get("error", {})
            except ValueError:
                error = {}
            code = error.get("code")
            subcode = error.get("error_subcode")
            print(f"IG lookup {host}: HTTP {response.status_code}, Meta code={code}, subcode={subcode}", flush=True)
            continue
        if response.status_code in (402, 420, 429):
            halt("Instagram 무료 한도 또는 호출 제한")
        if response.status_code != 200:
            raise SystemExit(f"Instagram 계정 확인 HTTP {response.status_code}")
        data = response.json()
        if str(data.get("id")) == account and data.get("username"):
            return base
    raise SystemExit("Instagram 계정 조회 실패. IG_ID와 IG_TOKEN의 계정, 권한, 만료 여부를 확인하세요.")

def container_status(base, container, header):
    return api("IG status", "GET", base + container, headers=header,
               params={"fields": "status_code"})["status_code"]

def wait_ready(base, container, header):
    for attempt in range(6):
        status = container_status(base, container, header)
        if status=="FINISHED":
            break
        if status!="IN_PROGRESS":
            raise ValueError("컨테이너 상태 "+status)
        time.sleep(10)
    else:
        raise ValueError("처리 대기 시간 초과")

def run(mode):
    if mode == "daily" and datetime.now(ZoneInfo("Europe/Oslo")).hour < 8:
        return
    if "_paused" in history:
        raise SystemExit("운영 일시중지. history.json 확인")
    if env.get("FREE_CONFIRMED")!="YES":
        raise SystemExit("무료 계정 설정 확인 필요")
    folder.mkdir(parents=True,exist_ok=True)
    if mode == "sample":
        target = Path("sample-preview")
        target.mkdir(exist_ok=True)
        create_card(target)
        return
    entry=history.get(key)
    if entry and entry["state"] in ("published","publishing"):
        if entry["state"]=="publishing":
            if mode != "daily" or env.get("PUBLISH_APPROVED") != "YES":
                raise SystemExit("게시 결과 불명. Instagram 피드와 컨테이너 확인")
            version, account = instagram_settings()
            header = {"Authorization": "Bearer " + env["IG_TOKEN"]}
            base = instagram_base(version, account, header)
            status = container_status(base, entry["container"], header)
            if status == "PUBLISHED":
                entry["state"] = "published"
                save("Confirm previous Instagram publication " + key)
            elif status in ("ERROR", "EXPIRED"):
                entry.pop("container")
                entry["state"] = "draft"
                save("Prepare failed carousel for retry " + key)
                return run(mode)
            else:
                raise SystemExit("게시 결과 확인 대기 중. 중복 방지를 위해 재게시 보류")
        return
    if mode=="publish" and not entry:
        raise SystemExit("오늘의 preview를 먼저 실행하세요.")
    if not entry:
        card=create_card(folder)
        entry=history[key]={"state":"draft","card":card,"format":"carousel"}
        save("Save reviewed content candidate "+key)
    elif entry.get("format") != "carousel":
        finish_slides(folder, entry["card"])
        entry.pop("container", None)
        entry["format"] = "carousel"
        save("Prepare two-slide draft "+key)
    if mode=="preview":
        return
    if mode not in ("preflight","daily","publish"):
        raise ValueError("실행 모드 오류")
    if mode in ("daily","publish") and env.get("PUBLISH_APPROVED")!="YES":
        raise SystemExit("실제 발행 승인 필요")
    version, account = instagram_settings()
    header={"Authorization":"Bearer "+env["IG_TOKEN"]}
    base=instagram_base(version,account,header)
    user=base+account
    if "container" in entry and mode == "daily":
        status = container_status(base, entry["container"], header)
        if status in ("ERROR", "EXPIRED"):
            entry.pop("container")
    if "container" not in entry:
        children = []
        for filename in ("card.jpg", "invite.jpg"):
            url = cloud_url(filename)
            child = api("IG slide","POST",user+"/media",headers=header,
                        data={"image_url":url,"is_carousel_item":"true"})["id"]
            wait_ready(base, child, header)
            children.append(child)
        entry["container"] = api("IG carousel","POST",user+"/media",headers=header,
                                 data={"media_type":"CAROUSEL","children":",".join(children),
                                       "caption":post_caption(entry["card"])})["id"]
        save("Save unpublished container "+key)
    wait_ready(base, entry["container"], header)
    if mode=="preflight":
        print("게시 전 테스트 성공: Instagram 이미지 처리 FINISHED · 피드 게시 호출 없음")
        return
    entry["state"]="publishing"
    save("Reserve publication "+key)
    entry["media_id"]=api("IG publish","POST",user+"/media_publish",headers=header,data={"creation_id":entry["container"]})["id"]
    entry["state"]="published"
    save("Record publication "+key)

if __name__=="__main__":
    try:
        run(sys.argv[1])
    except requests.RequestException:
        raise SystemExit("네트워크 오류. 이력 상태 확인 후 재시도")
