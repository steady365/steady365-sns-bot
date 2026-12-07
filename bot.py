"""스티디365 인스타·쓰레드 자동 게시 봇.

사용법:
  python bot.py generate            오늘 시안 3개 생성 → posts/YYYY-MM-DD/c1~c3 (게시 안 함)
  python bot.py generate --sample   API 호출 없이 예시 콘텐츠로 카드만 그려보기
  python bot.py publish 날짜 번호    검수한 시안을 인스타·쓰레드에 게시 (직접 실행할 때만)
  python bot.py delete 날짜          게시물 삭제
  python bot.py index               관리 화면용 목록 갱신
  python bot.py refresh-threads     쓰레드 토큰 연장 (새 토큰을 출력)
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).parent
POSTS = ROOT / "posts"
HISTORY = POSTS / "history.json"
KST = timezone(timedelta(hours=9))
REPO = "steady365/steady365-sns-bot"

SAMPLE = {
    "language": "영어", "theme": "미드 속 생활 표현",
    "expression": "I'm down.", "reading": "", "pron_ko": "아임 다운!",
    "meaning": "나 콜! / 좋아, 할래",
    "example": "Pizza and a movie tonight? — I'm down.",
    "example_ko": "오늘 밤 피자 먹고 영화 볼래? — 좋아, 콜!",
    "tip": "친구 제안에 가볍게 찬성할 때. 격식 있는 자리에선 피하세요.",
    "ig_caption": "친구가 뭐 하자고 할 때, 'Yes' 말고 이렇게 말해 보세요 👀\n\n✔ I'm down.\n= 나 콜! / 좋아, 할래\n\n...",
    "threads_text": "친구가 '오늘 치맥?' 하면 영어로는 딱 세 단어면 돼요. I'm down. 여러분은 요즘 어떤 제안에 I'm down 하고 싶나요?",
    "hashtags": ["#스티디365", "#영어공부"],
}


def today() -> datetime:
    return datetime.now(KST)


def load_history() -> list[dict]:
    return json.loads(HISTORY.read_text(encoding="utf-8")) if HISTORY.exists() else []


def save_history(items: list[dict]):
    HISTORY.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def cmd_generate(sample: bool, d=None):
    """시안 후보 N개를 만든다. 게시는 하지 않는다 (검수 후 publish로 직접 게시)."""
    from render import render

    if not d and os.environ.get("DRAFT_DATE"):
        from datetime import date as _date
        d = _date.fromisoformat(os.environ["DRAFT_DATE"])
    d = d or today().date()
    folder = ROOT / "sample" if sample else POSTS / d.isoformat()
    if not sample and list(folder.glob("c*.json")):
        print(f"이미 시안 있음: {folder}")
        return
    if sample:
        cands = [SAMPLE]
    else:
        from generate import generate
        recent = [h["expression"] for h in load_history()]
        cands = generate(d, recent, int(os.environ.get("CANDIDATES", "3")))

    folder.mkdir(parents=True, exist_ok=True)
    for i, c in enumerate(cands, 1):
        (folder / f"c{i}.json").write_text(json.dumps(c, ensure_ascii=False, indent=2), encoding="utf-8")
        render(c, folder / f"c{i}.jpg", d)
        print(f"시안 {i}: {c['expression']} — {c['meaning']}")
    build_index()


def build_index():
    """관리 화면·시트가 읽는 목록 (posts/index.json, posts/index.csv)."""
    import csv
    days = []
    for folder in sorted((p for p in POSTS.iterdir() if p.is_dir()), reverse=True):
        res = json.loads((folder / "result.json").read_text(encoding="utf-8")) if (folder / "result.json").exists() else {}
        cands = []
        for f in sorted(folder.glob("c*.json"), key=lambda x: int(x.stem[1:])):
            c = json.loads(f.read_text(encoding="utf-8"))
            cands.append({"n": int(f.stem[1:]), "card": f"posts/{folder.name}/{f.stem}.jpg", **c})
        if not cands:
            continue
        if res.get("deleted"):
            status = "삭제"
        elif res.get("instagram") or res.get("threads"):
            status = "게시완료"
        else:
            status = "검수대기"
        days.append({"date": folder.name, "language": cands[0]["language"], "theme": cands[0]["theme"],
                     "status": status, "chosen": res.get("chosen"), "instagram": res.get("instagram"),
                     "threads": res.get("threads"), "candidates": cands})
    (POSTS / "index.json").write_text(json.dumps(days, ensure_ascii=False, indent=1), encoding="utf-8")
    with open(POSTS / "index.csv", "w", encoding="utf-8", newline="") as fp:
        w = csv.writer(fp)
        w.writerow(["날짜", "상태", "언어", "주제", "시안", "선택", "표현", "발음", "뜻", "예문", "예문 해석", "팁",
                    "인스타 캡션", "쓰레드 글", "해시태그", "카드 이미지"])
        for day in days:
            for c in day["candidates"]:
                w.writerow([day["date"], day["status"], day["language"], day["theme"], c["n"],
                            "✅" if day["chosen"] == c["n"] else "", c["expression"], c.get("pron_ko", ""),
                            c["meaning"], c["example"], c["example_ko"], c["tip"], c["ig_caption"],
                            c["threads_text"], " ".join(c["hashtags"]),
                            f"https://raw.githubusercontent.com/{REPO}/main/{c['card']}"])


def image_url_for(rel_path: str) -> str:
    """이미지가 푸시된 커밋의 raw URL. 공개 저장소여야 Meta 서버가 가져갈 수 있다."""
    if os.environ.get("IMAGE_BASE_URL"):
        return os.environ["IMAGE_BASE_URL"].rstrip("/") + "/" + rel_path
    sha = os.environ.get("IMAGE_COMMIT_SHA") or os.environ.get("GITHUB_SHA") or "main"
    return f"https://raw.githubusercontent.com/{os.environ.get('GITHUB_REPOSITORY', REPO)}/{sha}/{rel_path}"


def cmd_publish(d: str, n: int):
    """검수한 시안 n번을 게시한다. 사람이 날짜·번호를 정해 직접 실행할 때만 호출된다."""
    from publish import post_instagram, post_threads

    folder = POSTS / d
    content = json.loads((folder / f"c{n}.json").read_text(encoding="utf-8"))
    result_path = folder / "result.json"
    result = json.loads(result_path.read_text(encoding="utf-8")) if result_path.exists() else {}
    if result.get("chosen") and result["chosen"] != n and (result.get("instagram") or result.get("threads")):
        sys.exit(f"{d}에는 이미 시안 {result['chosen']}번이 게시돼 있어요.")
    result["chosen"] = n

    url = image_url_for(f"posts/{d}/c{n}.jpg")
    caption = content["ig_caption"].strip() + "\n\n" + " ".join(content["hashtags"])
    errors = []
    targets = [("instagram", lambda: post_instagram(url, caption)),
               ("threads", lambda: post_threads(url, content["threads_text"]))]
    for name, fn in targets:
        if result.get(name):
            print(f"{name}: 이미 게시됨 ({result[name]})")
            continue
        if os.environ.get(f"SKIP_{name.upper()}") == "1":
            continue
        try:
            result[name] = fn()
            print(f"{name}: 게시 완료 id={result[name]}")
        except Exception as e:  # 한쪽이 실패해도 다른 쪽은 시도
            errors.append(f"{name}: {e}")
            print(f"{name}: 실패 — {e}", file=sys.stderr)

    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    history = load_history()
    if not any(h["date"] == d for h in history):
        history.append({"date": d, "language": content["language"], "expression": content["expression"]})
        save_history(history)
    build_index()
    if errors:
        sys.exit("게시 실패:" + chr(10) + chr(10).join(errors))


def cmd_delete(d: str):
    from publish import delete_instagram, delete_threads
    result_path = POSTS / d / "result.json"
    result = json.loads(result_path.read_text(encoding="utf-8"))
    errors = []
    for name, fn in [("instagram", delete_instagram), ("threads", delete_threads)]:
        mid = result.get(name)
        if not mid:
            continue
        try:
            fn(mid)
            result[name] = None
            result.setdefault("deleted", {})[name] = mid
            print(f"{name}: 삭제 완료 ({mid})")
        except Exception as e:
            errors.append(f"{name}: {e}")
            print(f"{name}: 삭제 실패 — {e}", file=sys.stderr)
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    if errors:
        sys.exit(chr(10).join(errors))


def cmd_refresh_threads():
    from publish import refresh_threads_token
    data = refresh_threads_token(os.environ["THREADS_ACCESS_TOKEN"])
    days = int(data.get("expires_in", 0)) // 86400
    print(f"새 토큰 유효기간: {days}일", file=sys.stderr)
    print(data["access_token"])


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        sys.exit(__doc__)
    if args[0] == "generate":
        cmd_generate("--sample" in args)
    elif args[0] == "publish":
        if len(args) < 3:
            sys.exit("사용법: python bot.py publish YYYY-MM-DD 시안번호")
        cmd_publish(args[1], int(args[2]))
    elif args[0] == "index":
        build_index()
    elif args[0] == "delete":
        cmd_delete(args[1])
    elif args[0] == "refresh-threads":
        cmd_refresh_threads()
    else:
        sys.exit(__doc__)
