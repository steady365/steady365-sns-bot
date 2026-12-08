"""세로 릴스(1080x1920) 자동 렌더 — 잘된 릴스의 '레터박스' 구성 그대로.

화면 구성 (k_taiyu 24.9만 · siizu9_ 20만 · ghungsong 61만 공통):
  위 검은 띠: 영상 내내 고정되는 2줄 제목 (1줄 흰색, 2줄 노란색)
  가운데: 실사 화면 (사진을 천천히 확대해 영상처럼 보이게)
  화면 위: 표현이 한 단계씩 쌓이는 자막 상자 (siizu9_ '사과하는 법' 계단식)
  아래: 말하는 내용을 그대로 따라가는 자막
언어: 상황 → (어색한 말) → 원어민 표현(2번) → 예문 → 저장 유도      15~25초
뉴스: 헤드라인 카드 → 3단 설명 → 영어 한 줄 → 핵심 표현 → 안내      25~35초
결과: folder/stem.mp4, folder/stem_cover.jpg
"""
import asyncio
import json
import shutil
import subprocess
import tempfile
from datetime import date
from pathlib import Path

from config import BRAND, TTS_VOICE
from design import ACCENT, CJK, FIT_JS, LANG_CODE, bg_photo, e, font_css, shoot, split_title, uri

ROOT = Path(__file__).parent
W, H, FPS = 1080, 1920, 30
TOP, MED = 420, 1080          # 위 띠 높이, 가운데 화면 높이
KO_VOICE = "ko-KR-SunHiNeural"


def step(sub="", speak=None, voice=KO_VOICE, base=1.8, chips=None, card=None) -> dict:
    return dict(sub=sub, speak=speak, voice=voice, base=base, chips=chips or [], card=card)


def lang_steps(c: dict) -> list[dict]:
    L, v = LANG_CODE[c["language"]], TTS_VOICE[c["language"]]
    rep = "。" if L in ("ja", "zh-CN") else ". "
    wrong = dict(kind="wrong", text=c["textbook"], lang=L, label="교과서식") if c.get("textbook") else None
    right = dict(kind="right", text=c["expression"], lang=L, label="원어민", pron=c.get("pron_ko") or c.get("reading", ""))
    ex = dict(kind="ex", text=c["example"], lang=L, label="예문", pron=c["example_ko"])
    s, chips = [step(c["situation"], c["situation"], base=2.0)], []
    if wrong:
        chips = [wrong]
        s.append(step("이렇게 말하면 어색해요", c["textbook"], v, 2.0, chips))
    chips = chips + [right]
    s.append(step(c["meaning"], c["expression"] + rep + c["expression"], v, 3.0, chips))
    chips = chips + [ex]
    s.append(step(c["example_ko"], c["example"], v, 3.0, chips))
    s.append(step("📌 저장해 두고 오늘 한 번 써먹기", "저장해 두고 오늘 한 번 써먹어 보세요", base=2.2, chips=chips))
    return s


def news_steps(c: dict) -> list[dict]:
    card = dict(tag="오늘의 뉴스", text=c["headline"], src=c["source_name"])
    s = [step(c["headline"], c["headline"], base=2.2, card=card)]
    s += [step(b, b, base=2.4, card=card) for b in c["beats"][:3]]
    s.append(step(c["takeaway"], c["takeaway"], base=2.2, card=card))
    en = e(c["en_sentence"])
    if c.get("key_expression") and c["key_expression"] in c["en_sentence"]:
        en = en.replace(e(c["key_expression"]), f"<mark>{e(c['key_expression'])}</mark>", 1)
    en_card = dict(tag="영어 기사에선 이렇게", html=en, ko=c["en_sentence_ko"])
    s.append(step(c["en_sentence_ko"], c["en_sentence"], TTS_VOICE["뉴스"], 3.2, card=en_card))
    s.append(step(f"{c['key_expression']} = {c['key_meaning']}", c["key_expression"], TTS_VOICE["뉴스"], 2.4, card=en_card))
    s.append(step("📌 매일 아침 뉴스 한 입 + 영어 한 줄", "매일 아침 뉴스 한 입, 프로필 링크에서 받아보세요", base=2.2, card=en_card))
    return s


