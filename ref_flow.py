"""레퍼 고르기 → 그 화면을 닮게 시안 만들기.

1) 매일 아침  python bot.py refs [날짜]
   경쟁 계정 여러 곳의 잘된 게시물 12개를 골라 posts/날짜/refs.json 에 둔다 (영어·일본어·중국어·뉴스 3개씩, 계정은 모두 다르게).
   대시보드 맨 위에 '오늘의 레퍼 12'로 보인다.
2) 담당자가 3~4개를 고르면  python bot.py make 날짜 3,7,9:ja,11
   고른 레퍼마다 (a) 글: 기존 생성기로 표현·캡션을 만들고 (b) 화면: Claude가 레퍼 실제 화면을 보고
   배경색·글씨 배치·크기·요소 위치를 그대로 닮은 HTML을 짠 뒤 (c) 찍은 결과를 레퍼와 나란히 보고 한 번 더 고친다.
   결과는 posts/날짜/슬롯/c번호 에 저장 → 대시보드에서 '레퍼 › 우리'로 비교.
레퍼 이미지·영상은 저장소에 올리지 않는다(만들 때 잠깐 내려받아 보기만).
"""
import asyncio
import base64
import io
import json
import random
import subprocess
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

import anthropic

from team import plan_hint

from config import MODEL, SLOTS, TTS_VOICE
from design import ASSETS, CJK, FIT_JS, font_css, shoot, uri

ROOT = Path(__file__).parent
POSTS = ROOT / "posts"
VISUAL_REFS = ROOT / "research" / "visual_refs.json"
HISTORY = ROOT / "research" / "data" / "ref_history.json"
GROUP_SLOT = {"영어": "en", "일본어": "ja", "중국어": "zh", "뉴스": "news"}
SLOT_GROUP = {v: k for k, v in GROUP_SLOT.items()}
FMT_OF = {"reel": "reel", "carousel": "carousel", "image": "card"}
KO_VOICE = "ko-KR-SunHiNeural"
PER_GROUP = 3
NO_REPEAT_DAYS = 30
MIN_X = 1.5  # 기준점: 그 계정 평소 좋아요의 1.5배 이상 받은 글만 후보로
TOP_LIKES = 10000  # 좋아요 1만 개 이상을 먼저 채우고
MIN_LIKES = 1000  # 모자라면 1천 개 이상으로 채움 (1천 개 미만은 뺌)


# ───────────────────────── 1) 오늘의 레퍼 12 ─────────────────────────
# 우리 고객은 한국인 — 한국어로 한국인에게 말하는 게시물만, 정치·자극적인 소재는 빼기
BLOCK = ("선거", "정치", "대통령", "민주당", "국민의힘", "트럼프", "democrat", "republican", "election", "vote", "trump",
         "멘헤라", "집착", "야쿠자", "조폭", "19금", "섹시", "음주", "도박")


NEWS_TOPIC = ("경제", "금리", "환율", "주식", "증시", "코스피", "부동산", "집값", "아파트", "청약", "전세", "월세", "대출",
              "ai", "인공지능", "챗gpt", "투자", "물가", "월급", "연봉", "재테크", "금융", "반도체", "빅테크", "창업", "스타트업")


def for_korean(r: dict) -> bool:
    cap = r.get("caption") or ""
    letters = [ch for ch in cap if ch.isalpha()]
    hangul = sum("가" <= ch <= "힣" for ch in letters)
    if not letters or hangul / len(letters) < 0.35:  # 캡션이 한국어가 아니면 한국인 대상이 아님
        return False
    text = (cap + " " + (r.get("structure") or "")).lower()
    if any(w in text for w in BLOCK) or any(w in cap for w in ("#광고", "광고]", "[광고", "협찬", "제작지원", "유료광고")):
        return False
    if r["group"] == "뉴스":  # 오늘의 뉴스는 경제·부동산·AI 트렌드만
        import re
        return any(w in text for w in NEWS_TOPIC if w != "ai") or bool(re.search(r"(?<![a-z])ai(?![a-z])", text))
    # 그 언어를 가르치는 게시물만 (스페인어·화장품 이벤트 같은 건 빼기)
    return any(w in cap.lower() for w in {"영어": ("영어", "english"), "일본어": ("일본",), "중국어": ("중국",)}[r["group"]])

def _pool(day: date, skip_ids: set = frozenset(), min_likes: int = MIN_LIKES) -> list[dict]:
    refs = json.loads(VISUAL_REFS.read_text(encoding="utf-8"))
    hist = json.loads(HISTORY.read_text(encoding="utf-8")) if HISTORY.exists() else {}
    cutoff = (day - timedelta(days=NO_REPEAT_DAYS)).isoformat()
    recent = {k for k, v in hist.items() if v >= cutoff and v != day.isoformat()}
    return [r for r in refs if r.get("source") == "account" and r["automatable"] != "어려움" and r["id"] not in recent
            and r["id"] not in skip_ids and not (r["format"] == "reel" and r["people"] == "얼굴 나옴")
            and (r.get("x_median") or 0) >= MIN_X and (r.get("like_count") or 0) >= min_likes and for_korean(r)]


def _score(rnd: random.Random):
    # 1만 개 이상이면 무조건 앞쪽, 그 안에서는 "평소보다 몇 배"가 큰 순
    return lambda r: (1000 if (r.get("like_count") or 0) >= TOP_LIKES else 0) + min(r.get("x_median") or 1, 30) * 3 \
        + min((r.get("like_count") or 0) / 20000, 30) + rnd.random() * 8


REF_KEYS = ("id", "username", "group", "format", "like_count", "x_median", "permalink", "duration", "production", "people",
            "layout", "structure", "why_it_works", "borrow", "automatable", "caption")


def pick_daily(day: date) -> list[dict]:
    old = POSTS / day.isoformat() / "refs.json"
    if old.exists() and json.loads(old.read_text(encoding="utf-8")).get("picked") and __import__("os").environ.get("FORCE_REFS") != "1":
        print(f"{day}: 이미 고른 레퍼로 시안을 만든 날이라 새로 뽑지 않아요 (새로 뽑으려면 FORCE_REFS=1)")
        return json.loads(old.read_text(encoding="utf-8"))["refs"]
    hist = json.loads(HISTORY.read_text(encoding="utf-8")) if HISTORY.exists() else {}
    ok = _pool(day)
    rnd = random.Random(day.toordinal())
    score = _score(rnd)
    # 분야에 1천 개 넘는 글이 모자랄 때만, 그 분야의 1천 개 미만 중 좋은 것으로 빈칸을 채움 (추천은 안 됨)
    backup = [r for r in _pool(day, min_likes=0) if r not in ok]
    used_users, out = set(), []
    for g in GROUP_SLOT:
        pool = sorted([r for r in ok if r["group"] == g], key=score, reverse=True)             + sorted([r for r in backup if r["group"] == g], key=score, reverse=True)
        got, fmts = [], set()
        for want_new_fmt in (True, False):  # 먼저 형식이 겹치지 않게, 모자라면 아무 형식이나
            for r in pool:
                if len(got) >= PER_GROUP:
                    break
                if r["username"] in used_users or r in got or (want_new_fmt and r["format"] in fmts):
                    continue
                got.append(r); fmts.add(r["format"]); used_users.add(r["username"])
        out += got
    # 어느 분야가 모자라면 영어·일본어에서 다른 계정으로 채워 12개
    extra = sorted([r for r in ok if r["group"] in ("영어", "일본어") and r["username"] not in used_users], key=score, reverse=True)
    for r in extra:
        if len(out) >= PER_GROUP * 4:
            break
        if r["username"] not in used_users:
            out.append(r); used_users.add(r["username"])
    items = [{"n": i + 1, "slot": GROUP_SLOT[r["group"]], **{k: r.get(k) for k in REF_KEYS}} for i, r in enumerate(out)]
    from ref_stats import enrich
    enrich(items)
    folder = POSTS / day.isoformat()
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "refs.json").write_text(json.dumps({"date": day.isoformat(), "picked": [], "refs": items},
                                                 ensure_ascii=False, indent=1), encoding="utf-8")
    for r in items:
        hist[r["id"]] = day.isoformat()
    HISTORY.parent.mkdir(parents=True, exist_ok=True)
    HISTORY.write_text(json.dumps(hist, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"{day} 레퍼 {len(items)}개: " + ", ".join(f"{r['n']}.{r['username']}({r['group']}·{r['format']})" for r in items))
    return items


# ───────────────────────── 2) 레퍼 화면 내려받기 ─────────────────────────
def ref_images(r: dict, tmp: Path) -> list[Path]:
    sys.path.insert(0, str(ROOT / "research"))
    from fetch_visuals import fetch_media, save
    m = fetch_media(r["username"], {r["id"]}).get(r["id"])
    if not m:
        raise RuntimeError(f"레퍼 화면을 가져오지 못했어요: {r['permalink']}")
    out = []
    if m.get("media_type") == "VIDEO":
        v = tmp / "ref.mp4"
        if not save(m["media_url"], v):
            raise RuntimeError("레퍼 영상 다운로드 실패")
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(v)],
                                   capture_output=True, text=True).stdout.strip() or 1)
        for i in range(8):  # 장면 8개
            p = tmp / f"ref{i}.jpg"
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{dur * (i + 0.5) / 8:.2f}", "-i", str(v),
                            "-frames:v", "1", "-vf", "scale=540:-2", str(p)], check=False)
            if p.exists():
                out.append(p)
        r["duration"] = r.get("duration") or f"{dur:.1f}"
    else:
        kids = m.get("children", {}).get("data", []) if m.get("media_type") == "CAROUSEL_ALBUM" else [m]
        for i, ch in enumerate(kids[:8]):
            u = ch.get("media_url") if ch.get("media_type") == "IMAGE" else ch.get("thumbnail_url")
            p = tmp / f"ref{i}.jpg"
            if u and save(u, p):
                out.append(p)
    if not out:
        raise RuntimeError("레퍼 화면이 비어 있어요")
    return out


