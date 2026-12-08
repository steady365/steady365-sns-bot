"""'오늘의 뉴스' 4장 캐러셀(1080x1350)을 그린다: 표지 → 무슨 일이야? → 왜 중요해? → 영어로 한 줄."""
import html
from datetime import date
from pathlib import Path

from config import BRAND

ROOT = Path(__file__).parent
FONTS = ROOT / "assets" / "fonts"
W, H = 1080, 1350
WEEKDAYS = "월화수목금토일"


def e(s: str) -> str:
    return html.escape(s or "").replace("\n", "<br>")


def _page(body: str, dark: bool) -> str:
    f = lambda n: (FONTS / n).resolve().as_uri()
    bg, fg = ("#121212", "#fff") if dark else ("#f6f3ec", "#141414")
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><style>
@font-face{{font-family:'PD';font-weight:500;src:url({f('Pretendard-Medium.woff2')})}}
@font-face{{font-family:'PD';font-weight:600;src:url({f('Pretendard-SemiBold.woff2')})}}
@font-face{{font-family:'PD';font-weight:700;src:url({f('Pretendard-Bold.woff2')})}}
@font-face{{font-family:'PD';font-weight:800;src:url({f('Pretendard-ExtraBold.woff2')})}}
*{{box-sizing:border-box;margin:0;padding:0}}
html,body{{width:{W}px;height:{H}px;overflow:hidden;background:{bg};color:{fg};font-family:'PD',"Noto Sans CJK KR",sans-serif;word-break:keep-all}}
.wrap{{position:absolute;inset:0;padding:96px 92px 0}}
.top{{display:flex;justify-content:space-between;align-items:center;font-size:30px;font-weight:700;opacity:.9}}
.tag{{display:inline-block;background:#fde400;color:#121212;padding:10px 20px;border-radius:999px;font-size:30px;font-weight:800}}
.foot{{position:absolute;left:92px;right:92px;bottom:76px;display:flex;justify-content:space-between;font-size:28px;font-weight:600;opacity:.6}}
h1{{font-size:96px;font-weight:800;line-height:1.18;letter-spacing:-2px;margin-top:300px}}
.sub{{font-size:42px;font-weight:600;line-height:1.45;margin-top:44px;opacity:.85}}
.src{{font-size:28px;margin-top:56px;opacity:.6}}
.label{{margin-top:120px;font-size:40px;font-weight:800}}
.label span{{background:linear-gradient(transparent 55%,#fde400 55%);padding:0 6px}}
.txt{{margin-top:56px;font-size:50px;font-weight:600;line-height:1.62;letter-spacing:-.5px}}
.take{{margin-top:64px;padding:40px 44px;border-left:10px solid #fde400;background:rgba(0,0,0,.05);font-size:44px;font-weight:700;line-height:1.5}}
.en{{margin-top:56px;font-size:58px;font-weight:700;line-height:1.38;letter-spacing:-.5px}}
.en mark{{background:#fde400;color:#121212;padding:0 8px}}
.ko{{margin-top:30px;font-size:38px;line-height:1.5;opacity:.75}}
.key{{margin-top:64px;padding:36px 40px;border-radius:28px;background:#121212;color:#fff}}
.key b{{display:block;font-size:52px;color:#fde400}} .key span{{display:block;margin-top:12px;font-size:36px;opacity:.9}}
.cta{{margin-top:56px;font-size:34px;font-weight:700}}
</style></head><body>{body}<script>
document.fonts.ready.then(()=>{{
  // 넘치면 본문 글자를 줄인다
  for(const el of document.querySelectorAll('h1,.txt,.en')){{
    let fs=parseFloat(getComputedStyle(el).fontSize);
    const w=document.querySelector('.wrap');
    const bottom=()=>Math.max(...[...w.children].map(c=>c.getBoundingClientRect().bottom));
    while(bottom()>{H}-170&&fs>30){{fs-=2;el.style.fontSize=fs+'px';}}
  }}
  document.body.dataset.ready='1';
}});
</script></body></html>"""


def slides(c: dict, d: date) -> list[tuple[str, bool]]:
    date_label = f"{d.month}.{d.day} {WEEKDAYS[d.weekday()]}"
    top = lambda: f'<div class="top"><span class="tag">오늘의 뉴스 한 입</span><span>{date_label}</span></div>'
    foot = lambda i: f'<div class="foot"><span>{e(BRAND["name"])} · 카톡으로 받는 오늘의 외국어</span><span>{i}/4</span></div>'
    en = e(c["en_sentence"])
    if c.get("key_expression") and c["key_expression"] in c["en_sentence"]:
        en = en.replace(e(c["key_expression"]), f"<mark>{e(c['key_expression'])}</mark>", 1)
    return [
        (f'<div class="wrap">{top()}<h1>{e(c["headline"])}</h1><div class="sub">{e(c["subhead"])}</div>'
         f'<div class="src">출처 · {e(c["source_name"])}</div></div>{foot(1)}', True),
        (f'<div class="wrap">{top()}<div class="label"><span>01 무슨 일이야?</span></div>'
         f'<div class="txt">{e(c["what"])}</div></div>{foot(2)}', False),
        (f'<div class="wrap">{top()}<div class="label"><span>02 왜 중요해?</span></div>'
         f'<div class="txt">{e(c["why"])}</div><div class="take">{e(c["takeaway"])}</div></div>{foot(3)}', False),
        (f'<div class="wrap">{top()}<div class="label"><span>03 영어로 한 줄</span></div>'
         f'<div class="en" lang="en">{en}</div><div class="ko">{e(c["en_sentence_ko"])}</div>'
         f'<div class="key"><b lang="en">{e(c["key_expression"])}</b><span>{e(c["key_meaning"])}</span></div>'
         f'<div class="cta">👉 매일 아침 카톡으로 받아보기 · 프로필 링크</div></div>{foot(4)}', False),
    ]


def render_news(c: dict, folder: Path, stem: str, d: date) -> list[Path]:
    """folder/stem-1.jpg ~ stem-4.jpg 를 만들고 경로 목록을 돌려준다."""
    from playwright.sync_api import sync_playwright

    folder.mkdir(parents=True, exist_ok=True)
    out = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
        for i, (body, dark) in enumerate(slides(c, d), 1):
            tmp = folder / f"_{stem}-{i}.html"
            tmp.write_text(_page(body, dark), encoding="utf-8")
            page.goto(tmp.resolve().as_uri())
            page.wait_for_function("document.body.dataset.ready==='1'")
            page.wait_for_timeout(200)
            path = folder / f"{stem}-{i}.jpg"
            page.screenshot(path=str(path), type="jpeg", quality=92)
            tmp.unlink()
            out.append(path)
        browser.close()
    return out
