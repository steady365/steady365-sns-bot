"""대시보드에서 '진행'을 누른 기획안을 힉스필드로 그리기 — 이 컴퓨터의 Claude 예약 작업이 10분마다 씀.

  python make_art.py todo                         # 그릴 일 목록 (JSON): 진행 승인됐고 아직 안 그린 것
  python make_art.py save FILE IDX NO URL         # 그린 그림 내려받아 posts/trends/art/ 에 저장
  python make_art.py done FILE IDX CREDITS        # 다 그림 → 기획안에 '완성' 표시, 대기열에서 끝냄
  python make_art.py hold FILE IDX "이유"          # 못 그림 (견적 초과 등) → 대시보드에 이유 표시
  python make_art.py bal CREDITS                  # 남은 크레딧 기록 (대시보드 견적 화면에 표시)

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


def todo():
    jobs = []
    for x in _queue():
        if not x.get("approved") or x.get("done") or x.get("held"):
            continue
        _, d = _load(x["file"])
        pl = d["our_drafts"][x["idx"]]
        refs = REFS.get(pl.get("cast"), [CHARS["bunny"], CHARS["turtle"]])
        scenes = [{"no": s["no"], "prompt": s["prompt"].rstrip() + (" The turtle wears NO headband." if "turtle" in s["prompt"].lower() else ""),
                   "aspect_ratio": "9:16" if pl.get("kind") == "릴스" else "4:5",
                   "medias": [{"value": r, "role": "image_references"} for r in refs]}
                  for s in pl.get("scenes", []) if (s.get("prompt") or "").strip() and not s["prompt"].strip().upper().startswith("N/A")]
        jobs.append({"file": x["file"], "idx": x["idx"], "title": pl["title"], "approved_credits": x.get("credits") or (pl.get("cost") or {}).get("credits"),
                     "video_clips": (pl.get("cost") or {}).get("video_clips", 0), "scenes": scenes})
    print(json.dumps(jobs, ensure_ascii=False, indent=1))


def save(name, idx, no, url):
    import requests
    ART.mkdir(parents=True, exist_ok=True)
    r = requests.get(url, timeout=120)
    r.raise_for_status()
    ext = ".png" if "png" in r.headers.get("content-type", "") else ".jpg"
    p = ART / f"{Path(name).stem}_{idx}_{no}{ext}"
    p.write_bytes(r.content)
    f, d = _load(name)
    pl = d["our_drafts"][idx]
    imgs = [i for i in pl.get("images", []) if i["no"] != no] + [{"no": no, "path": f"posts/trends/art/{p.name}"}]
    pl["images"] = sorted(imgs, key=lambda i: i["no"])
    pl["status"] = "그리는 중"
    _set_queue(name, idx, drawing=True)
    f.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"저장: {p.name} ({len(r.content) // 1024}KB)")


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