def _img(p: Path, max_side: int = 720) -> dict:
    from PIL import Image
    im = Image.open(p).convert("RGB")
    im.thumbnail((max_side, max_side))
    buf = io.BytesIO(); im.save(buf, "JPEG", quality=82)
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(buf.getvalue()).decode()}}


# ───────────────────────── 3) 레퍼를 닮은 화면 설계 ─────────────────────────
PHOTOS = sorted(p.stem for p in (ASSETS / "bg").glob("*.jpg"))
FEED_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["copied", "size", "slides"],
    "properties": {
        "copied": {"type": "string", "description": "레퍼에서 그대로 옮긴 화면 특징 (배경색, 글씨 위치·크기·굵기, 요소 배치, 장 순서). 검수자가 읽음, 2~3문장"},
        "size": {"type": "string", "enum": ["1080x1350", "1080x1080"], "description": "레퍼와 같은 비율"},
        "slides": {"type": "array", "description": "장마다 HTML (<style>와 body 안 내용). 레퍼 장 수와 비슷하게, 1~8장",
                   "items": {"type": "object", "additionalProperties": False, "required": ["html"], "properties": {"html": {"type": "string"}}}},
    }}
ART = {"type": "array", "description": "새로 그릴 그림 0~3개 (힉스필드로 그림). 레퍼에 일러스트·장면 그림·사진이 있으면 꼭 쓰세요. HTML에서 {{ART:id}}로 넣습니다",
       "items": {"type": "object", "additionalProperties": False, "required": ["id", "prompt", "aspect", "transparent"],
                 "properties": {"id": {"type": "string", "description": "a1, a2, a3"},
                                "prompt": {"type": "string", "description": "영어 그림 지시문. 첫 단어는 누가 나오는지: 'BUNNY:' / 'TURTLE:' / 'BOTH:' (참고 이미지로 따로 줌). 캐릭터가 이 게시물 상황 속에 있는 장면, 표정·포즈·소품을 장면마다 다르게. 레퍼 그림체·색감·조명·구도를 구체적으로 묘사. 글씨가 올라갈 자리는 비우라고 쓰고, 'No text, no letters' 포함"},
                                "aspect": {"type": "string", "enum": ["4:5", "1:1", "9:16", "16:9", "3:4"]},
                                "transparent": {"type": "boolean", "description": "캐릭터만 배경 없이(본문 장에 올릴 포즈) 그릴 때 true"}}}}
FEED_SCHEMA["required"].append("art"); FEED_SCHEMA["properties"]["art"] = ART
REEL_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["copied", "art", "scenes"],
    "properties": {
        "copied": FEED_SCHEMA["properties"]["copied"], "art": ART,
        "scenes": {"type": "array", "description": "장면 4~9개. 장면마다 1080x1920 한 화면(HTML) + 읽어 줄 말. 전체 15~30초",
                   "items": {"type": "object", "additionalProperties": False, "required": ["html", "say", "voice", "seconds"],
                             "properties": {"html": {"type": "string"},
                                            "say": {"type": "string", "description": "이 장면에서 음성으로 읽을 말 (없으면 빈 문자열)"},
                                            "voice": {"type": "string", "enum": ["ko", "target"], "description": "ko=한국어 음성, target=원어민 음성"},
                                            "seconds": {"type": "number", "description": "음성이 없을 때 최소 보여 줄 시간(초) 1.2~4"}}}},
    }}

RULES = f"""[화면 HTML 규칙]
- 각 장(장면)은 완성된 한 화면입니다. <style>…</style> 다음에 body 안에 들어갈 요소를 쓰세요. <html>/<head>/<body> 태그는 쓰지 마세요.
- body 크기는 정확히 지정된 크기(px)이고 넘치면 잘립니다. 글씨가 길면 줄여서라도 안에 넣으세요. 길 수 있는 글 요소에는 data-fit="32"(최소 글자 크기)를 붙이면 상자를 넘칠 때 자동으로 줄어듭니다.
- 쓸 수 있는 글꼴: 'GM'(지마켓 산스, 굵은 제목용 800/500), 'PD'(프리텐다드, 본문 500~800), 일본어·중국어는 {CJK}.
- 그림은 새로 그려서 씁니다: art 목록에 그릴 그림을 적고 HTML에서 {{{{ART:a1}}}}처럼 넣으세요(img src). 그림은 힉스필드 AI가 우리 캐릭터 둘을 넣어 그립니다: 거북이(둥근 초록 몸, 점 눈, 등에 주황 등껍질, 손에 휴대폰 — 꾸준함·성실 담당)와 토끼(하얀 털, 분홍 귀 속, 큰 까만 눈 — 호기심·빠른 반응 담당). 장면에 맞게 토끼만/거북이만/둘이 함께를 고르고, 둘이 함께면 대화하거나 반응을 주고받게(예: 토끼가 놀라고 거북이가 설명). 한 게시물 안에서 둘 다 골고루 나오게 하세요.
  레퍼에 장면 그림·일러스트·사진이 있으면 그 자리는 반드시 ART로: 이 게시물 상황 속 우리 캐릭터 장면(예: 마감날 밤 곰 부장님 책상 앞에서 떠는 캐릭터)을 레퍼 그림체·색감·조명으로. 같은 그림을 여러 장에 다시 써도 됩니다(최대 3개).
  표지는 그림이 화면을 꽉 채우고 글씨는 그림의 빈 쪽(어두운 아래쪽 등)에 얹으세요. 본문 장 캐릭터 포즈는 transparent=true로.
  보조로 {{{{MASCOT}}}}(기본 캐릭터 투명 PNG)과 {{{{PHOTO:이름}}}}(실사 배경 사진: {', '.join(PHOTOS)})도 쓸 수 있지만, 장면이 필요하면 ART가 우선입니다. 그 밖의 외부 이미지·URL은 쓰지 마세요. 아이콘·도형·버튼·말풍선·표는 HTML/CSS로 직접 그리세요.
- 레퍼의 화면을 최대한 그대로 닮게: 배경색, 글씨 위치·정렬·크기 비율·굵기·색, 강조 방식(형광펜·밑줄·색 글자·칩·버튼), 여백, 요소 개수와 배치, 장 순서.
  글씨 크기는 레퍼 화면 폭 대비 글자 높이 비율을 그대로 맞추세요(레퍼가 화면을 크게 채우면 우리도 크게, 휴대폰에서 한눈에 읽히게). 레퍼에 없는 큰 빈 공간을 남기지 마세요.
  사진(PHOTO)은 내용과 어울리는 것만 쓰고, 어울리는 게 없으면 레퍼의 색감을 닮은 단색·그라데이션 배경으로 대신하세요.
  처음 보는 사람이 '이 계정 스타일이네' 할 정도로. 단, 레퍼의 로고·계정명·캐릭터 그림·문구는 쓰지 말고 스티디365 내용으로 바꾸세요.
- 스티디365 표시는 작게 한 군데만(예: 구석에 '스티디365'). 가짜 폰 화면·메신저 UI를 새로 만들지 마세요(레퍼에 있어도 단순한 도형으로).
- 외국어에는 정확한 읽기(후리가나·병음)와 한국어 뜻을 같이 보여 주세요. 내용은 아래 [시안 내용]에서만 가져오고 사실을 바꾸지 마세요."""


