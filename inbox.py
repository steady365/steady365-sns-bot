"""💬 고칠 점 → 이 컴퓨터의 Claude가 직접 고침 (2026-12-11 담당자: 힉스필드 자동 요청 말고 Claude에게 바로).

대시보드 '고칠 점 보내기' → claude-ask.yml → `python inbox.py add 날짜 슬롯 cN "요청"` (채팅에 담당자 말 + 대기 표시만)
이 컴퓨터의 Claude(예약 작업 steady365-make-art, 평일 9~19시 10분마다 / 채팅에서 "고칠 점 확인해줘"):
  python inbox.py todo                 대기 중인 요청과 시안 내용(장마다 글자·그림 id·그림 지시문) 보기
  python inbox.py show FILE            한 시안의 design 파일 경로·장 HTML 전체
  (Claude가 design_cN.json의 해당 장 HTML·art 지시문만 직접 고침 → 바뀐 그림만 힉스필드로 그려 make_art.py igsave)
  python inbox.py render FILE          미리보기(카드 이미지) 다시 찍기
  python inbox.py done FILE "답"       채팅에 Claude 답 남기고 요청 완료
  python inbox.py hold FILE "이유"     못 한 이유를 채팅에 남김 (예: 크레딧 5 넘음 → 진행 필요)
"""
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).parent


def _now():
    return datetime.now(timezone(timedelta(hours=9))).strftime("%m-%d %H:%M")


def _load(path):
    f = ROOT / path if not Path(path).is_absolute() else Path(path)
    return f, json.loads(f.read_text(encoding="utf-8"))


def _save(f, c):
    f.write_text(json.dumps(c, ensure_ascii=False, indent=1), encoding="utf-8")


def _say(c, who, text):
    c.setdefault("chat", []).append({"who": who, "text": text, "at": _now()})


def add(d, s, stem, req):
    f, c = _load(f"posts/{d}/{s}/{stem}.json")
    _say(c, "담당자", req)
    c.setdefault("ask", []).append({"req": req, "at": _now(), "status": "대기"})
    _save(f, c)
    print("Claude에게 전달:", f.relative_to(ROOT).as_posix())


def _text(html):
    html = re.sub(r"<(style|script)[^>]*>.*?</(style|script)>", " ", html, flags=re.S | re.I)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def _slides(f, c):
    spec = json.loads((f.parent / f"design_{f.stem}.json").read_text(encoding="utf-8"))
    key = "slides" if spec.get("slides") else "scenes"
    out = []
    for i, p in enumerate(spec.get(key) or [], 1):
        h = p.get("html", "")
        out.append({"장": i, "글자": _text(h)[:400], "그림": sorted(set(re.findall(r"\{\{ART:(\w+)\}\}", h)))})
    arts = [{"id": a["id"], "prompt": a.get("prompt", ""), "aspect": a.get("aspect"), "transparent": a.get("transparent", False),
             "그려 둔 파일": (f.parent / "art" / f"{f.stem}_{a['id']}.png").exists()} for a in spec.get("art", [])]
    return spec, key, out, arts


def todo():
    jobs = []
    for f in sorted((ROOT / "posts").glob("20*/*/c*.json")):
        c = json.loads(f.read_text(encoding="utf-8"))
        asks = [a for a in c.get("ask", []) if a.get("status") == "대기"]
        if not asks:
            continue
        _, key, slides, arts = _slides(f, c)
        jobs.append({"file": f.relative_to(ROOT).as_posix(), "design": f"{f.parent.relative_to(ROOT).as_posix()}/design_{f.stem}.json",
                     "title": c.get("expression"), "요청": [a["req"] for a in asks], "장": slides, "그림": arts,
                     "cast_refs": {"turtle": "18954ae7-df19-491c-af98-f037cdc2a3b8", "bunny": "931deec3-ca49-404a-b9c9-ba76218c5100"}})
    print(json.dumps(jobs, ensure_ascii=False, indent=1))


def show(path):
    f, c = _load(path)
    spec, key, _, _ = _slides(f, c)
    print(f"design 파일: {f.parent.relative_to(ROOT).as_posix()}/design_{f.stem}.json  (장 목록 키: {key})")
    for i, p in enumerate(spec[key], 1):
        print(f"\n===== {i}장 =====\n{p.get('html', '')}")


def render(path):
    import ref_flow
    from config import SLOTS
    f, c = _load(path)
    spec = json.loads((f.parent / f"design_{f.stem}.json").read_text(encoding="utf-8"))
    imgs = ref_flow._render(spec, f.parent, f.stem, c.get("format", "carousel"), SLOTS[f.parent.name]["language"])
    print("찍음:", [p.name for p in imgs])


def done(path, text):
    f, c = _load(path)
    for a in c.get("ask", []):
        if a.get("status") == "대기":
            a["status"] = "완료"
    _say(c, "Claude", text)
    dr = c.get("draw") or {}
    if dr.get("status") == "대기" and not dr.get("slides"):
        dr["status"] = "완료"
    if c.get("art_status") in ("그림 대기", "그리는 중") and not (dr.get("status") == "대기"):
        c["art_status"] = "완료"
    _save(f, c)


def hold(path, text):
    f, c = _load(path)
    for a in c.get("ask", []):
        if a.get("status") == "대기":
            a["status"] = "확인 필요"
    _say(c, "Claude", text)
    _save(f, c)


if __name__ == "__main__":
    a = sys.argv[1:]
    {"add": lambda: add(a[1], a[2], a[3], a[4]), "todo": todo, "show": lambda: show(a[1]), "render": lambda: render(a[1]),
     "done": lambda: done(a[1], a[2]), "hold": lambda: hold(a[1], a[2])}[a[0]]()
