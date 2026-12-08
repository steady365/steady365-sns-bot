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

from config import MODEL, SLOTS, TTS_VOICE
from design import ASSETS, CJK, FIT_JS, font_css, shoot, uri

ROOT = Path(__file__).parent
POSTS = ROOT / "posts"
VISUAL_REFS = ROOT / "research" / "visual_refs.json"
HISTORY = ROOT / "research" / "data" / "ref_history.json"
GROUP_SLOT = {"영어": "en", "일본어": "ja", "중국어": "zh", "뉴스": "news"}
FMT_OF = {"reel": "reel", "carousel": "carousel", "image": "card"}
KO_VOICE = "ko-KR-SunHiNeural"
PER_GROUP = 3
NO_REPEAT_DAYS = 30


# ───────────────────────── 1) 오늘의 레퍼 12 ─────────────────────────
# 우리 고객은 한국인 — 한국어로 한국인에게 말하는 게시물만, 정치·자극적인 소재는 빼기
BLOCK = ("선거", "정치", "대통령", "민주당", "국민의힘", "트럼프", "democrat", "republican", "election", "vote", "trump",
         "멘헤라", "집착", "야쿠자", "조폭", "19금", "섹시", "음주", "도박")


def for_korean(r: dict) -> bool:
    cap = r.get("caption") or ""
    letters = [ch for ch in cap if ch.isalpha()]
    hangul = sum("가" <= ch <= "힣" for ch in letters)
    if not letters or hangul / len(letters) < 0.35:  # 캡션이 한국어가 아니면 한국인 대상이 아님
        return False
    text = (cap + " " + (r.get("structure") or "")).lower()
    return not any(w in text for w in BLOCK)