def _client():
    return anthropic.Anthropic()


def _ask(content: list, schema: dict, effort: str = "high") -> dict:
    with _client().beta.messages.stream(
        model=MODEL, max_tokens=48000, betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        thinking={"type": "adaptive"},
        output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
        system="당신은 인스타그램 콘텐츠 디자이너입니다. 잘된 레퍼런스 게시물의 화면을 HTML/CSS로 아주 정확하게 재현하되, 내용은 우리 브랜드 것으로 바꿉니다.",
        messages=[{"role": "user", "content": content}],
    ) as s:
        resp = s.get_final_message()
    if resp.stop_reason in ("refusal", "max_tokens"):
        raise RuntimeError(f"디자인 생성 실패: {resp.stop_reason}")
    return json.loads(next(b.text for b in resp.content if b.type == "text"))


def _content_text(c: dict) -> str:
    skip = {"ig_caption", "threads_text", "hashtags", "ref", "film_script", "film_notes", "pattern_id", "reference_note"}
    return json.dumps({k: v for k, v in c.items() if k not in skip}, ensure_ascii=False, indent=1)


def design(c: dict, r: dict, imgs: list[Path], fmt: str) -> dict:
    kind = "세로 릴스(1080x1920 장면들, 각 장면은 정지 화면 + 음성. 화면 전체를 쓰세요)" if fmt == "reel" else \
        ("캐러셀(여러 장)" if fmt == "carousel" else "단일 이미지 1장")
    content = [{"type": "text", "text": f"[레퍼런스] @{r['username']} · 좋아요 {r.get('like_count') or 0:,} · {r['format']}"
                                        f"{' · ' + str(r.get('duration')) + '초' if r.get('duration') else ''}\n"
                                        f"화면 분석: {r.get('layout')}\n구성: {r.get('structure')}\n"
                                        f"아래 {len(imgs)}장이 레퍼 실제 화면입니다{' (영상에서 고르게 뽑은 장면)' if fmt == 'reel' else ' (순서대로)'}."}]
    content += [_img(p) for p in imgs]
    content.append({"type": "text", "text": f"이 레퍼를 닮은 스티디365 {kind}를 만들어 주세요.\n\n{RULES}\n\n[시안 내용]\n{_content_text(c)}"})
    return _ask(content, REEL_SCHEMA if fmt == "reel" else FEED_SCHEMA)


def revise(c: dict, r: dict, imgs: list[Path], mine: list[Path], spec: dict, fmt: str) -> dict:
    content = [{"type": "text", "text": "[레퍼 실제 화면]"}] + [_img(p, 560) for p in imgs]
    content += [{"type": "text", "text": "[지금 우리 시안을 찍은 결과]"}] + [_img(p, 560) for p in mine]
    content.append({"type": "text", "text": (
        "두 화면을 나란히 보고 고쳐 주세요. 1) 레퍼와 느낌이 다른 곳(배경색, 글씨 크기·굵기·위치, 요소 배치, 여백, 강조 방식)을 레퍼 쪽으로 맞추고 "
        "2) 글씨가 잘리거나 겹치거나 너무 작거나 빈 곳이 어색한 부분을 고치세요. 내용(문장)은 바꾸지 마세요. 고친 전체 결과를 같은 형식으로 주세요.\n\n"
        f"{RULES}\n\n[지금 HTML]\n{json.dumps(spec, ensure_ascii=False)}\n\n[시안 내용]\n{_content_text(c)}")})
    return _ask(content, REEL_SCHEMA if fmt == "reel" else FEED_SCHEMA)


# ───────────────────────── 4) 찍기 ─────────────────────────
def _page(body: str, w: int, h: int, art: dict | None = None) -> str:
    import re
    art = art or {}
    body = re.sub(r"\{\{ART:(\w+)\}\}", lambda m: uri(art[m.group(1)]) if m.group(1) in art else uri(ASSETS / "mascot.png"), body)
    body = body.replace("{{MASCOT}}", uri(ASSETS / "mascot.png"))
    for name in PHOTOS:
        body = body.replace("{{PHOTO:" + name + "}}", uri(ASSETS / "bg" / f"{name}.jpg"))
    return (f"<!doctype html><html><head><meta charset='utf-8'><style>{font_css()}"
            f"html,body{{margin:0;padding:0;width:{w}px;height:{h}px;overflow:hidden}}"
            f"body{{font-family:'PD',{CJK};position:relative;-webkit-font-smoothing:antialiased}}*{{box-sizing:border-box}}</style></head>"
            f"<body>{body}{FIT_JS}</body></html>")


def art_files(folder: Path, stem: str, spec: dict) -> dict:
    """그려 둔 그림 posts/날짜/슬롯/art/c1_a1.png …"""
    return {a["id"]: folder / "art" / f"{stem}_{a['id']}.png" for a in spec.get("art", [])
            if (folder / "art" / f"{stem}_{a['id']}.png").exists()}


def shoot_feed(spec: dict, folder: Path, stem: str) -> list[Path]:
    w, h = map(int, spec["size"].split("x"))
    slides = spec["slides"]
    art = art_files(folder, stem, spec)
    paths = [folder / f"{stem}.jpg"] if len(slides) == 1 else [folder / f"{stem}-{i + 1}.jpg" for i in range(len(slides))]
    shoot([_page(s["html"], w, h, art) for s in slides], paths, w, h)
    return paths


async def _tts(jobs):
    import edge_tts
    for text, voice, path in jobs:
        for _ in range(2):
            try:
                await edge_tts.Communicate(text, voice, rate="+12%" if voice == KO_VOICE else "+0%").save(str(path)); break
            except Exception as ex:
                print(f"TTS 실패({voice}): {ex}")


def _dur(p: Path) -> float:
    o = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)], capture_output=True, text=True).stdout.strip()
    return float(o or 0)


