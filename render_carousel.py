"""언어 캐러셀 6장(1080x1350): 표지 → 문장 4장(한 장에 하나) → 한눈에 정리 + 안내.

분석 근거: '야쿠자에게 잡혔을 때 생존 일본어'(8.5만), '일본에서 환불받는 법'(2.3만)처럼
구체적인 상황 하나에 실전 문장을 모은 캐러셀이 저장·해시태그 노출로 꾸준히 잘 됐다.
"""
from datetime import date
from pathlib import Path

from config import BRAND
from render_news import _page, e, W, H

LANG_ATTR = {"영어": "en", "일본어": "ja", "중국어": "zh-CN"}
EXTRA_CSS = """<style>
.k{font-size:34px;font-weight:700;opacity:.7;margin-top:110px}
.ex{margin-top:28px;font-size:92px;font-weight:800;line-height:1.25;letter-spacing:-1px}
.ex:lang(ja),.ex:lang(zh-CN),.rd{font-family:"Noto Sans CJK JP","Noto Sans CJK SC","Yu Gothic","Microsoft YaHei",sans-serif}
.ex:lang(ja),.ex:lang(zh-CN){font-weight:900;letter-spacing:0}
.rd{margin-top:22px;font-size:40px;opacity:.7}
.pk{margin-top:18px;font-size:40px;font-weight:700;color:#b08900}
.mn{margin-top:60px;font-size:56px;font-weight:800;line-height:1.35}
.mn span{background:linear-gradient(transparent 58%,#fde400 58%)}
.nt{margin-top:40px;font-size:36px;line-height:1.5;opacity:.72}
.sum{margin-top:70px;list-style:none}
.sum li{padding:26px 0;border-bottom:2px solid rgba(0,0,0,.1);font-size:40px;font-weight:700;line-height:1.35}
.sum li small{display:block;font-size:30px;font-weight:600;opacity:.65;margin-top:6px}
</style>"""


def slides(c: dict, d: date) -> list[tuple[str, bool]]:
    L = LANG_ATTR.get(c["language"], "en")
    n = len(c["items"]) + 2
    top = lambda: f'<div class="top"><span class="tag">{e(c["language"])} 저장 필수</span><span>{e(BRAND["name"])}</span></div>'
    foot = lambda i: f'<div class="foot"><span>{e(BRAND["name"])} · 카톡으로 받는 오늘의 외국어</span><span>{i}/{n}</span></div>'
    out = [(f'<div class="wrap">{top()}<h1>{e(c["cover_title"])}</h1><div class="sub">{e(c["cover_sub"])}</div>'
            f'<div class="src">👉 옆으로 넘겨서 {len(c["items"])}문장 챙겨가기</div></div>{foot(1)}', True)]
    for i, it in enumerate(c["items"], 2):
        out.append((f'<div class="wrap">{top()}<div class="k">{i - 1:02d} · {e(it["situation"])}</div>'
                    f'<div class="ex" lang="{L}">{e(it["expression"])}</div>'
                    + (f'<div class="rd" lang="{L}">{e(it["reading"])}</div>' if it.get("reading") else "")
                    + f'<div class="pk">{e(it["pron_ko"])}</div><div class="mn"><span>{e(it["meaning"])}</span></div>'
                    f'<div class="nt">{e(it["note"])}</div></div>{foot(i)}', False))
    items = "".join(f'<li lang="{L}">{e(it["expression"])}<small lang="ko">{e(it["meaning"])}</small></li>' for it in c["items"])
    out.append((f'<div class="wrap">{top()}<div class="label"><span>한눈에 정리</span></div><ul class="sum">{items}</ul>'
                f'<div class="cta">{e(c["closing"])}<br>👉 매일 아침 카톡으로 받아보기 · 프로필 링크</div></div>{foot(n)}', False))
    return out


def render_carousel(c: dict, folder: Path, stem: str, d: date) -> list[Path]:
    from playwright.sync_api import sync_playwright

    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": W, "height": H})
        for i, (body, dark) in enumerate(slides(c, d), 1):
            tmp = folder / f"_{stem}-{i}.html"
            tmp.write_text(_page(body, dark).replace("</head>", EXTRA_CSS + "</head>"), encoding="utf-8")
            page.goto(tmp.resolve().as_uri())
            page.wait_for_function("document.body.dataset.ready==='1'")
            page.wait_for_timeout(150)
            path = folder / f"{stem}-{i}.jpg"
            page.screenshot(path=str(path), type="jpeg", quality=92)
            tmp.unlink()
            paths.append(path)
        b.close()
    return paths
