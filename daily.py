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
from cards import THEMES, render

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
    # Only for publication services. Their failures must never trigger a new card.
    try:
        response = requests.request(method, url, timeout=40, allow_redirects=False, **kwargs)
    except requests.RequestException as exc:
        raise SystemExit(f"{label} 요청 실패 ({type(exc).__name__})") from None
    status = response.status_code
    if status in (402, 420, 429):
        halt(label + " 무료 한도 또는 호출 제한")
    if not 200 <= status < 300:
        raise SystemExit(f"{label} HTTP {status}")
    try:
        return response.json()
    except ValueError:
        raise SystemExit(f"{label} 응답을 JSON으로 읽을 수 없습니다.") from None

FALLBACK_MODEL = "gemini-3.5-flash-lite"
# Local preview only on this date. An explicit approved publish remains possible.
REVIEW_DATES = {"2026-12-21"}

class SkipGeneration(Exception):
    """Do not make additional Gemini calls on this run."""

def ask_gemini(model, prompt):
    if not env.get("GEMINI_KEY"):
        raise SkipGeneration("Gemini 키 없음")
    try:
        response = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers={"x-goog-api-key":env["GEMINI_KEY"]},
            json={"contents":[{"parts":[{"text":prompt}]}],
                  "generationConfig":{"responseMimeType":"application/json"}},
            timeout=(8, 45), allow_redirects=False)
    except requests.RequestException as exc:
        raise ValueError(type(exc).__name__) from None
    status = response.status_code
    if status in (401, 402, 403, 420, 429):
        raise SkipGeneration(f"Gemini HTTP {status}")
    if not 200 <= status < 300:
        raise ValueError(f"HTTP {status}")
    return response.json()

def normalized(value):
    return re.sub(r"[^\w]","",unicodedata.normalize("NFKC",value).casefold())

def generate(model):
    previous=[r["card"] for r in history.values() if isinstance(r,dict) and "card" in r]
    keys=["question_en","question_ko"]
    guide = Path(__file__).with_name("QUESTION_GUIDE.md").read_text(encoding="utf-8")
    prompt = (guide + "\n오늘의 분야: " + THEMES[today.weekday()][0].replace("\n", " / ")
              + "\n오늘 분야의 기준을 따라 새 질문을 작성한다. "
              + "JSON 객체만 출력한다. 문자열 필드: " + ", ".join(keys)
              + ". 캡션은 생성하지 않는다. hashtags는 한영 해시태그 3~5개의 배열이다. "
              + "이미 사용한 다음 질문과 논점이 겹치지 않게 한다: "
              + json.dumps([c["question_en"] for c in previous[-90:]], ensure_ascii=False))
    result = ask_gemini(model, prompt)
    data = json.loads(result["candidates"][0]["content"]["parts"][-1]["text"])
    return checked_card(data)

def checked_card(card, day=None, *, check_history=True):
    if not isinstance(card,dict):
        raise ValueError("질문 형식 오류")
    keys = ("question_en", "question_ko")
    for k,pattern in zip(keys, (r"[A-Za-z]",r"[가-힣]")):
        value = card.get(k)
        if not isinstance(value,str) or not re.search(pattern,value) or len(value)>250:
            raise ValueError("질문 또는 번역 확인 필요")
    tags = card.get("hashtags")
    if not isinstance(tags,list) or not 3<=len(tags)<=5 or not all(
            isinstance(tag,str) and re.fullmatch(r"#\w+",tag) for tag in tags):
        raise ValueError("해시태그 형식 오류")
    for record in (history.values() if check_history else ()):
        if not isinstance(record,dict) or "card" not in record:
            continue
        old = record["card"]
        if card.get("id") and card["id"] == old.get("reserve_id"):
            raise ValueError("이미 사용한 예비 질문")
        for k in keys:
            if SequenceMatcher(None,normalized(old[k]),normalized(card[k])).ratio()>=0.82:
                raise ValueError("이전 질문과 유사하여 제외")
    return {k:card[k] for k in (*keys,"hashtags")} | {"date":day or key}

def reserves():
    try:
        bank = json.loads(env.get("TN_RESERVE_V1",""))
    except ValueError:
        raise SystemExit("예비 질문 설정을 확인하세요.") from None
    if not isinstance(bank,dict):
        raise SystemExit("예비 질문 묶음 형식 오류")
    return bank

def check_reserves():
    from datetime import timedelta
    from tempfile import TemporaryDirectory
    bank = reserves()
    ids, texts = set(), set()
    with TemporaryDirectory() as tmp:
        for n in range(7):
            bucket = bank[str(n)]
            if len(bucket)!=10:
                raise SystemExit("요일별 10개가 필요합니다.")
            day = today + timedelta(days=n-today.weekday())
            for row in bucket:
                if row["id"] in ids or not row["id"].startswith(f"v1-{n+1}-"):
                    raise SystemExit("중복 또는 잘못된 질문 ID")
                ids.add(row["id"])
                # A used question is still valid inventory for this offline check.
                card = checked_card(row, day.isoformat(), check_history=False)
                for k in ("question_ko","question_en"):
                    value=normalized(card[k])
                    if value in texts:
                        raise SystemExit("동일 문장 중복")
                    texts.add(value)
                render(card,Path(tmp)/"card.jpg")
                finish_slides(Path(tmp),card)
            print(f"요일 {n+1}: 예비 질문 10개, 카드 20장 렌더링 완료")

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

def make_slides(target, card):
    render(card,target/"card.jpg")
    finish_slides(target,card)
    return card

def create_card(target):
    # At most three calls in total, leaving time for the carousel within 8 min.
    primary = env.get("GEMINI_MODEL","").strip()
    models = []
    if re.fullmatch(r"gemini-[a-z0-9.-]+",primary):
        models.extend([primary,primary])
    if FALLBACK_MODEL != primary:
        models.append(FALLBACK_MODEL)
    for i,model in enumerate(models):
        if i and model == models[i-1]:
            time.sleep(5)
        try:
            card = generate(model)
            card["source_model"] = model
            return make_slides(target,card)
        except SkipGeneration as exc:
            print(f"{exc}. 이번 실행은 추가 호출 없이 예비 질문을 사용합니다.",flush=True)
            break
        except (ValueError,KeyError,TypeError,IndexError,AttributeError) as exc:
            # No raw model replies or authentication headers in public logs.
            detail = str(exc) if re.fullmatch(r"HTTP [0-9]{3}|ReadTimeout|ConnectTimeout|ConnectionError",str(exc)) else type(exc).__name__
            print(f"Gemini {model} ({i+1}/{len(models)}) {detail}",flush=True)
    n = today.weekday()
    bucket = reserves().get(str(n),[])
    for row in bucket:
        if not isinstance(row,dict) or not str(row.get("id","")).startswith(f"v1-{n+1}-"):
            continue
        try:
            card = checked_card(row)
            card["reserve_id"] = row["id"]
            make_slides(target,card)
        except ValueError:
            continue
        print(f"예비 질문 선택: {card['reserve_id']}",flush=True)
        return card
    raise SystemExit("해당 요일의 미사용 예비 질문이 없습니다. 보충 후 재시도하세요.")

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
    if mode == "check_reserve":
        return check_reserves()
    if mode == "daily" and key in REVIEW_DATES:
        print("오늘은 수동 승인 대기 중입니다.")
        return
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
