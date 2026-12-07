"""오늘의 표현 카드(1080x1350)를 스티디365 광고 소재와 같은 스타일로 그린다.

배경 사진 + 어두운 셰이드 → 카톡 배지 + '스티디365' → '오늘의 ○○ 한 마디' + 큰 흰 제목(표현)
→ 뜻 → 카톡 알림톡 폰 데모(하단 크롭). HTML을 Chromium(Playwright)으로 찍는다.
"""
import html
from datetime import date
from pathlib import Path

from config import BRAND, THEME_BG, THEME_BG_BY_LANG

ROOT = Path(__file__).parent
ASSETS = ROOT / "assets"
W, H = 1080, 1350
WEEKDAYS = "월화수목금토일"

KAKAO_SVG = ('<svg viewBox="0 0 24 24" fill="#fff"><path d="M12 3C6.5 3 2 6.6 2 11c0 2.8 1.8 5.2 4.6 6.6l-1 3.7c-.1.3.3.6'
             '.6.4l4.4-2.9c.5.1.9.1 1.4.1 5.5 0 10-3.6 10-8S17.5 3 12 3z"/></svg>')
CHECK_SVG = ('<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="11" fill="#2fb34a"/><path d="M7 12.5l3.2 3.2L17.5 8.5" '
             'stroke="#fff" stroke-width="2.6" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>')

LANG_CODE = {"영어": "en", "일본어": "ja", "중국어": "zh-CN"}
CJK_FALLBACK = '"Noto Sans CJK JP","Noto Sans CJK SC","Yu Gothic","Microsoft YaHei","Malgun Gothic",sans-serif'


def _u(p: Path) -> str:
    return p.resolve().as_uri()


def e(s: str) -> str:
    return html.escape(s or "").replace("\n", "<br>")


def build_html(c: dict, d: date) -> str:
    lang = c["language"]
    slug = THEME_BG_BY_LANG.get((lang, c["theme"])) or THEME_BG.get(c["theme"], "daily-english")
    bg = ASSETS / "bg" / f"{slug}.jpg"
    fonts = ASSETS / "fonts"
    date_label = f"{d.month}월 {d.day}일 {WEEKDAYS[d.weekday()]}요일"
    channel = f"스티디365_{lang}"
    reading = f'<div class="reading">{e(c["reading"])}</div>' if c.get("reading") else ""
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><style>
@font-face{{font-family:'GM';font-weight:500;src:url({_u(fonts/'GmarketSansMedium.woff')})}}
@font-face{{font-family:'GM';font-weight:800;src:url({_u(fonts/'GmarketSansBold.woff')})}}
@font-face{{font-family:'PD';font-weight:500;src:url({_u(fonts/'Pretendard-Medium.woff2')})}}
@font-face{{font-family:'PD';font-weight:600;src:url({_u(fonts/'Pretendard-SemiBold.woff2')})}}
@font-face{{font-family:'PD';font-weight:700;src:url({_u(fonts/'Pretendard-Bold.woff2')})}}
@font-face{{font-family:'PD';font-weight:800;src:url({_u(fonts/'Pretendard-ExtraBold.woff2')})}}
*{{box-sizing:border-box;margin:0;padding:0}}
html,body{{width:{W}px;height:{H}px;overflow:hidden;background:#111}}
.fl{{font-family:'PD',{CJK_FALLBACK},"Apple Color Emoji","Segoe UI Emoji","Noto Color Emoji"}}
#bg{{position:absolute;inset:0;background:url({_u(bg)}) center/cover;filter:blur(2px) saturate(1.05);transform:scale(1.03)}}
#shade{{position:absolute;inset:0;background:linear-gradient(180deg,rgba(10,10,12,.55) 0%,rgba(10,10,12,.38) 32%,rgba(10,10,12,.45) 60%,rgba(10,10,12,.85) 100%),
  radial-gradient(ellipse at center,rgba(0,0,0,0) 55%,rgba(0,0,0,.45) 100%)}}
#head{{position:absolute;left:0;top:0;width:{W}px;padding-top:64px;text-align:center;color:#fff;font-family:'GM',{CJK_FALLBACK};
  text-shadow:0 3px 6px rgba(0,0,0,.9),0 8px 24px rgba(0,0,0,.85),0 0 60px rgba(0,0,0,.7)}}
