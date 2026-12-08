"""언어 캐러셀 6장(1080x1350) — 잘된 레퍼런스 구조 그대로.

1장 표지: 실사 사진 꽉 + 시리즈 꼬리표 + 왼쪽 아래 굵은 흰 제목 2줄       (iroiro.jlpt 8.5만 · siwonchina)
2~5장: 종이 질감 + 형광펜 띠 외국어 문장 + 회색 발음 + 굵은 한국어 해석 + 같은 캐릭터  (iroiro.jlpt '야쿠자/환불' 시리즈)
6장 정리: 연한 색 배경 + 흰 카드 4칸(문장·발음·뜻) + 저장 유도                  (siwonchina '마라탕' 정리 장)
"""
from datetime import date
from pathlib import Path

from config import BRAND
from design import ACCENT, ASSETS, CJK, FIT_JS, LANG_CODE, PAPER, bg_photo, e, font_css, shoot, split_title, uri

W, H = 1080, 1350


def _doc(body: str, c: dict) -> str:
    band, strong, pale = ACCENT[c["language"]]
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><style>
{font_css()}
*{{box-sizing:border-box;margin:0;padding:0}}
html,body{{width:{W}px;height:{H}px;overflow:hidden;font-family:'PD',{CJK};word-break:keep-all;color:#151515}}
.fx:lang(ja),.fx:lang(zh-CN){{font-family:{CJK};font-weight:900}}
/* 표지 */
.cover{{position:absolute;inset:0;background:url({uri(bg_photo(c))}) center/cover}}
.cover:after{{content:'';position:absolute;inset:0;background:linear-gradient(180deg,rgba(0,0,0,.25) 0%,rgba(0,0,0,0) 30%,rgba(0,0,0,.15) 55%,rgba(0,0,0,.82) 100%)}}
.logo{{position:absolute;z-index:2;top:58px;left:64px;font-family:'GM';font-weight:800;font-size:34px;color:#fff;letter-spacing:-.5px;text-shadow:0 2px 10px rgba(0,0,0,.4)}}
.ct{{position:absolute;z-index:2;left:64px;right:64px;bottom:96px;color:#fff}}
.chip{{display:inline-block;background:{strong};color:#fff;font-size:30px;font-weight:800;padding:10px 20px;border-radius:8px;margin-bottom:28px}}
.ct h1{{font-family:'GM';font-weight:800;font-size:92px;line-height:1.2;letter-spacing:-2px;text-shadow:0 4px 24px rgba(0,0,0,.45)}}
.ct p{{margin-top:26px;font-size:38px;font-weight:600;opacity:.92}}
/* 본문 장 */
.paper{{position:absolute;inset:0;background:#f3f1ec;background-image:{PAPER};background-size:cover;opacity:1}}
.pg{{position:absolute;top:56px;right:64px;font-size:28px;font-weight:700;color:#9a958c}}
.sit{{position:absolute;top:56px;left:64px;font-size:32px;font-weight:700;color:#8a857c}}
.top{{position:absolute;top:150px;left:56px;right:56px;height:560px;text-align:center;display:flex;flex-direction:column;align-items:center}}
.rd{{font-size:30px;font-weight:600;color:#8d8880;letter-spacing:.5px;margin-bottom:10px;font-family:{CJK}}}
.fx{{display:inline;font-size:76px;font-weight:800;line-height:1.38;padding:0 14px;background:linear-gradient(transparent 12%,{band} 12%,{band} 92%,transparent 92%);
  -webkit-box-decoration-break:clone;box-decoration-break:clone}}
.pk{{margin-top:22px;font-size:36px;font-weight:600;color:#8d8880}}
.mn{{margin-top:34px;font-size:52px;font-weight:800;line-height:1.35}}
.nt{{margin-top:24px;font-size:32px;font-weight:600;color:#6f6a62;line-height:1.45}}
.mascot{{position:absolute;left:50%;bottom:-70px;width:560px;margin-left:-280px}}
/* 정리 장 */
.sum{{position:absolute;inset:0;background:{pale}}}
.sum h2{{position:absolute;top:96px;left:0;right:0;text-align:center;font-family:'GM';font-weight:800;font-size:58px;color:{strong};letter-spacing:-1px}}
.cards{{position:absolute;top:210px;left:72px;right:72px}}
.card{{background:#fff;border-radius:22px;padding:26px 30px;margin-bottom:22px;text-align:center;box-shadow:0 3px 0 rgba(0,0,0,.04)}}
.card b{{display:block;font-size:46px;font-weight:800;color:{strong};font-family:'PD',{CJK}}}
.card b:lang(ja),.card b:lang(zh-CN){{font-family:{CJK};font-weight:900}}
.card i{{display:block;font-style:normal;font-size:26px;color:#9a958c;margin-top:6px;font-family:{CJK}}}
.card span{{display:block;font-size:32px;font-weight:700;margin-top:8px}}
.save{{position:absolute;left:72px;right:200px;bottom:84px;font-size:32px;font-weight:700;line-height:1.5;color:#3a3732}}
.save small{{display:block;font-size:26px;font-weight:600;color:#8a857c;margin-top:6px}}
.mini{{position:absolute;right:56px;bottom:56px;width:170px}}
</style></head><body>{body}{FIT_JS}</body></html>"""


def slides(c: dict) -> list[str]:
    L = LANG_CODE.get(c["language"], "en")
    items = c["items"]
    n = len(items) + 2
    t1, t2 = split_title(c["cover_title"])
    out = [f'<div class="cover"></div><div class="logo">{e(BRAND["name"])}</div>'
           f'<div class="ct"><span class="chip">{e(c["language"])} 실전 문장 {len(items)}</span>'
           f'<h1 data-fit="64">{e(t1)}<br>{e(t2)}</h1><p>{e(c["cover_sub"])}</p></div>']
    for i, it in enumerate(items, 2):
        out.append(
            f'<div class="paper"></div><div class="sit">{i - 1:02d} · {e(it["situation"])}</div><div class="pg">{i}/{n}</div>'
            f'<div class="top" data-box>'
            + (f'<div class="rd" lang="{L}">{e(it["reading"])}</div>' if it.get("reading") and L != "en" else "")
            + f'<div><span class="fx" lang="{L}" data-fit="44">{e(it["expression"])}</span></div>'
            f'<div class="pk">{e(it.get("pron_ko", ""))}</div>'
            f'<div class="mn">“{e(it["meaning"])}”</div><div class="nt">{e(it.get("note", ""))}</div></div>'
            f'<img class="mascot" src="{uri(ASSETS / "mascot.png")}">')
    cards = "".join(f'<div class="card"><b lang="{L}">{e(it["expression"])}</b>'
                    + (f'<i>{e(it["reading"])}</i>' if it.get("reading") and L != "en" else "")
                    + f'<span>{e(it["meaning"])}</span></div>' for it in items)
    out.append(f'<div class="sum"><h2>{e(c["cover_title"])}</h2><div class="cards">{cards}</div>'
               f'<div class="save">📌 {e(c["closing"])}<small>매일 아침 실전 문장 한 개 · {e(BRAND["name"])} 프로필 링크</small></div>'
               f'<img class="mini" src="{uri(ASSETS / "mascot.png")}"></div>')
    return out


def render_carousel(c: dict, folder: Path, stem: str, d: date) -> list[Path]:
    pages = [_doc(b, c) for b in slides(c)]
    paths = [folder / f"{stem}-{i}.jpg" for i in range(1, len(pages) + 1)]
    shoot(pages, paths, W, H)
    return paths
