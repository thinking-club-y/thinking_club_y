import json
import re
import sys
from functools import lru_cache
from datetime import date
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont

THEMES = [('Economics', '#082C52', '#FFE500'), ('Psychology', '#F395B2', '#00534F'), ('History', '#795C45', '#CEFF30'), ('Science\nTechnology', '#009CB8', '#F6FF00'), ('Philosophy', '#59418C', '#FFB800'), ('Politics\nGlobal Affairs', '#00544D', '#DFEF29'), ('Arts\nCulture', '#E64C20', '#FFE72A')]
@lru_cache(maxsize=128)
def font(size, bold=False):
    name = "Bold" if bold else "Regular"
    linux = Path(f"/usr/share/fonts/opentype/noto/NotoSansCJK-{name}.ttc")
    if linux.exists():
        return ImageFont.truetype(str(linux), size, index=1)
    mac = "/System/Library/Fonts/AppleSDGothicNeo.ttc"
    for index in range(9):
        f = ImageFont.truetype(mac, size, index=index)
        if f.getname()[1] == name:
            return f
    raise ValueError("한글 글꼴을 설치하세요.")

def layout(text, size, height, bold, spacing):
    for pts in range(size, 25, -1):
        f = font(pts, bold)
        lines = [""]
        for word in text.split():
            candidate = (lines[-1] + " " + word).strip()
            if lines[-1] and f.getlength(candidate) > 786:
                lines.append(word)
            else:
                lines[-1] = candidate
        step = round(pts * spacing)
        if len(lines)*step <= height and all(f.getlength(line)<=786 for line in lines):
            return f, lines, step
    raise ValueError("질문을 줄여 주세요.")

class QuestionTooLong(ValueError):
    pass

def render(card, path):
    defaults = json.loads(Path(__file__).with_name("typography.json").read_text())
    for percent in range(100, 59, -5):
        fitted = {key: max(12, round(size * percent / 100)) if key.startswith(("en", "ko")) else size
                  for key, size in defaults.items()}
        try:
            return render_at_sizes(card, path, fitted)
        except QuestionTooLong:
            if percent == 60:
                raise

def render_at_sizes(card, path, defaults):
    day = date.fromisoformat(card["date"])
    category, color, logo = THEMES[day.weekday()]
    en, ko = (card[k].strip() for k in ("question_en","question_ko"))
    if not re.search("[A-Za-z]", en) or not re.search("[가-힣]", ko) or max(len(en), len(ko))>250:
        raise ValueError("영어와 한국어 질문을 각각 250자 이내로 입력하세요.")
    img = Image.new("RGB",(1080,1350),"white")
    d = ImageDraw.Draw(img)
    for box, ink in [((69,78,1011,1321),"#E0E0E0"),((49,49,992,1272),color)]:
        x,y,right,bottom = box
        d.rounded_rectangle(box,radius=88,fill=ink)
        d.rectangle((x,bottom-90,right,bottom),fill=ink)
    def put(y, line, f, ink="white"):
        d.text((128,y),line,font=f,fill=ink,anchor="lt")
    sizes = defaults | card.get("lineSizes", {})
    def line(key, text, y, base, bold=False, ink="white"):
        size = sizes.get(key, base)
        if not isinstance(size, int) or not 12 <= size <= 160:
            raise ValueError("글자 크기는 12~160px 정수로 입력하세요.")
        face = font(size, bold)
        if face.getlength(text) > 825:
            raise ValueError("줄이 카드 너비를 넘습니다: " + text)
        put(y, text, face, ink)
        return size

    title_size = line("title", "Today’s Question", 172, 64, True)
    field_y = max(275, 172 + title_size + 12)
    for i, text in enumerate(category.splitlines()):
        field_y += line(f"field{i}", text, field_y, 58) + 20
    y = max(515, field_y + 20)
    question_top = y
    question_rows = []
    spacing = min(1.5, max(1.05, float(card.get("spacing", 1.18))))
    for key, value, size, height, bold in [
        ("en", en, min(96, max(48, int(card.get("size", 96)))), 310, True),
        ("ko", ko, 41, 145, False)
    ]:
        fixed = card.get("fixedLines", {}).get(key)
        if fixed:
            lines, base = fixed["lines"], fixed.get("base")
            if " ".join(lines) != " ".join(value.split()):
                raise ValueError("질문과 저장된 줄 구성이 다릅니다.")
        else:
            lines = [""]
            for word in value.split():
                i = len(lines) - 1
                fallback = defaults[key + ("3" if key == "en" else "1")]
                pts = sizes.get(f"{key}{i}", fallback)
                if key == "en" and "size" in card:
                    pts = card.get("lineSizes", {}).get(f"{key}{i}", size)
                candidate = (lines[i] + " " + word).strip()
                if lines[i] and font(pts, bold).getlength(candidate) > 786:
                    lines.append(word)
                else:
                    lines[i] = candidate
        for i, text in enumerate(lines):
            row = f"{key}{i}"
            if fixed:
                sizes[row] = card.get("lineSizes", {}).get(row, fixed["bases"][i] if "bases" in fixed else base)
            elif key == "en" and "size" in card:
                sizes[row] = card.get("lineSizes", {}).get(row, size)
            actual = sizes.get(row, defaults[key + ("3" if key == "en" else "1")])
            question_rows.append((row, text, y, actual, bold))
            y += round(actual * spacing)
        y += 18
    shift = max(0, y - 1077)
    if question_top - shift < field_y + 20:
        raise QuestionTooLong("질문이 너무 깁니다. 질문을 짧게 작성해 주세요.")
    for row, text, top, actual, bold in question_rows:
        line(row, text, top - shift, actual, bold)
    last_y = 1077 + line("logo1", "THINKING", 1077, 60, True, logo) + 9
    if last_y + line("logo2", "NOTE.", last_y, 60, True, logo) > 1260:
        raise ValueError("로고가 너무 큽니다.")
    img.save(path,quality=94)
if __name__=="__main__":
    out=Path(sys.argv[2]); out.mkdir(exist_ok=True,parents=True)
    records=json.loads(Path(sys.argv[1]).read_text())
    dates=[c["date"] for c in records]
    if len(dates)!=len(set(dates)):
        raise ValueError("날짜 중복")
    for card in records:
        render(card,out/(date.fromisoformat(card["date"]).isoformat()+".jpg"))
