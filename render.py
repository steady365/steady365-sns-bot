"""단일 이미지 카드(1080x1350) — 잘된 레퍼런스 구조 그대로.

위 절반: 실사 사진 + 왼쪽 아래 굵은 흰 훅 제목 2줄       (iroiro.jlpt·siwonchina 표지)
아래 절반: 종이 질감 + 형광펜 띠 표현 + 회색 발음 + 굵은 해석 + 예문, 오른쪽 아래 캐릭터 (iroiro.jlpt 본문 장)
폰 화면·메신저 같은 가짜 UI 없음. 로고는 왼쪽 위에 작게 한 번.
"""
from datetime import date
from pathlib import Path

from config import BRAND
from design import ACCENT, ASSETS, CJK, FIT_JS, LANG_CODE, PAPER, bg_photo, e, font_css, shoot, split_title, uri

W, H = 1080, 1350
PHOTO_H = 640


def build_html(c: dict, d: date) -> str:
    band, strong, _ = ACCENT[c["language"]]
    L = LANG_CODE.get(c["language"], "en")
    t1, t2 = split_title(c["hook"])
    reading = f'<div class="rd" lang="{L}">{e(c["reading"])}</div>' if c.get("reading") and L != "en" else ""
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><style>
{font_css()}
*{{box-sizing:border-box;margin:0;padding:0}}
html,body{{width:{W}px;height:{H}px;overflow:hidden;font-family:'PD',{CJK};word-break:keep-all;color:#151515;background:#f3f1ec}}
.ph{{position:absolute;left:0;top:0;width:{W}px;height:{PHOTO_H}px;background:url({uri(bg_photo(c))}) center/cover}}
.ph:after{{content:'';position:absolute;inset:0;background:linear-gradient(180deg,rgba(0,0,0,.28) 0%,rgba(0,0,0,0) 28%,rgba(0,0,0,.2) 55%,rgba(0,0,0,.8) 100%)}}
.logo{{position:absolute;z-index:2;top:52px;left:60px;font-family:'GM';font-weight:800;font-size:32px;color:#fff;text-shadow:0 2px 10px rgba(0,0,0,.4)}}
.hk{{position:absolute;z-index:2;left:60px;right:60px;bottom:{H - PHOTO_H + 44}px;color:#fff;max-height:300px}}
.hk h1{{font-family:'GM';font-weight:800;font-size:76px;line-height:1.22;letter-spacing:-1.5px;text-shadow:0 4px 22px rgba(0,0,0,.5)}}
.paper{{position:absolute;left:0;right:0;top:{PHOTO_H}px;bottom:0;background-image:{PAPER};background-size:cover}}
.body{{position:absolute;left:64px;right:64px;top:{PHOTO_H + 54}px;bottom:70px}}
.rd{{font-size:28px;font-weight:600;color:#8d8880;margin-bottom:6px;font-family:{CJK}}}
.fx{{display:inline;font-size:72px;font-weight:800;line-height:1.36;padding:0 12px;margin-left:-12px;
  background:linear-gradient(transparent 12%,{band} 12%,{band} 92%,transparent 92%);-webkit-box-decoration-break:clone;box-decoration-break:clone}}
.fx:lang(ja),.fx:lang(zh-CN){{font-family:{CJK};font-weight:900}}
.pk{{margin-top:14px;font-size:32px;font-weight:600;color:#8d8880}}
.mn{{margin-top:22px;font-size:48px;font-weight:800;line-height:1.3}}
.ex{{margin-top:34px;padding-top:28px;border-top:3px solid rgba(0,0,0,.1);max-width:700px}}
.ex b{{display:block;font-size:34px;font-weight:700;line-height:1.4;color:{strong}}}
.ex b:lang(ja),.ex b:lang(zh-CN){{font-family:{CJK}}}
.ex span{{display:block;margin-top:8px;font-size:30px;font-weight:600;color:#6f6a62}}
.mascot{{position:absolute;right:-10px;bottom:-40px;width:300px}}
.save{{position:absolute;left:64px;bottom:44px;font-size:26px;font-weight:700;color:#9a958c}}
</style></head><body>
<div class="ph"></div><div class="logo">{e(BRAND['name'])}</div>
<div class="hk"><h1 data-fit="52">{e(t1)}<br>{e(t2)}</h1></div>
<div class="paper"></div>
<div class="body" data-box>{reading}
  <div><span class="fx" lang="{L}" data-fit="42">{e(c['expression'])}</span></div>
  <div class="pk">{e(c.get('pron_ko', ''))}</div>
  <div class="mn">“{e(c['meaning'])}”</div>
  <div class="ex"><b lang="{L}">{e(c['example'])}</b><span>{e(c['example_ko'])}</span></div>
</div>
<img class="mascot" src="{uri(ASSETS / 'mascot.png')}">
<div class="save">📌 저장해 두고 오늘 한 번 써먹기</div>
{FIT_JS}</body></html>"""


def render(c: dict, out_path: Path, d: date | None = None) -> Path:
    shoot([build_html(c, d or date.today())], [out_path], W, H)
    return out_path