def shoot_reel(spec: dict, folder: Path, stem: str, lang: str) -> list[Path]:
    W, H, FPS = 1080, 1920, 30
    sc = spec["scenes"]
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        frames = [tmp / f"f{i:02d}.jpg" for i in range(len(sc))]
        art = art_files(folder, stem, spec)
        shoot([_page(s["html"], W, H, art) for s in sc], frames, W, H)
        asyncio.run(_tts([(s["say"], KO_VOICE if s["voice"] == "ko" else TTS_VOICE[lang], tmp / f"a{i:02d}.mp3")
                          for i, s in enumerate(sc) if s["say"].strip()]))
        segs = []
        for i, s in enumerate(sc):
            a = tmp / f"a{i:02d}.mp3"
            has = a.exists() and a.stat().st_size > 0
            dur = max(float(s["seconds"] or 1.5), (_dur(a) + 0.35) if has else 0)
            n = int(dur * FPS)
            ain = ["-i", str(a)] if has else ["-f", "lavfi", "-t", f"{dur:.2f}", "-i", "anullsrc=r=44100:cl=stereo"]
            vf = (f"scale={int(W * 1.2)}:{int(H * 1.2)},zoompan=z='1.0+0.0003*on':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={W}x{H}:fps={FPS},format=yuv420p")
            seg = tmp / f"s{i:02d}.mp4"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-framerate", str(FPS), "-t", f"{dur:.2f}", "-i", str(frames[i]), *ain,
                            "-vf", vf, "-af", "apad,aresample=44100", "-t", f"{dur:.2f}", "-frames:v", str(n),
                            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-r", str(FPS), "-c:a", "aac", "-b:a", "96k", "-ac", "2", str(seg)], check=True)
            segs.append(seg)
        lst = tmp / "l.txt"
        lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in segs), encoding="utf-8")
        out = folder / f"{stem}.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", "-movflags", "+faststart", str(out)], check=True)
        cover = folder / f"{stem}_cover.jpg"
        cover.write_bytes(frames[0].read_bytes())
        # 고칠 때 비교용으로 장면 몇 장만 밖으로
        snaps = []
        for i in range(0, len(frames), max(1, len(frames) // 6)):
            p = folder / f"_{stem}_snap{i}.jpg"; p.write_bytes(frames[i].read_bytes()); snaps.append(p)
    print(f"릴스: {out.name} ({_dur(out):.1f}초)")
    return snaps


# ───────────────────────── 5) 고른 레퍼로 시안 만들기 ─────────────────────────
def _clear(folder: Path, stem: str):
    for p in [*folder.glob(f"{stem}.*"), *folder.glob(f"{stem}-*.jpg"), *folder.glob(f"{stem}_cover.jpg"), *folder.glob(f"_{stem}_snap*.jpg")]:
        if p.suffix != ".json":
            p.unlink()


def _render(spec: dict, folder: Path, stem: str, fmt: str, lang: str) -> list[Path]:
    _clear(folder, stem)
    return shoot_reel(spec, folder, stem, lang) if fmt == "reel" else shoot_feed(spec, folder, stem)


def _polish(c: dict, r: dict, imgs: list[Path], spec: dict, folder: Path, stem: str, fmt: str, lang: str):
    """찍어 보고 → 레퍼와 나란히 비교해 한 번 고치고 → 최종으로 찍기."""
    mine = _render(spec, folder, stem, fmt, lang)
    spec2 = revise(c, r, imgs, mine, spec, fmt)
    spec2["art"] = spec.get("art", [])  # 그림은 이미 그렸으니 그대로
    for p in _render(spec2, folder, stem, fmt, lang) if fmt == "reel" else []:
        p.unlink()
    if fmt != "reel":
        _render(spec2, folder, stem, fmt, lang)
    for p in folder.glob(f"_{stem}_snap*.jpg"):
        p.unlink()
    c["ref_copied"], c["art_status"] = spec2["copied"], "완료"
    (folder / f"design_{stem}.json").write_text(json.dumps(spec2, ensure_ascii=False), encoding="utf-8")
    (folder / f"{stem}.json").write_text(json.dumps(c, ensure_ascii=False, indent=2), encoding="utf-8")


def finish(day: date) -> list[str]:
    """그림이 다 올라온 시안을 마무리: 그림 넣어 찍기 → 레퍼와 비교해 고치기 → 최종."""
    failed = []
    data = json.loads((POSTS / day.isoformat() / "refs.json").read_text(encoding="utf-8"))
    refs = {r["n"]: r for r in data["refs"]}
    for cj in sorted((POSTS / day.isoformat()).glob("*/c*.json")):
        c = json.loads(cj.read_text(encoding="utf-8"))
        if c.get("art_status") != "그림 대기":
            continue
        folder, stem = cj.parent, cj.stem
        spec = json.loads((folder / f"design_{stem}.json").read_text(encoding="utf-8"))
        missing = [a["id"] for a in spec["art"] if a["id"] not in art_files(folder, stem, spec)]
        if missing:
            print(f"{folder.name}/{stem}: 아직 없는 그림 {missing}"); failed.append(f"{folder.name}/{stem}"); continue
        r = refs.get(c.get("ref_pick")) or c["ref"]
        try:
            with tempfile.TemporaryDirectory() as td:
                imgs = ref_images(r, Path(td))
                _polish(c, r, imgs, spec, folder, stem, c["format"], SLOTS[folder.name]["language"])
            print(f"{folder.name}/{stem}: 그림 넣어 마무리")
        except Exception:
            import traceback; traceback.print_exc(); failed.append(f"{folder.name}/{stem}")
    return failed


def parse_picks(s: str) -> list[tuple[int, str | None]]:
    out = []
    for tok in s.replace(" ", "").split(","):
        if tok:
            n, _, slot = tok.partition(":")
            out.append((int(n), slot or None))
    return out


WHAT = {"reel": "세로 릴스(15~30초)", "carousel": "캐러셀(여러 장)", "card": "이미지 1장"}


def team_plan(r: dict, slot: str, fmt: str, recent: list[str]) -> dict:
    """레퍼 하나 → 기획안 (기획자 3명 중 선정 + 대안 2개). 실패해도 시안은 만듦."""
    from team import plan_for_ref
    try:
        fs = sorted((POSTS / "trends").glob("20*.json"))
        tr = "\n".join(f"- {i['title']}: {i['what']}" for i in json.loads(fs[-1].read_text(encoding="utf-8"))["items"][:10]) if fs else ""
        ref = (f"@{r['username']} · {r['group']} · {r['format']} · 좋아요 {r.get('like_count') or 0:,}\n화면: {r.get('layout')}\n"
               f"구성: {r.get('structure')}\n잘된 이유: {r.get('why_it_works')}\n가져올 점: {r.get('borrow')}\n캡션 일부: {(r.get('caption') or '')[:400]}")
        lang = "오늘의 경제·AI 뉴스" if slot == "news" else SLOTS[slot]["language"]
        return plan_for_ref(ref, f"{lang} {WHAT[fmt]}", recent, tr)
    except Exception as ex:  # noqa: BLE001
        print(f"기획 회의 실패 (기본 방식으로 만듦): {ex}")
        return {}


HF_GUIDE = {"type": "object", "additionalProperties": False, "required": ["style", "characters", "slides", "art", "check"], "properties": {
    "style": {"type": "string", "description": "모든 그림 공통 그림 방향 (한국어 3~4문장, 담당자가 크레딧 쓰기 전에 읽고 확인: 화풍·색·빛·분위기, 레퍼에서 가져온 느낌)"},
    "characters": {"type": "string", "description": "캐릭터 연출 (한국어 2~4문장): 어느 그림에서 누가 어떤 표정·포즈·옷·소품으로 나오는지 (레퍼 인물 역할 그대로)"},
    "slides": {"type": "array", "description": "장마다 화면 (담당자 확인용)", "items": {"type": "object", "additionalProperties": False,
        "required": ["no", "role", "text_on_image", "layout", "art", "cast"], "properties": {
        "no": {"type": "integer"}, "role": {"type": "string", "description": "표지 / 본문 / 마무리 / 릴스 장면 등"},
        "text_on_image": {"type": "string", "description": "그림 위에 얹을 글자 그대로 (시안 화면의 글자, 줄 바꿈 유지)"},
        "layout": {"type": "string", "description": "이 장 화면 (한국어): 어느 그림이 어디에 얼마나 크게, 글자는 어디에"},
        "art": {"type": "string", "description": "이 장에 들어가는 그림 id (a1 등, 여러 개면 쉼표, 없으면 빈 문자열)"},
        "cast": {"type": "string", "enum": ["거북이", "토끼", "거북이+토끼", "캐릭터 없음"]}}}},
    "art": {"type": "array", "description": "힉스필드로 그릴 그림 — [그릴 그림 목록]의 id 그대로, 빠짐없이, 새 id 추가 X", "items": {"type": "object", "additionalProperties": False,
        "required": ["id", "cast", "visual", "prompt", "aspect_ratio", "transparent", "redraw"], "properties": {
        "id": {"type": "string"}, "cast": {"type": "string", "enum": ["거북이", "토끼", "거북이+토끼", "캐릭터 없음"]},
        "visual": {"type": "string", "description": "담당자가 크레딧 쓰기 전에 읽는 그림 설명 (한국어 2~3문장, 구체적으로: 장소·빛·캐릭터 위치/크기/표정/포즈/옷/소품·비워 둘 자리)"},
        "prompt": {"type": "string", "description": "힉스필드(gpt_image_2_6)에 그대로 넣을 영어 지시문 — 글자 없는 장면 그림, 규칙대로"},
        "aspect_ratio": {"type": "string", "enum": ["4:5", "1:1", "9:16", "16:9", "3:4"]},
        "transparent": {"type": "boolean", "description": "본문 장에 캐릭터만 올리는 그림이면 true"},
        "redraw": {"type": "boolean", "description": "[이미 그린 그림]에 있는 id인데 이번 요청 때문에 꼭 다시 그려야 하면 true. 아니면 false (그 그림은 그대로 씀)"}}}},
    "check": {"type": "string", "description": "담당자가 그리기 전에 확인할 점 2~4개 (한국어, 짧게)"}}}


def _art_of(spec: dict) -> list[dict]:
    """디자인(HTML)에 들어가는 그림 목록 + 어느 장에 쓰이는지."""
    import re
    pages = spec.get("slides") or spec.get("scenes") or []
    use = {}
    for i, p in enumerate(pages):
        for a in re.findall(r"\{\{ART:(\w+)\}\}", p.get("html", "")):
            use.setdefault(a, []).append(i + 1)
    return [{**a, "used_in": use.get(a["id"], [])} for a in spec.get("art", [])]


def keep_art(old: dict, new: dict):
    """수정 결과에서 HTML은 아직 쓰는데 그림 목록에서 빠진 기존 그림을 되살림 (안 그러면 기본 캐릭터로 바뀜)."""
    import re
    used = {a for p in (new.get("slides") or new.get("scenes") or []) for a in re.findall(r"\{\{ART:(\w+)\}\}", p.get("html", ""))}
    have = {a["id"] for a in new.get("art", [])}
    back = [a for a in old.get("art", []) if a["id"] in used and a["id"] not in have]
    if back:
        new.setdefault("art", []).extend(back)
        print("빠진 그림 되살림:", [a["id"] for a in back])


def apply_art(spec: dict, g: dict):
    """요청서의 그림 지시문을 디자인 그림 목록에 그대로 반영 (그린 그림이 HTML 자리에 들어감)."""
    by = {a["id"]: a for a in g.get("art", [])}
    for a in spec.get("art", []):
        if a["id"] in by:
            a["prompt"], a["aspect"], a["transparent"] = by[a["id"]]["prompt"], by[a["id"]]["aspect_ratio"], by[a["id"]]["transparent"]
    known = {a["id"] for a in spec.get("art", [])}
    g["art"] = [a for a in g.get("art", []) if a["id"] in known]


def hf_guide(c: dict, r: dict, fmt: str, prev: dict | None = None, request: str = "", plan_only: bool = False, spec: dict | None = None,
             folder: Path | None = None, stem: str = "") -> dict:
    """힉스필드 요청서: 글자 없는 장면 그림 지시문 (글자는 HTML로 레퍼 배치대로 얹음).
    prev+request가 있으면 요청한 부분만 고침 (안 바뀐 그림은 그대로 → 다시 안 그림)."""
    from team import ask
    chars = json.loads((ROOT / "assets" / "chars" / "higgsfield_refs.json").read_text(encoding="utf-8"))
    body = {k: v for k, v in c.items() if k in ("hook", "cover_title", "cover_sub", "items", "closing", "expression", "meaning", "script", "scenes", "slides", "language", "theme")}
    pl = (c.get("plan") or {}).get("pick") or {}
    if plan_only and pl:  # 기획안을 통째로 바꾼 직후: 옛 시안 글(표지·카드)은 낡았으니 기획안 장 구성만 기준으로
        body = {k: c.get(k) for k in ("expression", "meaning", "language", "theme")}
    arts = _art_of(spec or {})
    drawn = {a["id"]: a for a in arts if folder and (folder / "art" / f"{stem}_{a['id']}.png").exists()}  # 이미 그린 그림
    task = ("스티디365 인스타 콘텐츠 그림을 힉스필드 이미지 AI(gpt_image_2_6)로 그려요. **힉스필드는 글자 없는 장면 그림만** 그리고, "
            "제목·카드·외국어 글자는 시안 화면(HTML)이 레퍼 배치대로 그림 위에 얹어요. Claude가 이 요청서를 그대로 힉스필드에 넣어 바로 그리니까, "
            "한 번에 멋지게 나오는 정확한 요청서를 써 주세요. 좋은 예(실제로 잘 나온 지시문): "
            "'Flat 2D cartoon illustration in a clean modern Korean webtoon/animation style with bold simple shapes, soft cel shading and muted warm colors, "
            "like a TV cartoon still. Our round green character ... stands in the foreground on a morning street in front of a beige Japanese house with a street lamp, "
            "looking hungover and sleepy with half-closed droopy eyelids, a crumpled paper party hat from last night still on its head, nervously typing an apology on its phone. "
            "A small analog clock in the background shows it is late. Close, slightly low camera framing ... keep the lower third simpler and darker as empty space for a title overlay. "
            "Soft daylight, pale blue sky. No text, no letters.'\n")
    if prev:
        task += ("\n[지금 요청서]\n" + json.dumps({k: prev.get(k) for k in ("style", "characters", "slides", "art", "check")}, ensure_ascii=False) +
                 f"\n\n담당자 수정 요청: 「{request}」\n→ 요청(과 바뀐 시안 내용)에 해당하는 그림·항목만 고치세요. **상관없는 그림은 prompt를 글자 하나 바꾸지 말고 그대로** 돌려주세요 "
                 "(그대로면 다시 안 그려서 크레딧을 아껴요).\n\n")
    g = ask(HF_GUIDE, task + (
        f"- 우리 캐릭터: 거북이 = {chars['turtle_desc']} (머리띠 없음) / 토끼 = {chars['bunny_desc']}. 힉스필드에 캐릭터 참고 그림을 같이 넣어요.\n"
        "- **레퍼에 인물·일러스트가 있으면 그 역할·포즈·표정·크기를 거북이·토끼가 그대로 연기** (예: 레퍼 표지에 양아치가 쪼그려 앉아 째려보면 → "
        "거북이·토끼가 교복 차림 양아치처럼 쪼그려 앉아 째려보는 장면, 레퍼 인물만큼 크게). 구석 장식 X. 기획안에 없는 연출을 새로 넣지 말 것.\n"
        "- art는 아래 [그릴 그림 목록]의 id마다 하나씩 (id·개수 그대로). 각 그림이 들어가는 장의 글자 자리를 비우게 쓰세요. slides는 시안의 장마다 하나씩.\n\n"
        f"{__import__('draw').HF_RULES}\n"
        f"[레퍼런스] @{r.get('username')} · {r.get('format')}\n화면: {r.get('layout')}\n구성: {r.get('structure')}\n캡션 일부: {(r.get('caption') or '')[:300]}\n\n"
        f"[기획안 장 구성]\n" + "\n".join(f"{x['no']}장: {x['text']} (그림: {x['visual']})" for x in pl.get("slides", []))
        + f"\n\n[그릴 그림 목록 (디자인이 정한 그림 자리)]\n" + json.dumps([{k: a.get(k) for k in ("id", "aspect", "transparent", "used_in", "prompt")} for a in arts], ensure_ascii=False)
        + (f"\n\n[이미 그린 그림 — 담당자 요청이 이 그림을 바꾸라는 게 아니면 redraw=false로 두세요 (그 그림을 그대로 써요, 크레딧 아낌)]\n"
           + json.dumps([{"id": i, "지금 지시문": a.get("prompt"), "쓰이는 장": a.get("used_in")} for i, a in drawn.items()], ensure_ascii=False) if drawn else "")
        + (f"\n\n담당자 요청: 「{request}」" if request and not prev else "")
        + f"\n\n[시안 내용]\n{json.dumps(body, ensure_ascii=False)[:9000]}"), effort="medium", max_tokens=32000)
    for a in g.get("art", []):  # 다시 그릴 필요 없는 그림: 지시문을 그린 그대로 두고 '그려 둠'으로 기록 → 대기열에 안 오름
        d = drawn.get(a["id"])
        if d and not a.get("redraw"):
            a["prompt"], a["visual"] = d["prompt"], a.get("visual", "") + " (이미 그려 둔 그림 그대로)"
            img = {"id": a["id"], "path": (folder / "art" / f"{stem}_{a['id']}.png").relative_to(ROOT).as_posix(),
                   "prompt": __import__("draw").full_prompt(a), "at": __import__("draw").now()}
            c["hf_images"] = [i for i in c.get("hf_images", []) if i.get("id") != a["id"]] + [img]
    if spec is not None:
        apply_art(spec, g)
    g["made_at"] = __import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M")
    return g


def _ref_of(day: str, c: dict) -> dict:
    try:
        refs = {x["id"]: x for x in json.loads((POSTS / day / "refs.json").read_text(encoding="utf-8"))["refs"]}
    except FileNotFoundError:
        refs = {}
    return refs.get((c.get("ref") or {}).get("id")) or c.get("ref") or {}


def guide_cli(day: str, slot: str, stem: str):
    """이미 만든 시안에 힉스필드 요청서만 만들기: python ref_flow.py guide 2026-12-10 ja c1"""
    import draw
    f = POSTS / day / slot / f"{stem}.json"
    c = json.loads(f.read_text(encoding="utf-8"))
    po = __import__("os").environ.get("GUIDE") == "plan"  # data=plan → 기획안 장 구성만 기준으로 (옛 시안 글 무시)
    sf = f.parent / f"design_{stem}.json"
    spec = json.loads(sf.read_text(encoding="utf-8"))
    c["hf_guide"] = hf_guide(c, _ref_of(day, c), c.get("format", "carousel"), plan_only=po, spec=spec, folder=f.parent, stem=stem)
    sf.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
    draw.say(c, "Claude", "힉스필드 요청서를 " + ("기획안 기준으로 " if po else "") + "새로 만들었어요. " + draw.queue(c, "요청서 새로 만듦"))
    f.write_text(json.dumps(c, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{day}/{slot}/{stem}: 힉스필드 요청서 {len(c['hf_guide']['slides'])}장 · {c['draw']}")


def guide_save(day: str, slot: str, stem: str, data: str):
    """대시보드에서 담당자가 고친 요청서 저장 → 바뀐 장만 다시 그리기."""
    import draw
    f = POSTS / day / slot / f"{stem}.json"
    c = json.loads(f.read_text(encoding="utf-8"))
    g = json.loads(base64.b64decode(data).decode("utf-8"))
    c["hf_guide"] = {**c.get("hf_guide", {}), **g, "edited_at": __import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M")}
    sf = f.parent / f"design_{stem}.json"
    spec = json.loads(sf.read_text(encoding="utf-8"))
    apply_art(spec, c["hf_guide"])
    sf.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
    draw.say(c, "담당자", "요청서를 직접 고쳤어요")
    draw.say(c, "Claude", draw.queue(c, "담당자가 요청서 고침"))
    f.write_text(json.dumps(c, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{day}/{slot}/{stem}: 요청서 수정 저장 · {c['draw']}")


def draw_approve(day: str, slot: str, stem: str):
    """5크레딧 넘는 그리기를 담당자가 '진행'으로 승인."""
    import draw
    f = POSTS / day / slot / f"{stem}.json"
    c = json.loads(f.read_text(encoding="utf-8"))
    if (c.get("draw") or {}).get("status") in ("승인 필요", "멈춤"):
        c["draw"].update(status="대기", approved_at=draw.now(), why="")
        draw.say(c, "담당자", f"진행 (약 {c['draw']['est']}크레딧)")
        draw.say(c, "Claude", "승인 받았어요. 평일 9~19시엔 10분 안에 힉스필드로 자동으로 그려요 (그 밖엔 Claude에게 “그림 그려줘”)")
    f.write_text(json.dumps(c, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{day}/{slot}/{stem}: {c.get('draw')}")


def make(day: date, picks: str, history: list[dict]):
    from generate import generate_lang, generate_news
    folder_day = POSTS / day.isoformat()
    data = json.loads((folder_day / "refs.json").read_text(encoding="utf-8"))
    refs = {r["n"]: r for r in data["refs"]}
    failed = []
    for n, slot_over in parse_picks(picks):
        r = refs.get(n)
        if not r:
            print(f"{n}번 레퍼가 없어요"); failed.append(n); continue
        slot = slot_over or r["slot"]
        lang = SLOTS[slot]["language"]
        fmt = FMT_OF[r["format"]]
        folder = folder_day / slot
        folder.mkdir(parents=True, exist_ok=True)
        k = max([int(p.stem[1:]) for p in folder.glob("c*.json")] or [0]) + 1
        try:
            with tempfile.TemporaryDirectory() as td:
                imgs = ref_images(r, Path(td))
                recent = [h["expression"] for h in history if h.get("slot") == slot]
                ref_opt = {**r, "group": r["group"]}
                plan = team_plan(r, slot, fmt, recent)  # 기획자 3명 경쟁 → 검수 → 동료 의견 → 최종 기획안
                hint = plan_hint(plan["pick"]) if plan else ""
                if slot == "news":
                    c = generate_news(day, recent, 1, "reel" if fmt == "reel" else "carousel", opts=[ref_opt], hint=hint)[0]
                else:
                    c = generate_lang(day, lang, recent, 1, fmt, opts=[ref_opt], hint=hint)[0]
                if plan:
                    c["plan"] = plan
                c["format"] = fmt
                from tag_pick import apply as tag_apply
                tag_apply(c, SLOT_GROUP[slot])
                spec = design(c, r, imgs, fmt)
                stem = f"c{k}"
                c["ref"] = {key: r.get(key) for key in ("id", "username", "group", "format", "like_count", "x_median", "permalink",
                                                        "production", "people", "layout", "structure", "duration")}
                c["ref_pick"] = n
                c["ref_copied"] = spec["copied"]
                c["art_status"] = "그림 대기" if spec.get("art") else "완료"
                try:
                    import draw
                    c["hf_guide"] = hf_guide(c, r, fmt, spec=spec)
                    draw.say(c, "Claude", "기획안과 힉스필드 요청서를 만들었어요. " + draw.queue(c, "새 시안"))
                except Exception as ex:  # noqa: BLE001
                    print(f"힉스필드 요청서 실패: {ex}")
                (folder / f"design_{stem}.json").write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
                (folder / f"{stem}.json").write_text(json.dumps(c, ensure_ascii=False, indent=2), encoding="utf-8")
                if spec.get("art"):  # 그림은 Claude 대화에서 힉스필드로 그려 art/ 에 올린 뒤 finish
                    _render(spec, folder, stem, fmt, lang)  # 미리보기 (그림 자리에 기본 캐릭터)
                    print(f"레퍼 {n}번 → {slot} 시안 {k}: 그림 {len(spec['art'])}개 필요")
                    for a in spec["art"]:
                        print(f"  ART {slot}/{stem}_{a['id']} [{a['aspect']}{', 투명' if a['transparent'] else ''}] {a['prompt']}")
                else:
                    _polish(c, r, imgs, spec, folder, stem, fmt, lang)
                print(f"레퍼 {n}번(@{r['username']}) → {slot} 시안 {k}: {c.get('expression')}")
        except Exception as ex:
            import traceback; traceback.print_exc()
            failed.append(n)
    data["picked"] = sorted(set(data.get("picked", [])) | {n for n, _ in parse_picks(picks)} - set(failed))
    try:  # 만들 때마다 오늘의 레퍼 성적표도 최신 숫자로
        from ref_stats import enrich
        if __import__("os").environ.get("IG_ACCESS_TOKEN"):
            enrich(data["refs"])
    except Exception as ex:
        print(f"성적표 갱신 실패: {ex}")
    (folder_day / "refs.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return failed


# ───────────────────────── 레퍼 바꾸기 (마음에 안 드는 레퍼 → 다른 계정의 다른 게시물) ─────────────────────────
def _alt(r: dict) -> dict:
    """후보로 보여 줄 때 필요한 것만."""
    return {k: r.get(k) for k in ("id", "username", "group", "format", "like_count", "x_median", "permalink", "why_it_works",
                                  "production", "people", "layout", "structure", "borrow", "automatable", "duration")} |         {"caption": (r.get("caption") or "")[:300]}


def swap(day: date, which: str) -> list[int]:
    """which: '3,5' 또는 'all'(아직 시안을 안 만든 레퍼 전부) 또는 '3=레퍼id'(보여 준 후보 중 하나로).
    같은 분야에서 오늘 목록에 없는 계정으로 바꾸고, 그다음 후보 2개도 같이 남겨 담당자가 고를 수 있게 한다."""
    import time
    f = POSTS / day.isoformat() / "refs.json"
    data = json.loads(f.read_text(encoding="utf-8"))
    picked = set(data.get("picked", []))
    toks = [t for t in which.replace(" ", "").split(",") if t]
    if which.strip() == "all":
        toks = [str(r["n"]) for r in data["refs"] if r["n"] not in picked]
    seen = set(data.get("seen", [])) | {r["id"] for r in data["refs"]}  # 오늘 한 번이라도 보여 준 건 다시 안 냄
    shown_users = set(data.get("seen_users", [])) | {r["username"] for r in data["refs"]}
    rnd = random.Random(time.time())
    pool = sorted(_pool(day, seen), key=_score(rnd), reverse=True)
    pool += sorted([r for r in _pool(day, seen, min_likes=0) if r not in pool], key=_score(rnd), reverse=True)
    full = {r["id"]: r for r in json.loads(VISUAL_REFS.read_text(encoding="utf-8"))}
    hist = json.loads(HISTORY.read_text(encoding="utf-8")) if HISTORY.exists() else {}
    done = []
    for tok in toks:
        n, _, want = tok.partition("=")
        n = int(n)
        i = next((k for k, r in enumerate(data["refs"]) if r["n"] == n), None)
        if i is None or n in picked:
            continue
        old = data["refs"][i]
        if want:  # 담당자가 후보 중 하나를 고름 → 지금 것과 맞바꿈 (지금 것은 후보로 내려감)
            alts = old.get("alts") or []
            new = next((a for a in alts if a["id"] == want), None)
            if not new:
                print(f"{n}번: 고른 후보({want})를 찾지 못했어요"); continue
            new = {**full.get(want, {}), **new}
            rest = [a for a in alts if a["id"] != want] + [_alt(old)]
        else:
            users = {r["username"] for r in data["refs"]}
            same = [r for r in pool if r["group"] == old["group"] and r["id"] not in seen]
            order = [r for r in same if r["username"] not in users | shown_users] +                     [r for r in same if r["username"] in shown_users and r["username"] not in users] +                     [r for r in same if r["username"] in users]
            got, us = [], set()
            for r in order:  # 계정이 겹치지 않게 3개 (내가 고른 것 + 후보 2개)
                if r["username"] not in us:
                    got.append(r); us.add(r["username"])
                if len(got) == 3:
                    break
            if not got:
                print(f"{n}번: 같은 분야에 바꿀 레퍼가 더 없어요"); continue
            new, rest = got[0], [_alt(r) for r in got[1:]]
            for r in got:
                seen.add(r["id"]); shown_users.add(r["username"])
        data["refs"][i] = {"n": n, "slot": old["slot"], **{k: new.get(k) for k in REF_KEYS}, "alts": rest}
        hist[new["id"]] = day.isoformat()
        done.append(n)
        print(f"{n}번: @{old['username']} → @{new['username']} ({new['format']}) · 다른 후보 " + ", ".join(f"@{a['username']}" for a in rest))
    data["seen"], data["seen_users"] = sorted(seen), sorted(shown_users)
    from ref_stats import enrich
    enrich(data["refs"])
    f.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    HISTORY.write_text(json.dumps(hist, ensure_ascii=False, indent=0), encoding="utf-8")
    return done


# ───────────────────────── 시안 고치기 (대시보드에 적은 수정사항) ─────────────────────────
TEXT_FIELDS = ("expression", "meaning", "ig_caption", "threads_text")


def _edit_schema(fmt: str) -> dict:
    d = REEL_SCHEMA if fmt == "reel" else FEED_SCHEMA
    return {"type": "object", "additionalProperties": False,
            "required": ["summary", "expression", "meaning", "ig_caption", "threads_text", "hashtags", "design"],
            "properties": {"summary": {"type": "string", "description": "무엇을 어떻게 고쳤는지 쉬운 말로 1~2문장"},
                           "expression": {"type": "string"}, "meaning": {"type": "string"},
                           "ig_caption": {"type": "string"}, "threads_text": {"type": "string", "description": "500자 이하"},
                           "hashtags": {"type": "array", "items": {"type": "string"}}, "design": d}}


def edit(day: date, slot: str, stem: str, request: str):
    import re
    folder = POSTS / day.isoformat() / slot
    c = json.loads((folder / f"{stem}.json").read_text(encoding="utf-8"))
    shown = request
    m = re.match(r"\[기획안 교체:(\d)\]", request.strip())
    if m and (c.get("plan") or {}).get("alts"):  # 대시보드 '이 기획으로 바꾸기' → 대안 기획안을 선정안과 맞바꿈
        pl = c["plan"]
        k = int(m.group(1))
        pl["pick"], pl["alts"][k] = {**pl["alts"][k], "log": [], "chosen_by": "담당자"}, {kk: v for kk, v in pl["pick"].items() if kk != "log"}
        shown = f"다른 기획안으로 바꾸기: {pl['pick']['by']} 「{pl['pick']['title']}」"
        request = ("이 시안을 아래 기획안으로 통째로 바꿔 주세요. 표현·훅·장마다 글자·캡션·쓰레드 글·해시태그를 새 기획안에 맞게 모두 다시 쓰고, "
                   "화면 디자인(레퍼를 닮은 배치·색)은 유지하되 장 수와 그림은 새 기획에 맞게 바꾸세요. 그림이 새로 필요하면 새 id로.\n\n" + plan_hint(pl["pick"]))
    if request.strip().startswith("[다시 기획]") and not m:  # 대시보드 '레퍼대로 다시 기획' → 같은 레퍼로 기획 회의부터 다시
        r = _ref_of(day.isoformat(), c)
        plan = team_plan(r, slot, c.get("format", "carousel"), [])
        if plan:
            old = (c.get("plan") or {}).get("pick")
            c["plan"] = plan
            if old:
                c["plan"]["alts"] = (plan.get("alts") or [])[:2] + [{k: v for k, v in old.items() if k != "log"}]
            m = True  # 요청서도 처음부터 새로
            shown = f"레퍼대로 다시 기획: {plan['pick']['by']} 「{plan['pick']['title']}」" + (f" — {request.strip()[7:].strip()}" if request.strip()[7:].strip() else "")
            request = ("이 시안을 아래 새 기획안으로 통째로 바꿔 주세요. 표현·훅·장마다 글자·캡션·쓰레드 글·해시태그를 새 기획안에 맞게 모두 다시 쓰고, "
                       "화면 디자인(레퍼를 닮은 배치·색)은 유지하되 장 수와 그림은 새 기획에 맞게 바꾸세요.\n\n" + plan_hint(plan["pick"]))
    only = None
    mp = re.match(r"\[([\d,\s]+)장만\]\s*", request.strip())
    if mp and not m:  # 대시보드에서 장을 골라 보낸 수정: 그 장만 고침
        only = {int(x) for x in re.findall(r"\d+", mp.group(1))}
        request = (f"{', '.join(map(str, sorted(only)))}장만 고쳐 주세요. 다른 장은 HTML·글자·그림을 글자 하나도 바꾸지 마세요. "
                   "그 장에서 바꿀 필요 없는 그림은 그대로 두세요(그림 id 유지).\n요청: " + request.strip()[mp.end():])
    spec = json.loads((folder / f"design_{stem}.json").read_text(encoding="utf-8"))
    fmt, lang = c["format"], SLOTS[slot]["language"]
    mine = sorted(folder.glob(f"{stem}-*.jpg")) or sorted(folder.glob(f"{stem}.jpg")) or sorted(folder.glob(f"{stem}_cover.jpg"))
    content = [{"type": "text", "text": "[지금 시안 화면]"}] + [_img(p, 560) for p in mine[:10]]
    content.append({"type": "text", "text": (
        f"담당자가 이 시안을 이렇게 고쳐 달라고 했어요:\n「{request}」\n\n"
        "요청한 부분만 고치고 나머지(디자인·문장·사실)는 그대로 두세요. 요청이 글이면 글을, 화면이면 HTML을 고치세요. "
        "새 그림이 필요하면 design.art에 새 id로 추가하세요(기존 그림 id는 그대로 쓰면 그 그림이 유지돼요). "
        "해시태그는 요청이 없으면 지금 것을 그대로 주세요.\n\n"
        f"{RULES}\n\n[지금 HTML]\n{json.dumps(spec, ensure_ascii=False)}\n\n[지금 시안 내용]\n{_content_text(c)}\n"
        f"[인스타 캡션]\n{c.get('ig_caption')}\n[쓰레드 글]\n{c.get('threads_text')}\n[해시태그]\n{' '.join(c.get('hashtags') or [])}")})
    out = _ask(content, _edit_schema(fmt), effort="medium")  # 수정은 빠르게
    for k in TEXT_FIELDS:
        c[k] = out[k]
    c["threads_text"] = c["threads_text"][:500]
    c["hashtags"] = ["#" + t.lstrip("#").replace(" ", "") for t in out["hashtags"]][:15]
    if c.get("hashtag_notes"):
        keep = {t["tag"] for t in c["hashtag_notes"]}
        if keep != set(c["hashtags"]):
            c["hashtag_notes"] = [t for t in c["hashtag_notes"] if t["tag"] in c["hashtags"]] + \
                [{"tag": t, "size": "요청 반영", "why": "수정 요청으로 추가"} for t in c["hashtags"] if t not in keep]
        from tag_pick import attach
        c["hashtag_notes"] = attach(c["hashtag_notes"], SLOT_GROUP[slot])
    if not c.get("hashtag_notes"):  # 예전 시안이면 해시태그 성과 분석도 같이
        from tag_pick import apply as tag_apply
        tag_apply(c, SLOT_GROUP[slot])
    spec2 = out["design"]
    if only:  # 고르지 않은 장은 원래 HTML 그대로 (장 수가 같을 때)
        key = "slides" if spec.get("slides") else "scenes"
        a, b = spec.get(key) or [], spec2.get(key) or []
        if len(a) == len(b):
            spec2[key] = [b[i] if (i + 1) in only else a[i] for i in range(len(a))]
    keep_art(spec, spec2)
    have = art_files(folder, stem, spec2)
    missing = [a for a in spec2.get("art", []) if a["id"] not in have]
    _render(spec2, folder, stem, fmt, lang)
    for p in folder.glob(f"_{stem}_snap*.jpg"):
        p.unlink()
    if missing:
        c["art_status"] = "그림 대기"
        for a in missing:
            print(f"  ART {slot}/{stem}_{a['id']} [{a['aspect']}{', 투명' if a['transparent'] else ''}] {a['prompt']}")
    from datetime import datetime, timezone, timedelta as td
    c.setdefault("edits", []).append({"request": shown, "summary": out["summary"],
                                      "at": datetime.now(timezone(td(hours=9))).strftime("%m-%d %H:%M")})
    import draw
    draw.say(c, "담당자", shown)
    line = out["summary"]
    try:  # 그림 요청서도 같이 고침 → 바뀐 장만 힉스필드로 다시 그림
        prev = None if m else c.get("hf_guide")
        c["hf_guide"] = hf_guide(c, _ref_of(day.isoformat(), c), fmt, prev=prev, request=shown, plan_only=bool(m), spec=spec2, folder=folder, stem=stem)
        line += " " + draw.queue(c, shown)
    except Exception as ex:  # noqa: BLE001
        print(f"요청서 고치기 실패: {ex}")
        line += " (그림 요청서는 못 고쳤어요 — 다시 말씀해 주세요)"
    draw.say(c, "Claude", line)
    (folder / f"design_{stem}.json").write_text(json.dumps(spec2, ensure_ascii=False), encoding="utf-8")
    (folder / f"{stem}.json").write_text(json.dumps(c, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{slot}/{stem} 수정: {out['summary']}")


def restat(day: date):
    """오늘의 레퍼 숫자·등급·추천만 다시 계산."""
    from ref_stats import enrich
    f = POSTS / day.isoformat() / "refs.json"
    data = json.loads(f.read_text(encoding="utf-8"))
    enrich(data["refs"])
    f.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    for r in data["refs"]:
        st = r["stats"]
        print(f"{r['n']:>2} @{r['username']:<20} {st['grade']} 점수 {st['score']:>5} 좋아요 {st.get('likes')} 댓글 {st.get('comments')} "
              f"조회 {st.get('views')} 팔로워 {st.get('followers')} 평균의 {st.get('x_median')}배 반응률 {st.get('er')}% {'★추천' if r['recommend'] else ''}")


def _shelve(cj: Path, stamp: str) -> bool:
    """시안 하나를 목록에서 빼서 같은 슬롯의 _cancelled 폴더로 옮김 (지우지 않음). 게시된 건 그대로."""
    import shutil
    c = json.loads(cj.read_text(encoding="utf-8"))
    folder, stem = cj.parent, cj.stem
    if (c.get("status") or "") == "게시됨":
        print(f"{folder.name}/{stem}: 이미 게시돼서 그대로 둠")
        return False
    dest = folder / "_cancelled"
    dest.mkdir(exist_ok=True)
    files = [cj, folder / f"design_{stem}.json", *folder.glob(f"{stem}-*.jpg"), *folder.glob(f"{stem}.jpg"), *folder.glob(f"{stem}.mp4"),
             *folder.glob(f"{stem}_*.jpg"), *folder.glob(f"hf_{stem}_*"), *(folder / "art").glob(f"{stem}_*")]
    for x in files:
        if x.exists():
            shutil.move(str(x), str(dest / f"{stamp}_{x.name}"))
    return True


def _repick(folder_day: Path, refs_n: set):
    """시안이 하나도 안 남은 레퍼는 '고른 레퍼'에서 빼서 다시 고를 수 있게."""
    f = folder_day / "refs.json"
    if not f.exists():
        return
    data = json.loads(f.read_text(encoding="utf-8"))
    left = {json.loads(x.read_text(encoding="utf-8")).get("ref_pick") for x in folder_day.glob("*/c*.json")}
    data["picked"] = [x for x in data.get("picked", []) if not (x in refs_n and x not in left)]
    f.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def unpick(day: str, n: int):
    """레퍼 선택 취소: 그 레퍼로 만든 시안을 목록에서 빼고(지우지 않고 _cancelled 폴더로 옮김) 다시 고를 수 있게."""
    from datetime import datetime
    folder_day = POSTS / day
    stamp = datetime.now().strftime("%m%d%H%M")
    moved = [f"{cj.parent.name}/{cj.stem}" for cj in sorted(folder_day.glob("*/c*.json"))
             if json.loads(cj.read_text(encoding="utf-8")).get("ref_pick") == n and _shelve(cj, stamp)]
    _repick(folder_day, {n})
    print(f"{day} 레퍼 {n}번 선택 취소 · 뺀 시안: {', '.join(moved) or '없음'} (posts/{day}/슬롯/_cancelled 에 보관)")


def cancel(day: str, slot: str, stem: str):
    """시안 하나 빼기 (대시보드 시안 카드의 '이 시안 빼기')."""
    from datetime import datetime
    folder_day = POSTS / day
    cj = folder_day / slot / f"{stem}.json"
    n = json.loads(cj.read_text(encoding="utf-8")).get("ref_pick")
    ok = _shelve(cj, datetime.now().strftime("%m%d%H%M"))
    if n is not None:
        _repick(folder_day, {n})
    print(f"{day} {slot}/{stem} " + ("뺌 (_cancelled 에 보관)" if ok else "그대로"))


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "unpick":  # unpick 날짜 - 레퍼번호
    unpick(sys.argv[2], int(sys.argv[4]))
if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "cancel":  # cancel 날짜 슬롯 시안
    cancel(sys.argv[2], sys.argv[3], sys.argv[4])
if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] in ("guide", "guide-save", "approve", "trend-design", "trend-edit"):
    if sys.argv[1] == "guide":
        guide_cli(sys.argv[2], sys.argv[3], sys.argv[4])
    elif sys.argv[1] == "approve":
        draw_approve(sys.argv[2], sys.argv[3], sys.argv[4])
    elif sys.argv[1] == "trend-design":  # 트렌드 기획안 그림 방향 다시 쓰기: trend-design 파일 - 번호(비우면 전부)
        import brand_memes
        brand_memes.redesign(sys.argv[2], sys.argv[4])
    elif sys.argv[1] == "trend-edit":  # 트렌드 기획안 수정 채팅: trend-edit 파일 - 번호 (요청은 GUIDE)
        import brand_memes
        brand_memes.chat_edit(sys.argv[2], int(sys.argv[4]), __import__("os").environ["GUIDE"])
    else:
        guide_save(sys.argv[2], sys.argv[3], sys.argv[4], __import__("os").environ["GUIDE"])
