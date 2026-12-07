"""스티디365 인스타·쓰레드 자동 게시 봇.

사용법:
  python bot.py generate            오늘 콘텐츠 생성 → posts/YYYY-MM-DD/ 에 저장
  python bot.py generate --sample   API 호출 없이 예시 콘텐츠로 카드만 그려보기
  python bot.py publish             저장된 오늘 콘텐츠를 인스타·쓰레드에 게시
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


def cmd_generate(sample: bool):
    from render import render

    d = today().date()
    folder = POSTS / d.isoformat()
    if (folder / "content.json").exists() and not sample:
        print(f"이미 생성됨: {folder}")
        return
    if sample:
        content = SAMPLE
        folder = ROOT / "sample"
    else:
        from generate import generate
        recent = [h["expression"] for h in load_history()]
        content = generate(d, recent)

    folder.mkdir(parents=True, exist_ok=True)
    (folder / "content.json").write_text(json.dumps(content, ensure_ascii=False, indent=2), encoding="utf-8")
    render(content, folder / "card.jpg", d)
    print(f"생성 완료: {folder}")
    print(json.dumps(content, ensure_ascii=False, indent=2))


def image_url_for(rel_path: str) -> str:
    """이미지가 푸시된 커밋의 raw URL. 공개 저장소여야 Meta 서버가 가져갈 수 있다."""
    if os.environ.get("IMAGE_BASE_URL"):
        return os.environ["IMAGE_BASE_URL"].rstrip("/") + "/" + rel_path
    repo = os.environ["GITHUB_REPOSITORY"]
    sha = os.environ.get("IMAGE_COMMIT_SHA") or os.environ["GITHUB_SHA"]
    return f"https://raw.githubusercontent.com/{repo}/{sha}/{rel_path}"


def cmd_publish():
    from publish import post_instagram, post_threads

    d = today().date().isoformat()
    folder = POSTS / d
    content = json.loads((folder / "content.json").read_text(encoding="utf-8"))
    result_path = folder / "result.json"
    result = json.loads(result_path.read_text(encoding="utf-8")) if result_path.exists() else {}

    url = image_url_for(f"posts/{d}/card.jpg")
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
    if errors:
        sys.exit("게시 실패:\n" + "\n".join(errors))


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
        cmd_publish()
    elif args[0] == "delete":
        cmd_delete(args[1])
    elif args[0] == "refresh-threads":
        cmd_refresh_threads()
    else:
        sys.exit(__doc__)
