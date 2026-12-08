"""세로 릴스(1080x1920) 자동 렌더: 장면별 화면(HTML → PNG) + 음성(원어민·한국어 TTS) → MP4.

장면 순서 (언어):  훅 → 📍상황 → ❌교과서식 → ⭕정답(원어민 발음 2번) → 뜻 → 💬예문 → TIP·안내
장면 순서 (뉴스):  훅 → 헤드라인 → 3단 설명 → 한 줄 인사이트 → 영어로 한 줄(원어민) → 핵심 표현 → 안내
결과: folder/stem.mp4 (영상), folder/stem_cover.jpg (커버·썸네일)
"""
import asyncio
import html
import json
import shutil
import subprocess
import tempfile
from datetime import date
from pathlib import Path

from config import BRAND, THEME_BG, THEME_BG_BY_LANG, TTS_VOICE

ROOT = Path(__file__).parent
ASSETS = ROOT / "assets"
W, H, FPS = 1080, 1920, 30
KO_VOICE = "ko-KR-SunHiNeural"
CJK = '"Noto Sans CJK JP","Noto Sans CJK SC","Yu Gothic","Microsoft YaHei","Malgun Gothic",sans-serif'
LANG_ATTR = {"영어": "en", "일본어": "ja", "중국어": "zh-CN", "뉴스": "en"}


def e(s: str) -> str:
    return html.escape(s or "").replace("\n", "<br>")


def scene(tag="", big="", read="", sub="", lang="ko", speak=None, voice=KO_VOICE, base=2.2, kind="") -> dict:
    return dict(tag=tag, big=big, read=read, sub=sub, lang=lang, speak=speak, voice=voice, base=base, kind=kind)


def lang_scenes(c: dict) -> list[dict]:
    L, v = LANG_ATTR[c["language"]], TTS_VOICE[c["language"]]
    rep = "。" if L in ("ja", "zh-CN") else ". "
    s = [scene(big=c["hook"], speak=c["hook"], base=1.8, kind="hook"),
         scene("📍 상황", c["situation"], speak=c["situation"], base=2.2)]
    if c.get("textbook"):
        s.append(scene("❌ 이렇게 말하면 어색해요", c["textbook"], lang=L, speak=c["textbook"], voice=v, base=2.2, kind="wrong"))
    s += [scene("⭕ 원어민은 이렇게", c["expression"], c.get("reading", ""), c.get("pron_ko", ""), L,
                speak=c["expression"] + rep + c["expression"], voice=v, base=3.0, kind="answer"),
          scene("뜻", c["meaning"], sub=c["expression"], speak=c["meaning"], base=2.0),
          scene("💬 이렇게 써요", c["example"], sub=c["example_ko"], lang=L, speak=c["example"], voice=v, base=3.2),
          scene("TIP", c["tip"], sub=f"저장해 두고 오늘 한 번 써먹기\n매일 카톡으로 받기 · {BRAND['handle']}.co", base=3.0, kind="cta")]
    return s


def news_scenes(c: dict) -> list[dict]:
    en = e(c["en_sentence"])
    if c.get("key_expression") and c["key_expression"] in c["en_sentence"]:
        en = en.replace(e(c["key_expression"]), f"<mark>{e(c['key_expression'])}</mark>", 1)
    s = [scene(big=c["hook"], speak=c["hook"], base=1.8, kind="hook"),
         scene("오늘의 뉴스", c["headline"], sub=f"출처 · {c['source_name']}", speak=c["headline"], base=2.4)]
    s += [scene(f"0{i}", b, speak=b, base=2.6) for i, b in enumerate(c["beats"][:3], 1)]
    s += [scene("그래서?", c["takeaway"], speak=c["takeaway"], base=2.4),
          scene("🇺🇸 영어로 한 줄", en, sub=c["en_sentence_ko"], lang="en", speak=c["en_sentence"], voice=TTS_VOICE["뉴스"], base=3.5, kind="html"),
          scene("핵심 표현", c["key_expression"], sub=c["key_meaning"], lang="en", speak=c["key_expression"], voice=TTS_VOICE["뉴스"], base=2.4, kind="answer"),
          scene("", "매일 아침 카톡으로\n오늘의 뉴스 + 영어 한 줄", sub=f"프로필 링크 · {BRAND['handle']}.co", base=2.6, kind="cta")]
    return s