def pick_daily(day: date) -> list[dict]:
    refs = json.loads(VISUAL_REFS.read_text(encoding="utf-8"))
    hist = json.loads(HISTORY.read_text(encoding="utf-8")) if HISTORY.exists() else {}
    cutoff = (day - timedelta(days=NO_REPEAT_DAYS)).isoformat()
    recent = {k for k, v in hist.items() if v >= cutoff and v != day.isoformat()}
    ok = [r for r in refs if r.get("source") == "account" and r["automatable"] != "어려움" and r["id"] not in recent
          and not (r["format"] == "reel" and r["people"] == "얼굴 나옴") and for_korean(r)]
    rnd = random.Random(day.toordinal())
    score = lambda r: min(r.get("x_median") or 1, 30) * 3 + min((r.get("like_count") or 0) / 20000, 30) + rnd.random() * 8
    used_users, out = set(), []
    for g in GROUP_SLOT:
        pool = sorted([r for r in ok if r["group"] == g], key=score, reverse=True)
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
    keys = ("id", "username", "group", "format", "like_count", "x_median", "permalink", "duration", "production", "people",
            "layout", "structure", "why_it_works", "borrow", "automatable", "caption")
    items = [{"n": i + 1, "slot": GROUP_SLOT[r["group"]], **{k: r.get(k) for k in keys}} for i, r in enumerate(out)]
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
REEL_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["copied", "scenes"],
    "properties": {
        "copied": FEED_SCHEMA["properties"]["copied"],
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
- 쓸 수 있는 그림: {{{{MASCOT}}}} = 스티디365 초록 캐릭터(투명 PNG, 정면, 서 있는 모습). {{{{PHOTO:이름}}}} = 실사 배경 사진 ({', '.join(PHOTOS)}).
  레퍼에 캐릭터·일러스트가 있으면 MASCOT으로, 실사 사진이 있으면 PHOTO로 바꾸세요. 그 밖의 외부 이미지·URL은 쓰지 마세요. 아이콘·도형·버튼·말풍선·표는 HTML/CSS로 직접 그리세요.
- 레퍼의 화면을 최대한 그대로 닮게: 배경색, 글씨 위치·정렬·크기 비율·굵기·색, 강조 방식(형광펜·밑줄·색 글자·칩·버튼), 여백, 요소 개수와 배치, 장 순서.
  글씨 크기는 레퍼 화면 폭 대비 글자 높이 비율을 그대로 맞추세요(레퍼가 화면을 크게 채우면 우리도 크게, 휴대폰에서 한눈에 읽히게). 레퍼에 없는 큰 빈 공간을 남기지 마세요.
  사진(PHOTO)은 내용과 어울리는 것만 쓰고, 어울리는 게 없으면 레퍼의 색감을 닮은 단색·그라데이션 배경으로 대신하세요.
  처음 보는 사람이 '이 계정 스타일이네' 할 정도로. 단, 레퍼의 로고·계정명·캐릭터 그림·문구는 쓰지 말고 스티디365 내용으로 바꾸세요.
- 스티디365 표시는 작게 한 군데만(예: 구석에 '스티디365'). 가짜 폰 화면·메신저 UI를 새로 만들지 마세요(레퍼에 있어도 단순한 도형으로).
- 외국어에는 정확한 읽기(후리가나·병음)와 한국어 뜻을 같이 보여 주세요. 내용은 아래 [시안 내용]에서만 가져오고 사실을 바꾸지 마세요."""


def _client():
    return anthropic.Anthropic()


def _ask(content: list, schema: dict) -> dict:
    with _client().beta.messages.stream(
        model=MODEL, max_tokens=48000, betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        thinking={"type": "adaptive"},
        output_config={"effort": "high", "format": {"type": "json_schema", "schema": schema}},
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
def _page(body: str, w: int, h: int) -> str:
    body = body.replace("{{MASCOT}}", uri(ASSETS / "mascot.png"))
    for name in PHOTOS:
        body = body.replace("{{PHOTO:" + name + "}}", uri(ASSETS / "bg" / f"{name}.jpg"))
    return (f"<!doctype html><html><head><meta charset='utf-8'><style>{font_css()}"
            f"html,body{{margin:0;padding:0;width:{w}px;height:{h}px;overflow:hidden}}"
            f"body{{font-family:'PD',{CJK};position:relative;-webkit-font-smoothing:antialiased}}*{{box-sizing:border-box}}</style></head>"
            f"<body>{body}{FIT_JS}</body></html>")


def shoot_feed(spec: dict, folder: Path, stem: str) -> list[Path]:
    w, h = map(int, spec["size"].split("x"))
    slides = spec["slides"]
    paths = [folder / f"{stem}.jpg"] if len(slides) == 1 else [folder / f"{stem}-{i + 1}.jpg" for i in range(len(slides))]
    shoot([_page(s["html"], w, h) for s in slides], paths, w, h)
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
        shoot([_page(s["html"], W, H) for s in sc], frames, W, H)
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
def parse_picks(s: str) -> list[tuple[int, str | None]]:
    out = []
    for tok in s.replace(" ", "").split(","):
        if tok:
            n, _, slot = tok.partition(":")
            out.append((int(n), slot or None))
    return out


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
                if slot == "news":
                    c = generate_news(day, recent, 1, "reel" if fmt == "reel" else "carousel", opts=[ref_opt])[0]
                else:
                    c = generate_lang(day, lang, recent, 1, fmt, opts=[ref_opt])[0]
                c["format"] = fmt
                spec = design(c, r, imgs, fmt)
                stem = f"c{k}"
                mine = shoot_reel(spec, folder, stem, lang) if fmt == "reel" else shoot_feed(spec, folder, stem)
                spec2 = revise(c, r, imgs, mine, spec, fmt)
                for p in folder.glob(f"_{stem}_snap*.jpg"):
                    p.unlink()
                for p in [*folder.glob(f"{stem}.*"), *folder.glob(f"{stem}-*.jpg")]:
                    if p.suffix != ".json":
                        p.unlink()
                if fmt == "reel":
                    for p in shoot_reel(spec2, folder, stem, lang):
                        p.unlink()
                else:
                    shoot_feed(spec2, folder, stem)
                c["ref"] = {key: r.get(key) for key in ("id", "username", "group", "format", "like_count", "x_median", "permalink",
                                                        "production", "people", "layout", "structure", "duration")}
                c["ref_pick"] = n
                c["ref_copied"] = spec2["copied"]
                (folder / f"design_{stem}.json").write_text(json.dumps(spec2, ensure_ascii=False), encoding="utf-8")
                (folder / f"{stem}.json").write_text(json.dumps(c, ensure_ascii=False, indent=2), encoding="utf-8")
                print(f"레퍼 {n}번(@{r['username']}) → {slot} 시안 {k}: {c.get('expression')}")
        except Exception as ex:
            import traceback; traceback.print_exc()
            failed.append(n)
    data["picked"] = sorted(set(data.get("picked", [])) | {n for n, _ in parse_picks(picks)} - set(failed))
    (folder_day / "refs.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return failed
