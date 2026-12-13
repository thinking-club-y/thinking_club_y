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
    attempts = 2 if label == "Gemini" else 1
    timeout = (10, 120) if label == "Gemini" else 40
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
        delay = 5 * attempt
        print(f"{label} {reason}. {delay}초 후 재시도합니다.", flush=True)
        time.sleep(delay)

def normalized(value):
    return re.sub(r"[^\w]","",unicodedata.normalize("NFKC",value).casefold())
def generate(previous_draft=None):
    previous=[r["card"] for r in history.values() if isinstance(r,dict) and "card" in r]
    keys=["question_en","question_ko","caption_en","caption_ko"]
    prompt=("Write one self-contained open-ended humanities discussion question for "+THEMES[today.weekday()][0]+
            ". Frame a tension between defensible interpretations, or ask under what conditions two things are linked. Invite reasoning in everyday language. Style references only, never repeat: 예술 작품의 가치는 창작자의 의도에서 비롯되는가, 감상자의 해석에서 비롯되는가? 경제성장과 개인의 행복은 비례하는가? Avoid yes/no trivia and forced binaries. Natural equivalent Korean and English. Each caption invites a specific example in comments. "
            "Return only JSON with string fields "+", ".join(keys)+" and hashtags (3 to 5 Korean/English #tags). "
            "Avoid repeating these topics: "+json.dumps([c["question_en"] for c in previous[-90:]],ensure_ascii=False))
    prompt += (" Put logical clarity first. Give the reader enough context to see why the question arises. "
               "Use a concrete situation or a clear condition where helpful. Do not assume that two "
               "possibilities exclude each other, or that one thing causes another without support. "
               "Before answering, check that both translations ask the same question with the same "
               "premise and that a reader can reasonably defend different answers. Each language "
               "has space for up to 250 characters, including spaces; use only what the thought needs.")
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
            raise ValueError("질문 또는 캡션 형식 오류")
    if not all(re.search(pattern,card[k]) for k,pattern in zip(keys,["[A-Za-z]","[가-힣]","[A-Za-z]","[가-힣]"])):
        raise ValueError("번역 확인 필요")
    if not isinstance(card["hashtags"],list) or not 3<=len(card["hashtags"])<=5 or not all(re.fullmatch(r"#\w+",s) for s in card["hashtags"]):
        raise ValueError("해시태그 형식 오류")
    for old in previous:
        for k in keys[:2]:
            if SequenceMatcher(None,normalized(old[k]),normalized(card[k])).ratio()>=0.82:
                raise ValueError("이전 질문과 유사하여 중단")
    return {k:card[k] for k in [*keys,"hashtags"]} | {"date":key}

def cloud_url():
    base="https://api.cloudinary.com/v1_1/"+env["CLOUD_NAME"]
    usage=api("Cloudinary","GET",base+"/usage",auth=(env["CLOUD_KEY"],env["CLOUD_SECRET"]))
    credits=usage.get("credits",{})
    if (usage.get("plan","").lower()!="free" or not isinstance(credits.get("usage"),(float,int))
        or not isinstance(credits.get("limit"),(float,int)) or not 0<=credits["usage"]<0.9*credits["limit"]):
        halt("Cloudinary 무료 플랜 또는 90% 여유 기준 확인")
    data={"public_id":"thinking-note/"+key,"timestamp":str(int(time.time())),"overwrite":"false"}
    signed="&".join(f"{k}={data[k]}" for k in sorted(data))
    data.update(signature=hashlib.sha1((signed+env["CLOUD_SECRET"]).encode()).hexdigest(),api_key=env["CLOUD_KEY"])
    with (folder/"card.jpg").open("rb") as image:
        return api("Cloudinary","POST",base+"/image/upload",files={"file":image},data=data)["secure_url"]

def run(mode):
    if "_paused" in history:
        raise SystemExit("운영 일시중지. history.json 확인")
    if env.get("FREE_CONFIRMED")!="YES":
        raise SystemExit("무료 계정 설정 확인 필요")
    folder.mkdir(parents=True,exist_ok=True)
    entry=history.get(key)
    if entry and entry["state"] in ("published","publishing"):
        if entry["state"]=="publishing":
            raise SystemExit("게시 결과 불명. Instagram 피드와 컨테이너 확인")
        return
    if mode=="publish" and not entry:
        raise SystemExit("오늘의 preview를 먼저 실행하세요.")
    if not entry:
        card=generate()
        try:
            render(card,folder/"card.jpg")
        except QuestionTooLong:
            print("질문 공간을 초과해 짧은 질문으로 한 번 다시 생성합니다.", flush=True)
            card=generate(previous_draft=card)
            render(card,folder/"card.jpg")
        (folder/"card.json").write_text(json.dumps([card],ensure_ascii=False,indent=2))
        entry=history[key]={"state":"draft","card":card}
        save("Save reviewed content candidate "+key)
    if mode=="preview":
        return
    if mode not in ("preflight","daily","publish"):
        raise ValueError("실행 모드 오류")
    if mode in ("daily","publish") and env.get("PUBLISH_APPROVED")!="YES":
        raise SystemExit("실제 발행 승인 필요")
    version=env["IG_VERSION"]
    if not re.fullmatch(r"v\d+\.\d+",version) or not env["IG_ID"].isdigit():
        raise ValueError("Instagram 버전 또는 ID 확인")
    base=f"https://graph.instagram.com/{version}/"
    user=base+env["IG_ID"]
    header={"Authorization":"Bearer "+env["IG_TOKEN"]}
    if "container" not in entry:
        card=entry["card"]
        caption="\n\n".join([card["question_en"],card["question_ko"],card["caption_en"],card["caption_ko"]," ".join(card["hashtags"])])
        url=cloud_url()
        entry["container"]=api("IG media","POST",user+"/media",headers=header,data={"image_url":url,"caption":caption})["id"]
        save("Save unpublished container "+key)
    for attempt in range(6):
        status=api("IG status","GET",base+entry["container"],headers=header,params={"fields":"status_code"})["status_code"]
        if status=="FINISHED":
            break
        if status!="IN_PROGRESS":
            raise ValueError("컨테이너 상태 "+status)
        time.sleep(10)
    else:
        raise ValueError("처리 대기 시간 초과")
    if mode=="preflight":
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
