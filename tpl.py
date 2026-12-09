"""우리 양식: 마음에 든 시안의 화면(HTML 설계 + 그림)을 저장해 두고, 다른 언어·분야로 같은 양식의 시안을 만든다.

posts/templates/<id>/template.json  이름·형식·원래 레퍼·샘플 문장
posts/templates/<id>/design.json    화면 설계(HTML)
posts/templates/<id>/art/a1.png     그림 (그대로 다시 씀)
posts/templates/<id>/p1.jpg …       미리보기 (대시보드용, 최대 4장)
posts/templates/index.json          목록
"""
import json
import os
import re
import shutil
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from config import SLOTS

ROOT = Path(__file__).parent
POSTS = ROOT / "posts"
TPL = POSTS / "templates"
KST = timezone(timedelta(hours=9))


def _previews(folder: Path, stem: str) -> list[Path]:
    return (sorted(folder.glob(f"{stem}-*.jpg"), key=lambda p: int(p.stem.rsplit("-", 1)[1]))
            or sorted(folder.glob(f"{stem}.jpg")) or sorted(folder.glob(f"{stem}_cover.jpg")))


def rebuild_index() -> list[dict]:
    items = []
    for f in sorted(TPL.glob("*/template.json")):
        t = json.loads(f.read_text(encoding="utf-8"))
        items.append(t)
    items.sort(key=lambda t: t["created"], reverse=True)
    TPL.mkdir(parents=True, exist_ok=True)
    (TPL / "index.json").write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    return items


def save(day: date, slot: str, stem: str, name: str) -> str:
    folder = POSTS / day.isoformat() / slot
    c = json.loads((folder / f"{stem}.json").read_text(encoding="utf-8"))
    spec = json.loads((folder / f"design_{stem}.json").read_text(encoding="utf-8"))
    base = re.sub(r"[^0-9a-z]+", "-", f"{day:%m%d}-{slot}-{stem}".lower()).strip("-")
    tid, k = base, 2
    while (TPL / tid).exists():
        tid, k = f"{base}-{k}", k + 1
    d = TPL / tid
    (d / "art").mkdir(parents=True)
    for a in spec.get("art", []):
        src = folder / "art" / f"{stem}_{a['id']}.png"
        if src.exists():
            shutil.copy(src, d / "art" / f"{a['id']}.png")
    prev = []
    for i, p in enumerate(_previews(folder, stem)[:4], 1):
        shutil.copy(p, d / f"p{i}.jpg"); prev.append(f"p{i}.jpg")
    (d / "design.json").write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
    t = {"id": tid, "name": (name or c.get("expression") or tid).strip()[:40], "format": c["format"],
         "from": {"date": day.isoformat(), "slot": slot, "stem": stem}, "group": SLOTS[slot].get("label", slot),
         "sample": {"expression": c.get("expression"), "meaning": c.get("meaning")},
         "ref": c.get("ref"), "copied": c.get("ref_copied"), "previews": prev,
         "slides": len(spec.get("slides") or spec.get("scenes") or []),
         "created": datetime.now(KST).strftime("%Y-%m-%d %H:%M"), "used": 0}
    (d / "template.json").write_text(json.dumps(t, ensure_ascii=False, indent=1), encoding="utf-8")
    rebuild_index()
    print(f"우리 양식 저장: {t['name']} ({tid})")
    return tid


def brief() -> dict:
    """대시보드에서 정한 문구·캐릭터 (env TPL_BRIEF, JSON)."""
    try:
        b = json.loads(os.environ.get("TPL_BRIEF") or "{}")
    except ValueError:
        return {}
    return {k: str(v).strip()[:300] for k, v in b.items() if k in ("topic", "text", "tone", "character", "note") and str(v).strip()}