def _chip(ch: dict) -> str:
    pron = f'<i>{e(ch["pron"])}</i>' if ch.get("pron") else ""
    return (f'<div class="chip {ch["kind"]}"><small>{e(ch["label"])}</small>'
            f'<b lang="{ch["lang"]}">{e(ch["text"])}</b>{pron}</div>')


def _card(cd: dict) -> str:
    if cd.get("html"):
        return (f'<div class="card"><small>{e(cd["tag"])}</small><b class="en" lang="en">{cd["html"]}</b>'
                f'<span>{e(cd["ko"])}</span></div>')
    return (f'<div class="card"><small>{e(cd["tag"])}</small><b>{e(cd["text"])}</b>'
            f'<span>출처 · {e(cd["src"])}</span></div>')


def _frame(c: dict, st: dict, photo: bool) -> str:
    """한 단계의 화면. photo=False면 가운데를 투명하게 남겨 영상 위에 얹는다."""
    band = ACCENT[c["language"]][0]
    t1, t2 = split_title(c.get("cover_text") or c["hook"])
    mid = f'background:url({uri(bg_photo(c))}) center/cover' if photo else "background:transparent"
    chips = "".join(_chip(ch) for ch in st["chips"])
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><style>
{font_css()}
*{{box-sizing:border-box;margin:0;padding:0}}
html,body{{width:{W}px;height:{H}px;overflow:hidden;background:transparent;font-family:'PD',{CJK};word-break:keep-all;color:#fff}}
.top{{position:absolute;left:0;top:0;width:{W}px;height:{TOP}px;background:#000;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;padding:0 50px 46px;text-align:center}}
.top h1{{font-family:'GM';font-weight:800;font-size:76px;line-height:1.25;letter-spacing:-1.5px}}
.top h1 span{{color:#ffd400}}
.mid{{position:absolute;left:0;top:{TOP}px;width:{W}px;height:{MED}px;{mid}}}
.bot{{position:absolute;left:0;top:{TOP + MED}px;width:{W}px;bottom:0;background:#000;text-align:center;padding-top:70px}}
.bot p{{font-size:30px;font-weight:600;color:#8c8c8c}}
.chips{{position:absolute;left:56px;right:56px;top:{TOP + 60}px;display:flex;flex-direction:column;align-items:flex-start;gap:22px}}
.chip{{background:rgba(20,20,20,.78);border-radius:14px;padding:18px 28px 20px;max-width:968px}}
.chip small{{display:block;font-size:26px;font-weight:700;color:#bdbdbd;margin-bottom:6px}}
.chip b{{display:block;font-size:56px;font-weight:800;line-height:1.3}}
.chip b:lang(ja),.chip b:lang(zh-CN){{font-family:{CJK};font-weight:900}}
.chip i{{display:block;font-style:normal;font-size:32px;font-weight:600;color:#e6e6e6;margin-top:6px}}
.chip.wrong b{{font-size:44px;color:#ff8a80;text-decoration:line-through;text-decoration-thickness:5px}}
.chip.right{{background:#fff;color:#111}} .chip.right small{{color:#888}} .chip.right i{{color:#555}}
.chip.right b{{display:inline;background:linear-gradient(transparent 55%,{band} 55%);font-size:68px}}
.chip.ex b{{font-size:40px}} .chip.ex i{{font-size:30px}}
.card{{position:absolute;left:70px;right:70px;top:{TOP + 70}px;background:#fff;color:#111;border-radius:22px;padding:34px 40px 36px;box-shadow:0 18px 50px rgba(0,0,0,.35)}}
.card small{{display:block;font-size:28px;font-weight:800;color:#b8902a;margin-bottom:12px}}
.card b{{display:block;font-family:'GM';font-weight:800;font-size:58px;line-height:1.3;letter-spacing:-1px}}
.card b.en{{font-family:'PD';font-size:50px;font-weight:700;letter-spacing:-.5px}}
.card mark{{background:linear-gradient(transparent 55%,#f3dd8a 55%);color:inherit}}
.card span{{display:block;margin-top:16px;font-size:28px;color:#666;line-height:1.45}}
.sub{{position:absolute;left:60px;right:60px;top:{TOP + MED - 250}px;height:220px;display:flex;align-items:flex-end;justify-content:center;text-align:center}}
.sub p{{font-size:50px;font-weight:800;line-height:1.35;paint-order:stroke;-webkit-text-stroke:10px rgba(0,0,0,.85);text-shadow:0 2px 12px rgba(0,0,0,.6)}}
</style></head><body>
<div class="mid"></div>
<div class="top"><h1 data-fit="50">{e(t1)}<br><span>{e(t2)}</span></h1></div>
{f'<div class="chips">{chips}</div>' if chips else ''}
{_card(st['card']) if st.get('card') else ''}
{f'<div class="sub" data-box><p data-fit="34">{e(st["sub"])}</p></div>' if st['sub'] else ''}
<div class="bot"><p>{e(BRAND['name'])} · 매일 아침 실전 외국어</p></div>
{FIT_JS}</body></html>"""


async def _tts_all(jobs: list[tuple[str, str, Path]]):
    import edge_tts
    for text, voice, path in jobs:
        for _ in range(2):
            try:
                await edge_tts.Communicate(text, voice, rate="+15%" if voice == KO_VOICE else "+0%").save(str(path))
                break
            except Exception as ex:  # 음성 서비스가 잠깐 안 되면 한 번 더, 그래도 안 되면 무음
                print(f"TTS 실패({voice}): {ex}")


def _dur(p: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                         capture_output=True, text=True).stdout.strip()
    return float(out or 0)


def render_reel(c: dict, folder: Path, stem: str, d: date) -> Path:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg가 필요해요")
    steps = news_steps(c) if c["language"] == "뉴스" else lang_steps(c)
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        # 1) 단계별 겹침 화면(가운데 투명) + 커버(첫 단계, 사진 포함, 자막 없이)
        shoot([_frame(c, st, False) for st in steps], [tmp / f"o{i:02d}.png" for i in range(len(steps))], W, H, transparent=True)
        shoot([_frame(c, {**steps[0], "sub": ""}, True)], [folder / f"{stem}_cover.jpg"], W, H)
        # 2) 음성
        asyncio.run(_tts_all([(st["speak"], st["voice"], tmp / f"{i:02d}.mp3") for i, st in enumerate(steps) if st["speak"]]))
        # 3) 단계별 조각: 사진을 이어서 천천히 확대 + 겹침 화면 + 음성
        photo, segs, off = bg_photo(c), [], 0
        for i, st in enumerate(steps):
            a = tmp / f"{i:02d}.mp3"
            has_a = a.exists() and a.stat().st_size > 0
            dur = max(st["base"], _dur(a) + 0.35 if has_a else 0)
            n = int(dur * FPS)
            seg = tmp / f"seg{i:02d}.mp4"
            audio_in = ["-i", str(a)] if has_a else ["-f", "lavfi", "-t", f"{dur:.2f}", "-i", "anullsrc=r=44100:cl=stereo"]
            vf = (f"[0:v]scale=1620:1620:force_original_aspect_ratio=increase,crop=1620:1620,"
                  f"zoompan=z='1.0+0.00045*(on+{off})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={W}x{MED}:fps={FPS},"
                  f"pad={W}:{H}:0:{TOP}:black[bg];[bg][1:v]overlay=0:0,format=yuv420p[v]")
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-framerate", str(FPS), "-t", f"{dur:.2f}", "-i", str(photo),
                            "-loop", "1", "-t", f"{dur:.2f}", "-i", str(tmp / f"o{i:02d}.png"), *audio_in,
                            "-filter_complex", vf, "-map", "[v]", "-map", "2:a", "-af", "apad,aresample=44100",
                            "-t", f"{dur:.2f}", "-frames:v", str(n), "-c:v", "libx264", "-preset", "veryfast", "-crf", "24",
                            "-r", str(FPS), "-c:a", "aac", "-b:a", "96k", "-ac", "2", str(seg)], check=True)
            segs.append(seg)
            off += n
        lst = tmp / "list.txt"
        lst.write_text("".join(f"file '{s.as_posix()}'\n" for s in segs), encoding="utf-8")
        out = folder / f"{stem}.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                        "-c", "copy", "-movflags", "+faststart", str(out)], check=True)
    print(f"릴스 렌더: {out.name} ({_dur(out):.1f}초, {out.stat().st_size // 1024}KB)")
    return out


if __name__ == "__main__":  # 예시: python render_reel.py posts/2026-12-09/ja/c1.json
    import sys
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    render_reel(data, ROOT / "sample", "reel", date.today())
