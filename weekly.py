"""Isolated Thinking Note editorial publisher. Never touch daily history or Gemini."""
import json, base64, hashlib, os, sys, time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import requests
from weekly_box import recipient, unpack

E=os.environ
KST=ZoneInfo("Asia/Seoul")
REPO="https://api.github.com/repos/thinking-club-y/thinking_club_y"
def now():
    return datetime.now(KST)

def call(method,url,missing=False,**kw):
    r=requests.request(method,url,timeout=(6,30),allow_redirects=False,**kw)
    if missing and r.status_code==404:
        return None
    if not 200<=r.status_code<300:
        raise RuntimeError("HTTP "+str(r.status_code))
    return r.json()

def gh(method,path,**kw):
    return call(method,REPO+path,headers={"Authorization":"Bearer "+E["GH_TOKEN"]},**kw)

def initialize():
    pub=recipient().public_key().public_bytes_raw().hex()+"\n"
    path="/contents/weekly/recipient.pub"
    old=gh("GET",path,missing=True)
    if old and base64.b64decode(old["content"]).decode()==pub:
        return
    if old:
        raise RuntimeError("Key changed: re-approve pending files before rotating")
    gh("PUT",path,json={"message":"Initialize weekly public encryption key","branch":"main",
                        "content":base64.b64encode(pub.encode()).decode()})

def account():
    uid=E["IG_ID"].strip()
    if not uid.isdigit():
        raise ValueError("account")
    headers={"Authorization":"Bearer "+E["IG_TOKEN"]}
    for host in ("graph.instagram.com","graph.facebook.com"):
        base="https://"+host+"/v"+E["IG_VERSION"].strip().removeprefix("v")+"/"
        try:
            me=call("GET",base+uid,headers=headers,params={"fields":"id,username"})
        except RuntimeError:
            continue
        if str(me["id"])==uid and me["username"].lower()=="thinking_note_y":
            return base,uid,headers
        raise RuntimeError("Unexpected Instagram account")
    raise RuntimeError("Unable to verify @thinking_note_y")

def upload(data,day,index):
    root="https://api.cloudinary.com/v1_1/"+E["CLOUD_NAME"]
    usage=call("GET",root+"/usage",auth=(E["CLOUD_KEY"],E["CLOUD_SECRET"]))
    c=usage["credits"]
    if usage["plan"].lower()!="free" or not 0<=c["usage"]<.90*c["limit"]:
        raise RuntimeError("Cloudinary free tier check")
    name=f"thinking-note/weekly-{day}-{index}-"+hashlib.sha256(data).hexdigest()[:24]
    fields={"public_id":name,"timestamp":str(int(time.time())),"overwrite":"false"}
    signed="&".join(f"{k}={fields[k]}" for k in sorted(fields))
    fields.update(signature=hashlib.sha1((signed+E["CLOUD_SECRET"]).encode()).hexdigest(),api_key=E["CLOUD_KEY"])
    return call("POST",root+"/image/upload",files={"file":("slide.jpg",data,"image/jpeg")},data=fields)["secure_url"]

def ready(base,ident,headers):
    for _ in range(24):
        state=call("GET",base+ident,headers=headers,params={"fields":"status_code"})["status_code"]
        if state=="FINISHED":
            return
        if state!="IN_PROGRESS":
            break
        time.sleep(5)
    raise RuntimeError("Container unavailable")

def marker(day,state):
    return "tags/tn-weekly-"+day+"-"+state

def mark(day,state):
    gh("POST","/git/refs",json={"ref":"refs/"+marker(day,state),"sha":E["GITHUB_SHA"]})

def current(day,digest):
    # Compare the approved blob to main, even if the runner checked out an earlier commit.
    meta=gh("GET","/contents/weekly/approved/"+day+".box",params={"ref":"main"},missing=True)
    return bool(meta and meta["sha"]==digest)