.badge{{display:inline-flex;align-items:center;gap:14px;font-size:50px;font-weight:800;letter-spacing:-.5px;line-height:1}}
.badge i{{width:62px;height:62px;border-radius:16px;background:#fde400;display:flex;align-items:center;justify-content:center;box-shadow:0 4px 14px rgba(0,0,0,.35)}}
.badge i svg{{width:40px;height:40px}}
.h1a{{margin-top:30px;font-size:58px;font-weight:500;line-height:1.15;color:rgba(255,255,255,.95)}}
.mark{{margin:10px auto 0;max-width:1010px;font-size:118px;font-weight:800;line-height:1.1;letter-spacing:-2px;word-break:keep-all}}
.mark:lang(ja),.mark:lang(zh-CN){{font-family:{CJK_FALLBACK};font-weight:900;letter-spacing:0}}
.sub{{margin:22px auto 0;max-width:960px;font-size:40px;font-weight:600;line-height:1.35;color:rgba(255,255,255,.97);word-break:keep-all;
  text-shadow:0 2px 5px rgba(0,0,0,.95),0 6px 18px rgba(0,0,0,.85)}}
#phone{{position:absolute;left:50%;width:620px;height:1100px;margin-left:-310px;border-radius:84px;padding:14px;
  background:#0c0c0e;border:4px solid #b9bcc2;box-shadow:0 0 0 2px #55585e,0 30px 80px rgba(0,0,0,.6)}}
.scr{{position:relative;width:100%;height:100%;border-radius:70px;overflow:hidden;background:#adc2d3}}
.notch{{position:absolute;left:50%;top:0;width:220px;height:40px;margin-left:-110px;background:#0c0c0e;border-radius:0 0 26px 26px;z-index:3}}
.top{{height:120px;background:#f1f1f1;display:flex;align-items:flex-end;justify-content:space-between;padding:0 30px 20px;font-size:25px;color:#222;border-bottom:1px solid #ddd}}
.top b{{font-weight:700;display:flex;align-items:center;gap:6px}} .top b svg{{width:26px;height:26px}}
.top .back{{color:#888}} .top .menu{{font-size:30px;color:#555}}
.date{{margin:20px auto 18px;width:max-content;padding:6px 18px;border-radius:20px;background:rgba(255,255,255,.55);font-size:19px;color:#5b6670}}
.row{{display:flex;gap:12px;padding:0 22px}}
.av{{width:58px;height:58px;border-radius:20px;background:#ff5722;flex:none;overflow:hidden;display:flex;align-items:flex-end;justify-content:center}}
.av img{{width:54px;height:54px}}
.who{{font-size:21px;color:#333;margin:2px 0 8px}}
.bub{{width:420px;border-radius:6px 18px 18px 18px;overflow:hidden;background:#fff}}
.bub h4{{background:#fde400;font-size:22px;font-weight:700;padding:14px 18px;color:#1a1a1a}}
.body{{padding:18px 18px 24px;font-size:21px;line-height:1.5;color:#222;word-break:keep-all}}
.body .t{{font-weight:700;margin-bottom:12px}}
.body .x{{display:flex;gap:8px;align-items:flex-start;font-weight:700;font-size:24px;margin-top:6px}}
.body .x svg{{width:24px;height:24px;flex:none;margin-top:4px}}
.body .pron{{color:#c57a2b;margin-top:4px}}
.body .reading{{color:#7a8590;font-size:19px}}
.body .ex{{margin-top:16px;padding-top:14px;border-top:1px dashed #ddd}}
.body .ex b{{display:block;font-size:22px}}
.body .ex span{{color:#6b645c}}
.body .tip{{margin-top:14px;background:#fff4ee;border-radius:10px;padding:10px 12px;font-size:19px;color:#5a4a40}}
.menu-btn{{position:absolute;left:24px;right:24px;bottom:36px;height:58px;border-radius:29px;background:#ff5722;color:#fff;font-size:24px;font-weight:700;
  display:flex;align-items:center;justify-content:center;gap:8px;box-shadow:0 6px 16px rgba(255,87,34,.35)}}
</style></head><body class="fl">
<div id="bg"></div><div id="shade"></div>
<div id="head">
  <div class="badge"><i>{KAKAO_SVG}</i>{e(BRAND['name'])}</div>
  <div class="h1a">카톡으로 받는 오늘의 {e(lang)}</div>
  <div class="mark" lang="{LANG_CODE.get(lang, 'en')}">{e(c['expression'])}</div>
  <div class="sub">{e(c['meaning'])}</div>
</div>
<div id="phone"><div class="scr"><div class="notch"></div>
  <div class="top"><span class="back">‹ 311</span><b>{e(channel)} {CHECK_SVG}</b><span class="menu">☰</span></div>
  <div class="date">{date_label}</div>
  <div class="row"><div class="av"><img src="{_u(ASSETS/'mascot.png')}"></div><div>
    <div class="who">{e(channel)}</div>
    <div class="bub"><h4>알림톡 도착</h4><div class="body">
      <div class="t">💡 오늘의 주제: {e(c['theme'])}</div>
      <div class="x">{CHECK_SVG}<span lang="{LANG_CODE.get(lang, 'en')}">{e(c['expression'])}</span></div>
      {reading}
      <div class="pron">{e(c.get('pron_ko', ''))}</div>
      <div>({e(c['meaning'])})</div>
      <div class="ex">📝 예문<b lang="{LANG_CODE.get(lang, 'en')}">{e(c['example'])}</b><span>{e(c['example_ko'])}</span></div>
      <div class="tip">👉 {e(c['tip'])}</div>
    </div></div>
  </div></div>
  <div class="menu-btn">채널 메뉴 ⌃</div>
</div></div>
<script>
  // 폰트가 다 읽힌 뒤: 제목이 넘치면 줄이고, 폰을 제목 아래에 붙인다
  document.fonts.ready.then(()=>{{
  const m=document.querySelector('.mark');let fs=118;
  while((m.scrollWidth>1010||m.getBoundingClientRect().height>fs*1.1*2+4)&&fs>56){{fs-=4;m.style.fontSize=fs+'px';}}
  const head=document.getElementById('head').getBoundingClientRect();
  const phone=document.getElementById('phone');
  const top=Math.max(560,Math.min(head.bottom+40,760));
  phone.style.top=top+'px'; phone.style.height=({H}-top+40)+'px';
  document.body.dataset.ready='1';
  }});
</script>
</body></html>"""


def render(c: dict, out_path: Path, d: date | None = None) -> Path:
    from playwright.sync_api import sync_playwright

    out_path.parent.mkdir(parents=True, exist_ok=True)
    html_path = out_path.with_suffix(".html")
    html_path.write_text(build_html(c, d or date.today()), encoding="utf-8")
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
        page.goto(html_path.resolve().as_uri())
        page.wait_for_function("document.body.dataset.ready==='1'")
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(300)
        page.screenshot(path=str(out_path), type="jpeg", quality=92)  # 인스타 API는 JPEG만 받음
        browser.close()
    html_path.unlink()
    return out_path
