"""모든 템플릿이 같이 쓰는 디자인 재료 — 잘된 레퍼런스(2026-12 화면 분석)를 그대로 옮긴 것.

docs/design-analysis.md 참고. 요약:
- 표지: 실사 사진을 꽉 채우고, 왼쪽 아래에 굵은 흰 제목 2줄 (iroiro.jlpt·siwonchina·careet 공통)
- 본문 장: 종이 질감 밝은 배경 + 외국어 문장에 형광펜 띠 + 회색 발음 + 굵은 한국어 해석, 아래에 같은 캐릭터 (iroiro.jlpt)
- 정리 장: 연한 색 배경 + 흰 둥근 카드 4칸 (siwonchina)
- 로고는 작게, 한 군데만. 폰 화면·메신저 같은 가짜 UI는 쓰지 않는다.
"""
import html
from pathlib import Path

from config import THEME_BG, THEME_BG_BY_LANG

ROOT = Path(__file__).parent
ASSETS = ROOT / "assets"
FONTS = ASSETS / "fonts"
CJK = '"Noto Sans CJK JP","Noto Sans CJK SC","Yu Gothic","Microsoft YaHei","Malgun Gothic",sans-serif'
LANG_CODE = {"영어": "en", "일본어": "ja", "중국어": "zh-CN", "뉴스": "en"}

# 분야별 포인트 색: (형광펜 띠, 강조 글자, 정리 장 배경)
ACCENT = {
    "영어": ("#ffe14d", "#1f5eff", "#fff6cc"),
    "일본어": ("#f9c6c4", "#d6336c", "#f8eeee"),
    "중국어": ("#ffd0d0", "#e0262f", "#fde8e8"),
    "뉴스": ("#f3dd8a", "#b8902a", "#f7f3ea"),
}


def e(s: str) -> str:
    return html.escape(s or "").replace("\n", "<br>")


def uri(p: Path) -> str:
    return p.resolve().as_uri()


def bg_photo(c: dict) -> Path:
    if c["language"] == "뉴스":
        return ASSETS / "bg" / "business-english.jpg"
    slug = THEME_BG_BY_LANG.get((c["language"], c["theme"])) or THEME_BG.get(c["theme"], "daily-english")
    return ASSETS / "bg" / f"{slug}.jpg"


def split_title(t: str) -> tuple[str, str]:
    """제목을 두 줄로: 줄바꿈이 있으면 그대로, 없으면 가운데 가까운 띄어쓰기/쉼표에서."""
    t = (t or "").strip()
    if "\n" in t:
        a, b = t.split("\n", 1)
        return a.strip(), b.strip()
    cuts = [i for i, ch in enumerate(t) if ch in " ,"]
    if not cuts:
        return t, ""
    i = min(cuts, key=lambda k: abs(k - len(t) / 2))
    return t[:i + (1 if t[i] == "," else 0)].strip(), t[i + 1:].strip()


def font_css() -> str:
    f = lambda n: uri(FONTS / n)
    return f"""@font-face{{font-family:'GM';font-weight:800;src:url({f('GmarketSansBold.woff')})}}
@font-face{{font-family:'GM';font-weight:500;src:url({f('GmarketSansMedium.woff')})}}
@font-face{{font-family:'PD';font-weight:500;src:url({f('Pretendard-Medium.woff2')})}}
@font-face{{font-family:'PD';font-weight:600;src:url({f('Pretendard-SemiBold.woff2')})}}
@font-face{{font-family:'PD';font-weight:700;src:url({f('Pretendard-Bold.woff2')})}}
@font-face{{font-family:'PD';font-weight:800;src:url({f('Pretendard-ExtraBold.woff2')})}}"""


# 구겨진 종이 질감 (iroiro.jlpt 본문 장) — 외부 이미지 없이 SVG 노이즈로
PAPER = ("url(\"data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='1080' height='1350'>"
         "<filter id='n'><feTurbulence type='fractalNoise' baseFrequency='.004 .006' numOctaves='5' seed='7'/>"
         "<feColorMatrix values='0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 -.22 .15'/></filter>"
         "<rect width='1080' height='1350' filter='url(%23n)'/></svg>\")")

FIT_JS = """<script>
document.fonts.ready.then(()=>{
  // data-fit: 정해진 상자(부모)를 넘치면 글자를 줄인다
  for(const el of document.querySelectorAll('[data-fit]')){
    const box=el.closest('[data-box]')||el.parentElement;let fs=parseFloat(getComputedStyle(el).fontSize);
    const min=parseFloat(el.dataset.fit)||28;
    while((box.scrollHeight>box.clientHeight+2||el.scrollWidth>el.clientWidth+2)&&fs>min){fs-=2;el.style.fontSize=fs+'px';}
  }
  document.body.dataset.ready='1';
});
</script>"""


def shoot(pages: list[str], paths: list[Path], w: int, h: int, transparent: bool = False):
    """HTML 여러 장을 Chromium으로 찍는다 (JPEG 또는 투명 PNG)."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": w, "height": h})
        for doc, out in zip(pages, paths):
            out.parent.mkdir(parents=True, exist_ok=True)
            tmp = out.with_name(f"_{out.stem}.html")
            tmp.write_text(doc, encoding="utf-8")
            page.goto(tmp.resolve().as_uri())
            page.wait_for_function("document.body.dataset.ready==='1'")
            page.wait_for_timeout(120)
            if transparent:
                page.screenshot(path=str(out), omit_background=True)
            else:
                page.screenshot(path=str(out), type="jpeg", quality=92)
            tmp.unlink()
        b.close()
