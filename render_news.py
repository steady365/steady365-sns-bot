"""'오늘의 뉴스' 캐러셀(1080x1350) — 국내에서 잘된 뉴스·지식 캐러셀 구조 그대로.

1장 표지: 위 사진 + 아래 노란 블록에 제목 2줄, 브랜드는 작게              (longblack.co 표지)
2~3장: 밝은 배경, 왼쪽 정렬 짧은 문단, 첫 문장 굵게, 금색 점·인용 강조      (longblack.co 본문 장)
4장: 영어로 한 줄 — 핵심 표현 형광펜 + 해석 + 표현 박스 + 댓글 유도          (theskimm 정리 장 + longblack 마지막 장)
"""
import re
from datetime import date
from pathlib import Path

from config import BRAND
from design import ACCENT, CJK, FIT_JS, bg_photo, e, font_css, shoot, split_title, uri

W, H = 1080, 1350
GOLD = ACCENT["뉴스"][1]


def _sentences(t: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?요다])\s+", t or "") if s.strip()]


def _doc(body: str) -> str:
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><style>
{font_css()}
*{{box-sizing:border-box;margin:0;padding:0}}
html,body{{width:{W}px;height:{H}px;overflow:hidden;background:#fafaf8;color:#1b1b1b;font-family:'PD',{CJK};word-break:keep-all}}
.ph{{position:absolute;left:0;top:0;width:{W}px;height:800px;background-size:cover;background-position:center}}
.blk{{position:absolute;left:0;right:0;top:800px;bottom:0;background:#e8cd62;padding:70px 80px 0;text-align:center}}
.blk .tag{{font-size:30px;font-weight:800;color:#6b5a17;letter-spacing:1px}}
.blk h1{{margin-top:22px;font-family:'GM';font-weight:800;font-size:66px;line-height:1.3;letter-spacing:-1.5px}}
.blk .src{{position:absolute;left:0;right:0;bottom:46px;font-size:26px;color:#6b5a17;font-weight:600}}
.wm{{position:absolute;left:0;right:0;bottom:60px;text-align:center;font-family:'GM';font-weight:500;font-size:34px;color:#cfcac0;letter-spacing:.5px}}
.txt{{position:absolute;left:96px;right:96px;top:120px;bottom:170px}}
.dot{{width:18px;height:18px;border-radius:50%;background:{GOLD};margin-bottom:44px}}
.lb{{font-size:30px;font-weight:800;color:{GOLD};margin-bottom:30px}}
.txt p{{font-size:46px;font-weight:500;line-height:1.72;margin-bottom:34px;letter-spacing:-.3px}}
.txt p.b{{font-weight:800}}
.q{{margin-top:20px;padding-left:34px;border-left:5px solid {GOLD};font-size:42px;font-weight:800;line-height:1.6;color:{GOLD}}}
.en{{font-size:56px;font-weight:700;line-height:1.45;letter-spacing:-.5px;font-family:'PD',Georgia,serif}}
.en mark{{background:linear-gradient(transparent 55%,#f3dd8a 55%);color:inherit;padding:0 4px}}
.ko{{margin-top:30px;font-size:36px;line-height:1.6;color:#6b6760}}
.key{{margin-top:56px;padding:34px 40px;border-radius:20px;background:#f1ecdf}}
.key b{{display:block;font-size:46px;color:#1b1b1b}} .key span{{display:block;margin-top:12px;font-size:32px;color:#5e5a52;line-height:1.5}}
.cta{{margin-top:48px;font-size:34px;font-weight:700;line-height:1.6;text-align:center;color:#3c3a35}}
.cta em{{font-style:normal;color:{GOLD}}}
</style></head><body>{body}{FIT_JS}</body></html>"""


def slides(c: dict, d: date) -> list[str]:
    t1, t2 = split_title(c["headline"])
    wm = f'<div class="wm">{e(BRAND["name"])} News</div>'
    what, why = _sentences(c["what"]), _sentences(c["why"])
    para = lambda ss: "".join(f'<p class="{"b" if i == 0 else ""}">{e(s)}</p>' for i, s in enumerate(ss))
    en = e(c["en_sentence"])
    if c.get("key_expression") and c["key_expression"] in c["en_sentence"]:
        en = en.replace(e(c["key_expression"]), f"<mark>{e(c['key_expression'])}</mark>", 1)
    return [
        f'<div class="ph" style="background-image:url({uri(bg_photo(c))})"></div>'
        f'<div class="blk"><div class="tag">{d.month}.{d.day} 오늘의 뉴스 한 입</div>'
        f'<h1 data-fit="44">{e(t1)}<br>{e(t2)}</h1><div class="src">출처 · {e(c["source_name"])}</div></div>',
        f'<div class="txt" data-box><div class="dot"></div><div class="lb">무슨 일이야?</div>{para(what)}</div>{wm}',
        f'<div class="txt" data-box><div class="dot"></div><div class="lb">왜 중요해?</div>{para(why)}'
        f'<div class="q">{e(c["takeaway"])}</div></div>{wm}',
        f'<div class="txt" data-box><div class="dot"></div><div class="lb">영어 기사에선 이렇게 써요</div>'
        f'<div class="en" lang="en">{en}</div><div class="ko">{e(c["en_sentence_ko"])}</div>'
        f'<div class="key"><b lang="en">{e(c["key_expression"])}</b><span>{e(c["key_meaning"])}</span></div>'
        f'<div class="cta">매일 아침 뉴스 한 입 + 영어 한 줄<br><em>프로필 링크</em>에서 받아보기</div></div>{wm}',
    ]


def render_news(c: dict, folder: Path, stem: str, d: date) -> list[Path]:
    """folder/stem-1.jpg ~ stem-4.jpg 를 만들고 경로 목록을 돌려준다."""
    pages = [_doc(b) for b in slides(c, d)]
    paths = [folder / f"{stem}-{i}.jpg" for i in range(1, len(pages) + 1)]
    shoot(pages, paths, W, H)
    return paths