def _bg(c: dict) -> Path:
    if c["language"] == "뉴스":
        return ASSETS / "bg" / "business-english.jpg"
    slug = THEME_BG_BY_LANG.get((c["language"], c["theme"])) or THEME_BG.get(c["theme"], "daily-english")
    return ASSETS / "bg" / f"{slug}.jpg"


def _page(sc: dict, c: dict, i: int, total: int, cover: bool = False) -> str:
    f = lambda n: (ASSETS / "fonts" / n).resolve().as_uri()
    big = sc["big"] if sc["kind"] == "html" else e(sc["big"])
    label = "오늘의 뉴스" if c["language"] == "뉴스" else f"오늘의 {c['language']} 한 마디"
    bar = "" if cover else f'<div class="bar"><i style="width:{(i + 1) / total * 100:.1f}%"></i></div>'
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><style>
@font-face{{font-family:'GM';font-weight:800;src:url({f('GmarketSansBold.woff')})}}
@font-face{{font-family:'GM';font-weight:500;src:url({f('GmarketSansMedium.woff')})}}
@font-face{{font-family:'PD';font-weight:600;src:url({f('Pretendard-SemiBold.woff2')})}}
@font-face{{font-family:'PD';font-weight:800;src:url({f('Pretendard-ExtraBold.woff2')})}}
*{{box-sizing:border-box;margin:0;padding:0}}
html,body{{width:{W}px;height:{H}px;overflow:hidden;background:#111;color:#fff;font-family:'PD',{CJK},"Noto Color Emoji","Segoe UI Emoji";word-break:keep-all}}
#bg{{position:absolute;inset:-20px;background:url({_bg(c).resolve().as_uri()}) center/cover;filter:blur(14px) brightness(.42) saturate(1.1)}}
.bar{{position:absolute;left:70px;right:70px;top:110px;height:10px;border-radius:9px;background:rgba(255,255,255,.22)}}
.bar i{{display:block;height:100%;border-radius:9px;background:#fde400}}
.brand{{position:absolute;top:160px;left:0;right:0;text-align:center;font-family:'GM';font-weight:800;font-size:44px;letter-spacing:-.5px}}
.brand small{{display:block;margin-top:10px;font-family:'GM';font-weight:500;font-size:34px;opacity:.85}}
.stage{{position:absolute;left:80px;right:80px;top:360px;bottom:430px;display:flex;flex-direction:column;justify-content:center;align-items:center;text-align:center}}
.tag{{display:inline-block;padding:14px 30px;border-radius:999px;background:#fde400;color:#111;font-size:40px;font-weight:800;margin-bottom:46px}}
.big{{font-size:104px;font-weight:800;line-height:1.22;letter-spacing:-1.5px;text-shadow:0 6px 30px rgba(0,0,0,.6)}}
.big:lang(ja),.big:lang(zh-CN){{font-family:{CJK};font-weight:900;letter-spacing:0}}
.big mark{{background:#fde400;color:#111;padding:0 10px;border-radius:8px}}
.k-hook .big{{font-family:'GM';font-size:118px;color:#fde400}}
.k-wrong .big{{color:#ff8a80;text-decoration:line-through;text-decoration-thickness:8px}}
.k-answer .big{{color:#fde400}}
.read{{margin-top:30px;font-size:52px;font-weight:600;opacity:.92;font-family:{CJK}}}
.sub{{margin-top:40px;font-size:50px;font-weight:600;line-height:1.45;opacity:.92}}
.cov .big{{font-family:'GM';font-size:132px;color:#fde400}}
</style></head><body><div id="bg"></div>{bar}
<div class="brand">{e(BRAND['name'])}<small>{e(label)}</small></div>
<div class="stage k-{sc['kind']}{' cov' if cover else ''}">
{f'<div class="tag">{e(sc["tag"])}</div>' if sc['tag'] else ''}
<div class="big" lang="{sc['lang']}">{big}</div>
{f'<div class="read" lang="{sc["lang"]}">{e(sc["read"])}</div>' if sc['read'] else ''}
{f'<div class="sub">{e(sc["sub"])}</div>' if sc['sub'] else ''}
</div><script>
document.fonts.ready.then(()=>{{
  const st=document.querySelector('.stage'), b=document.querySelector('.big');
  let fs=parseFloat(getComputedStyle(b).fontSize);
  while(st.scrollHeight>st.clientHeight+2&&fs>44){{fs-=4;b.style.fontSize=fs+'px';}}
  document.body.dataset.ready='1';
}});
</script></body></html>"""


async def _tts_all(jobs: list[tuple[str, str, Path]]):
    import edge_tts
    for text, voice, path in jobs:
        for _ in range(2):
            try:
                # 한국어 내레이션은 조금 빠르게(릴스 템포), 외국어는 학습용이라 기본 속도
                await edge_tts.Communicate(text, voice, rate="+15%" if voice == KO_VOICE else "+0%").save(str(path))
                break
            except Exception as ex:  # 음성 서비스가 잠깐 안 되면 한 번 더, 그래도 안 되면 무음
                print(f"TTS 실패({voice}): {ex}")


def _dur(p: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                         capture_output=True, text=True).stdout.strip()
    return float(out or 0)


def render_reel(c: dict, folder: Path, stem: str, d: date) -> Path:
    from playwright.sync_api import sync_playwright

    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg가 필요해요")
    scenes = news_scenes(c) if c["language"] == "뉴스" else lang_scenes(c)
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        # 1) 장면 화면 + 커버
        with sync_playwright() as p:
            b = p.chromium.launch()
            page = b.new_page(viewport={"width": W, "height": H})
            shots = [(sc, i, False) for i, sc in enumerate(scenes)]
            shots.append((scene(big=c.get("cover_text") or c["hook"], kind="hook"), 0, True))
            for sc, i, cover in shots:
                h = tmp / "s.html"
                h.write_text(_page(sc, c, i, len(scenes), cover), encoding="utf-8")
                page.goto(h.resolve().as_uri())
                page.wait_for_function("document.body.dataset.ready==='1'")
                page.wait_for_timeout(150)
                if cover:
                    page.screenshot(path=str(folder / f"{stem}_cover.jpg"), type="jpeg", quality=90)
                else:
                    page.screenshot(path=str(tmp / f"{i:02d}.png"))
            b.close()
        # 2) 음성
        asyncio.run(_tts_all([(sc["speak"], sc["voice"], tmp / f"{i:02d}.mp3")
                              for i, sc in enumerate(scenes) if sc["speak"]]))
        # 3) 장면별 영상 조각 → 이어 붙이기
        segs = []
        for i, sc in enumerate(scenes):
            a = tmp / f"{i:02d}.mp3"
            has_a = a.exists() and a.stat().st_size > 0
            dur = max(sc["base"], _dur(a) + 0.45 if has_a else 0)
            seg = tmp / f"seg{i:02d}.mp4"
            audio_in = ["-i", str(a)] if has_a else ["-f", "lavfi", "-t", f"{dur:.2f}", "-i", "anullsrc=r=44100:cl=stereo"]
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-framerate", str(FPS), "-t", f"{dur:.2f}",
                            "-i", str(tmp / f"{i:02d}.png"), *audio_in,
                            "-vf", "fade=t=in:st=0:d=0.18,format=yuv420p", "-af", "apad,aresample=44100",
                            "-t", f"{dur:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage", "-crf", "26",
                            "-r", str(FPS), "-c:a", "aac", "-b:a", "96k", "-ac", "2", str(seg)], check=True)
            segs.append(seg)
        lst = tmp / "list.txt"
        lst.write_text("".join(f"file '{s.as_posix()}'\n" for s in segs), encoding="utf-8")
        out = folder / f"{stem}.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                        "-c", "copy", "-movflags", "+faststart", str(out)], check=True)
    print(f"릴스 렌더: {out.name} ({_dur(out):.1f}초, {out.stat().st_size // 1024}KB)")
    return out


if __name__ == "__main__":  # 예시: python render_reel.py sample.json
    import sys
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    render_reel(data, ROOT / "sample", "reel", date.today())