def run():
    if E.get("GITHUB_REF")!="refs/heads/main":
        return
    recovery = (E["GITHUB_EVENT_NAME"]=="push" and now().date().isoformat()=="2027-01-02"
                and E.get("GITHUB_RUN_ATTEMPT")=="1" and E.get("GITHUB_EVENT_PATH")
                and json.loads(Path(E["GITHUB_EVENT_PATH"]).read_text()).get("head_commit",{}).get("message","").strip()=="Handle delayed weekly runners and recover approved Jan 2 carousel once"
                and json.loads(Path(E["GITHUB_EVENT_PATH"]).read_text()).get("before")=="6fc5a463d7fd43965a9b455592ae031201cac7fc")
    if E["GITHUB_EVENT_NAME"]!="schedule" and not recovery:
        initialize()
        account()
        print("Key and account verified. No publication.")
        return
    if E.get("ENABLED")!="YES" or E.get("FREE_CONFIRMED")!="YES":
        print("Weekly publishing disabled by configuration")
        return
    t=now()
    day=t.date().isoformat()
    target=t.replace(hour=20,minute=0,second=0,microsecond=0)
    path=Path("weekly/approved")/(day+".box")
    grace = 3600 if recovery else 1200
    if t.weekday() not in (2,5) or not path.is_file():
        print("No approved weekly carousel",day)
        return
    for status in ("published","reserved"):
        if gh("GET","/git/ref/"+marker(day,status),missing=True):
            print("Weekly slot already marked",day,status)
            return
    if not -1800 <= (t-target).total_seconds() < grace:
        raise RuntimeError("Outside weekly publication window")
    print("Approved slot",day,"start offset seconds",int((t-target).total_seconds()))
    data=path.read_bytes()
    digest=hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
    if recovery and digest!="6f2d4374f64c08d8adc0bdcaa528b544e91bf577":
        raise RuntimeError("Unexpected recovery payload")
    if not current(day,digest):
        print("Approval withdrawn or replaced")
        return
    caption,slides=unpack(day,data)
    base,uid,headers=account()
    user=base+uid
    if recovery:
        recent=call("GET",user+"/media",headers=headers,params={"fields":"id,caption,media_type","limit":25})["data"]
        if not isinstance(recent,list):
            raise RuntimeError("Recent media unavailable")
        for post in recent:
            if post.get("media_type")=="CAROUSEL_ALBUM" and "".join(post.get("caption","").split())=="".join(caption.split()):
                mark(day,"published")
                print("Verified existing carousel",day)
                return
        print("No matching recent carousel",day)
    children=[]
    for i,slide in enumerate(slides):
        if (now()-target).total_seconds()>=grace:
            raise RuntimeError("Weekly preparation deadline exceeded")
        if not current(day,digest):
            return
        url=upload(slide,day,i)
        child=call("POST",user+"/media",headers=headers,data={"image_url":url,"is_carousel_item":"true"})["id"]
        ready(base,child,headers)
        children.append(child)
    container=call("POST",user+"/media",headers=headers,data={"media_type":"CAROUSEL",
        "children":",".join(children),"caption":caption})["id"]
    ready(base,container,headers)
    time.sleep(max(0,(target-now()).total_seconds()-5))
    if not current(day,digest):
        return
    time.sleep(max(0,(target-now()).total_seconds()))
    if not 0<=(now()-target).total_seconds()<grace:
        raise RuntimeError("Missed slot")
    # Atomic create. Even an ambiguous network result must never trigger a second publish.
    mark(day,"reserved")
    if not current(day,digest) or not 0<=(now()-target).total_seconds()<grace:
        raise RuntimeError("Cancelled or missed slot")
    result=call("POST",user+"/media_publish",headers=headers,data={"creation_id":container})
    if not result.get("id"):
        raise RuntimeError("Unconfirmed publishing result")
    mark(day,"published")
    print("Confirmed weekly publication",day)

if __name__=="__main__":
    try:
        run()
    except Exception as exc:
        # Never dump signed URLs, responses, captions, headers or access tokens.
        print("Weekly job stopped:",type(exc).__name__,str(exc) if type(exc) is RuntimeError else "")
        sys.exit(1)
