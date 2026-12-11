"""대시보드에서 '진행'을 누른 기획안을 힉스필드로 그리기 — 이 컴퓨터의 Claude 예약 작업이 10분마다 씀.

  python make_art.py todo                         # 그릴 일 목록 (JSON): 진행 승인됐고 아직 안 그린 것
  python make_art.py save FILE IDX NO URL         # 그린 그림 내려받아 posts/trends/art/ 에 저장
  python make_art.py done FILE IDX CREDITS        # 다 그림 → 기획안에 '완성' 표시, 대기열에서 끝냄
  python make_art.py hold FILE IDX "이유"          # 못 그림 (견적 초과 등) → 대시보드에 이유 표시
  python make_art.py bal CREDITS                  # 남은 크레딧 기록 (대시보드 견적 화면에 표시)

인스타 시안 (요청서 c["hf_guide"] → 그림 대기열 c["draw"], draw.py):
  python make_art.py igtodo                       # 그릴 시안 목록 (JSON): draw.status == 대기
  python make_art.py igsave FILE NO URL           # 그린 장 저장 (FILE = posts/날짜/슬롯/cN.json)
  python make_art.py igdone FILE CREDITS          # 다 그림
  python make_art.py ighold FILE "이유"            # 못 그림

그림은 힉스필드 플러그인(채팅 연결, 요금제 크레딧)으로만 그림. SNS에 게시하지 않음.
"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).parent
OUT = ROOT / "posts" / "trends"
ART = OUT / "art"
Q = OUT / "make_queue.json"
KST = timezone(timedelta(hours=9))
CHARS = json.loads((ROOT / "assets" / "chars" / "higgsfield_refs.json").read_text(encoding="utf-8"))
REFS = {"거북이": [CHARS["turtle"]], "토끼": [CHARS["bunny"]], "거북이+토끼": [CHARS["bunny"], CHARS["turtle"]], "캐릭터 없음": []}


def _now():
    return datetime.now(KST).strftime("%Y-%m-%d %H:%M")


def _load(name):
    f = OUT / name
    return f, json.loads(f.read_text(encoding="utf-8"))


def _queue():
    return json.loads(Q.read_text(encoding="utf-8")) if Q.exists() else []


def _set_queue(name, idx, **kw):
    ql = _queue()
    for x in ql:
        if x["file"] == name and x["idx"] == idx:
            x.update(kw)
    Q.write_text(json.dumps(ql, ensure_ascii=False, indent=1), encoding="utf-8")


def _tp(p):
    p = p.rstrip()
    return p + (" The turtle wears NO headband." if "turtle" in p.lower() and "NO headband" not in p else "")


def _jpg(url, dest: Path) -> int:
    """힉스필드 결과를 내려받아 JPG(긴 변 1600px)로 저장 — 저장소가 너무 커지지 않게."""
    import io
    import requests
    from PIL import Image
    r = requests.get(url, timeout=180)
    r.raise_for_status()
    im = Image.open(io.BytesIO(r.content)).convert("RGB")
    im.thumbnail((1600, 1600))
    dest.parent.mkdir(parents=True, exist_ok=True)
    im.save(dest, "JPEG", quality=90, optimize=True)
    return dest.stat().st_size


def todo():
    jobs = []
    for x in _queue():
        if not x.get("approved") or x.get("done") or x.get("held"):
            continue
        _, d = _load(x["file"])
        pl = d["our_drafts"][x["idx"]]
        refs = REFS.get(pl.get("cast"), [CHARS["bunny"], CHARS["turtle"]])
        drawn = {i["no"]: i.get("prompt") for i in pl.get("images", [])}
        scenes = [{"no": s["no"], "prompt": _tp(s["prompt"]),
                   "aspect_ratio": "9:16" if pl.get("kind") == "릴스" else "4:5",
                   "medias": [{"value": r, "role": "image_references"} for r in refs]}
                  for s in pl.get("scenes", []) if (s.get("prompt") or "").strip() and not s["prompt"].strip().upper().startswith("N/A")
                  and drawn.get(s["no"]) != _tp(s["prompt"])]  # 같은 지시문으로 이미 그린 장은 다시 안 그림
        jobs.append({"file": x["file"], "idx": x["idx"], "title": pl["title"], "approved_credits": x.get("credits") or (pl.get("cost") or {}).get("credits"),
                     "video_clips": (pl.get("cost") or {}).get("video_clips", 0), "scenes": scenes})
    print(json.dumps(jobs, ensure_ascii=False, indent=1))


def save(name, idx, no, url):
    p = ART / f"{Path(name).stem}_{idx}_{no}.jpg"
    size = _jpg(url, p)
    f, d = _load(name)
    pl = d["our_drafts"][idx]
    sc = next((s for s in pl.get("scenes", []) if s["no"] == no), {})
    imgs = [i for i in pl.get("images", []) if i["no"] != no] + [{"no": no, "path": f"posts/trends/art/{p.name}", "prompt": _tp(sc.get("prompt", ""))}]
    pl["images"] = sorted(imgs, key=lambda i: i["no"])
    pl["status"] = "그리는 중"
    _set_queue(name, idx, drawing=True)
    f.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"저장: {p.name} ({size // 1024}KB)")


def done(name, idx, credits):
    f, d = _load(name)
    pl = d["our_drafts"][idx]
    pl["status"], pl["made_at"], pl["spent"] = "완성", _now(), float(credits)
    if (pl.get("cost") or {}).get("video_clips"):
        pl["made_note"] = "그림만 완성 (영상 클립은 비용이 커서 Claude에게 따로 요청)"
    f.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    _set_queue(name, idx, done=True, done_at=_now(), spent=float(credits))
    print(f"완성: {pl['title']} · {credits}크레딧")


def hold(name, idx, why):
    f, d = _load(name)
    pl = d["our_drafts"][idx]
    pl["status"], pl["hold"] = "멈춤", why
    f.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    _set_queue(name, idx, held=True, hold=why)
    print(f"멈춤: {pl['title']} — {why}")


def bal(credits):
    (OUT / "hf_balance.json").write_text(json.dumps({"credits": float(credits), "at": _now()}, ensure_ascii=False), encoding="utf-8")
    print(f"남은 크레딧 {credits}")


# ───── 인스타 시안 ─────
def _ig(path):
    f = ROOT / path
    return f, json.loads(f.read_text(encoding="utf-8"))


def igtodo():
    """대기 중인 인스타 그림 (글자 없는 장면 그림). transparent=true면 그린 뒤 remove_background로 배경을 빼고 저장."""
    import draw
    jobs = []
    for f in sorted((ROOT / "posts").glob("20*/*/c*.json")):
        c = json.loads(f.read_text(encoding="utf-8"))
        dr = c.get("draw") or {}
        if dr.get("status") != "대기" or not dr.get("slides"):
            continue
        res = f.parent / "result.json"  # 이미 게시된 날·언어는 그리지 않음 (크레딧 낭비 방지)
        if res.exists() and json.loads(res.read_text(encoding="utf-8")).get("chosen"):
            continue
        arts = {a["id"]: a for a in (c.get("hf_guide") or {}).get("art", [])}
        jobs.append({"file": f.relative_to(ROOT).as_posix(), "title": c.get("expression"), "approved_credits": dr.get("est", 0),
                     "art": [{"id": i, "prompt": draw.full_prompt(arts[i]), "aspect_ratio": arts[i].get("aspect_ratio", "4:5"),
                              "transparent": arts[i].get("transparent", False),
                              "medias": [{"value": r, "role": "image_references"} for r in REFS.get(arts[i].get("cast"), [])]}
                             for i in dr["slides"] if i in arts]})
    print(json.dumps(jobs, ensure_ascii=False, indent=1))


def igsave(path, aid, url):
    """그린 그림을 시안 그림 자리(art/cN_id.png)에 저장 — 글자는 finish가 HTML로 얹음."""
    import draw
    from PIL import Image
    import io
    import requests
    f, c = _ig(path)
    p = f.parent / "art" / f"{f.stem}_{aid}.png"
    p.parent.mkdir(parents=True, exist_ok=True)
    im = Image.open(io.BytesIO(requests.get(url, timeout=120).content))
    im.thumbnail((1600, 1600))
    im.save(p, optimize=True)
    a = next(a for a in c["hf_guide"]["art"] if a["id"] == aid)
    c["hf_images"] = sorted([i for i in c.get("hf_images", []) if i.get("id") != aid] +
                            [{"id": aid, "path": p.relative_to(ROOT).as_posix(), "prompt": draw.full_prompt(a), "at": draw.now()}], key=lambda i: i["id"])
    f.write_text(json.dumps(c, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"저장: {p.name} ({p.stat().st_size // 1024}KB)")


def igdone(path, credits):
    """다 그렸으면 '글자 얹기 대기' → 이어서 gh workflow run finish-drafts.yml -f date=날짜 로 마무리(그림+글자 찍기)."""
    import draw
    f, c = _ig(path)
    left = [i for i in c["draw"].get("slides", []) if i not in {x.get("id") for x in c.get("hf_images", [])}]
    c["draw"].update(status="완료" if not left else "멈춤", done_at=draw.now(), spent=float(credits), slides=left,
                     why="" if not left else f"{', '.join(left)} 그림을 못 그렸어요")
    if not left:
        c["art_status"] = "그림 대기"  # finish가 그림 넣고 글자 얹어 찍음
    draw.say(c, "Claude", f"🎨 힉스필드 그림 완성 ({float(credits):g}크레딧 씀) — 글자 얹어서 시안 화면 마무리 중" + ("" if not left else f" · {', '.join(left)}는 못 그렸어요"))
    f.write_text(json.dumps(c, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"완성: {path} · {credits}크레딧 → 저장(push) 후: gh workflow run finish-drafts.yml -f date={f.parent.parent.name}")


def ighold(path, why):
    import draw
    f, c = _ig(path)
    c["draw"].update(status="멈춤", why=why)
    draw.say(c, "Claude", f"그림을 멈췄어요: {why}")
    f.write_text(json.dumps(c, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"멈춤: {path} — {why}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "todo":
        todo()
    elif a[0] == "save":
        save(a[1], int(a[2]), int(a[3]), a[4])
    elif a[0] == "done":
        done(a[1], int(a[2]), a[3])
    elif a[0] == "bal":
        bal(a[1])
    elif a[0] == "hold":
        hold(a[1], int(a[2]), a[3])
    elif a[0] == "igtodo":
        igtodo()
    elif a[0] == "igsave":
        igsave(a[1], a[2], a[3])
    elif a[0] == "igdone":
        igdone(a[1], a[2])
    elif a[0] == "ighold":
        ighold(a[1], a[2])