def make(day: date, tid: str, slot: str, history: list[dict]):
    """양식 그대로 + 새 내용으로 시안 한 개."""
    import ref_flow as rf
    from generate import generate_lang, generate_news
    d = TPL / tid
    t = json.loads((d / "template.json").read_text(encoding="utf-8"))
    tspec = json.loads((d / "design.json").read_text(encoding="utf-8"))
    fmt, lang = t["format"], SLOTS[slot]["language"]
    folder = POSTS / day.isoformat() / slot
    folder.mkdir(parents=True, exist_ok=True)
    k = max([int(p.stem[1:]) for p in folder.glob("c*.json")] or [0]) + 1
    stem = f"c{k}"
    recent = [h["expression"] for h in history if h.get("slot") == slot]
    ref = {**(t.get("ref") or {}), "group": rf.SLOT_GROUP[slot], "layout": t.get("copied") or "우리 양식 그대로"}
    b = brief()
    hint = "\n".join(x for x in (
        f"- 주제·표현: {b['topic']}" if b.get("topic") else "",
        f"- 꼭 넣을 문구(그대로 쓰기): {b['text']}" if b.get("text") else "",
        f"- 말투·분위기: {b['tone']}" if b.get("tone") else "",
        f"- 메모: {b['note']}" if b.get("note") else "") if x)
    if slot == "news":
        c = generate_news(day, recent, 1, "reel" if fmt == "reel" else "carousel", opts=[ref], hint=hint)[0]
    else:
        c = generate_lang(day, lang, recent, 1, fmt, opts=[ref], hint=hint)[0]
    if b:
        c["brief"] = b
    c["format"] = fmt
    from tag_pick import apply as tag_apply
    tag_apply(c, rf.SLOT_GROUP[slot])
    content = [{"type": "text", "text": f"[우리 양식 「{t['name']}」 — 예전에 만든 우리 시안 화면]"}]
    content += [rf._img(d / p, 640) for p in t["previews"]]
    content.append({"type": "text", "text": (
        "이 양식을 우리 계정의 고정 양식으로 씁니다. 화면 구성(배경, 글씨 위치·크기·굵기·색, 강조 방식, 요소 배치, 장 수·순서)은 "
        "아래 [양식 HTML]과 똑같이 두고, 글 내용만 새 [시안 내용]으로 바꿔 주세요. 언어가 달라지면 그 언어의 읽기(후리가나·병음)와 한국어 뜻을 같은 자리에 넣으세요. "
        "그림: 양식의 그림 id(a1 등)를 그대로 쓰면 같은 그림이 다시 들어갑니다. 새 내용과 그림이 어색하게 안 맞을 때만 새 id(n1, n2…)로 그림을 추가하세요. "
        "copied에는 '양식에서 그대로 둔 것'을 쓰세요.\n\n"
        + (f"[캐릭터 요청 — 꼭 반영] {b['character']}\n캐릭터 모습이 달라지므로 캐릭터가 나오는 그림은 양식 그림 id를 쓰지 말고 새 id(n1, n2…)로 새로 그리세요. "
           "새 그림 prompt에 이 요청을 구체적으로 적으세요(거북이·토끼 기본 생김새는 유지하고 옷·표정·포즈·소품·장면만 바꾸기).\n\n" if b.get("character") else "")
        + f"{rf.RULES}\n\n[양식 HTML]\n{json.dumps(tspec, ensure_ascii=False)}\n\n[시안 내용]\n{rf._content_text(c)}")})
    spec = rf._ask(content, rf.REEL_SCHEMA if fmt == "reel" else rf.FEED_SCHEMA, effort="medium")
    (folder / "art").mkdir(exist_ok=True)
    for a in spec.get("art", []):
        src = d / "art" / f"{a['id']}.png"
        if src.exists():
            shutil.copy(src, folder / "art" / f"{stem}_{a['id']}.png")
    missing = [a for a in spec.get("art", []) if a["id"] not in rf.art_files(folder, stem, spec)]
    c["ref"] = t.get("ref")
    c["ref_pick"] = None
    c["template"] = {"id": tid, "name": t["name"]}
    c["ref_copied"] = spec["copied"]
    c["art_status"] = "그림 대기" if missing else "완료"
    (folder / f"design_{stem}.json").write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
    (folder / f"{stem}.json").write_text(json.dumps(c, ensure_ascii=False, indent=2), encoding="utf-8")
    rf._render(spec, folder, stem, fmt, lang)
    for p in folder.glob(f"_{stem}_snap*.jpg"):
        p.unlink()
    for a in missing:
        print(f"  ART {slot}/{stem}_{a['id']} [{a['aspect']}{', 투명' if a['transparent'] else ''}] {a['prompt']}")
    t["used"] = t.get("used", 0) + 1
    (d / "template.json").write_text(json.dumps(t, ensure_ascii=False, indent=1), encoding="utf-8")
    rebuild_index()
    print(f"양식 「{t['name']}」 → {slot}/{stem}: {c.get('expression')}")


def rename(tid: str, name: str):
    f = TPL / tid / "template.json"
    t = json.loads(f.read_text(encoding="utf-8"))
    t["name"] = name.strip()[:40] or t["name"]
    f.write_text(json.dumps(t, ensure_ascii=False, indent=1), encoding="utf-8")
    rebuild_index()
    print(f"양식 이름: {t['name']} ({tid})")


def remove(tid: str):
    shutil.rmtree(TPL / tid, ignore_errors=True)
    rebuild_index()
    print(f"양식 지움: {tid}")
