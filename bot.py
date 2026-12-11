"""스티디365 인스타·쓰레드 게시 봇 — 하루 4개 슬롯(영어·일본어·중국어·오늘의 뉴스).

사용법:
  python bot.py generate [슬롯...]       오늘 시안 생성 → posts/날짜/슬롯/c1~c3 (게시 안 함)
  python bot.py generate --sample        API 없이 예시 카드만 그려보기
  python bot.py publish 날짜 슬롯 번호    검수한 시안을 인스타·쓰레드에 게시 (사람이 직접 요청할 때만)
  python bot.py delete 날짜 슬롯          게시물 삭제
  python bot.py refs [날짜]              오늘의 레퍼 12개 고르기 (경쟁 계정 여러 곳)
  python bot.py make 날짜 3,7,9:ja       고른 레퍼 번호로 그 화면을 닮은 시안 만들기 (:슬롯 으로 언어 바꾸기)
  python bot.py finish 날짜               힉스필드 그림(posts/날짜/슬롯/art/)을 넣어 시안 마무리
  python bot.py index                    관리 화면용 목록 갱신
  python bot.py refresh-threads          쓰레드 토큰 연장 (새 토큰을 출력)
슬롯: en(영어) ja(일본어) zh(중국어) news(오늘의 뉴스)
"""
import json
import os
import sys
import traceback
from datetime import date as _date, datetime, timedelta, timezone
from pathlib import Path

from config import FORMAT_LABEL, FORMAT_PLAN, SLOTS

ROOT = Path(__file__).parent
POSTS = ROOT / "posts"
HISTORY = POSTS / "history.json"
KST = timezone(timedelta(hours=9))
REPO = "steady365/steady365-sns-bot"
PAGES = "https://steady365.github.io/steady365-sns-bot"  # 영상은 올바른 형식(video/mp4)으로 주는 Pages 주소로 넘긴다


def slot_format(slot: str, d: _date) -> str:
    """오늘 이 슬롯의 형식 (FORMAT 환경변수로 덮어쓰기 가능: reel/card/carousel)."""
    return os.environ.get("FORMAT") or FORMAT_PLAN[slot][d.weekday()]

SAMPLE = {
    "language": "영어", "theme": "미드 속 생활 표현", "hook": "Yes 말고 이렇게 말해 보세요",
    "expression": "I'm down.", "reading": "", "pron_ko": "아임 다운!",
    "meaning": "나 콜! / 좋아, 할래",
    "example": "Pizza and a movie tonight? — I'm down.",
    "example_ko": "오늘 밤 피자 먹고 영화 볼래? — 좋아, 콜!",
    "tip": "친구 제안에 가볍게 찬성할 때. 격식 있는 자리에선 피하세요.",
    "ig_caption": "친구가 뭐 하자고 할 때, 'Yes' 말고 이렇게 말해 보세요 👀", "threads_text": "I'm down.",
    "hashtags": ["#스티디365", "#영어공부"], "pattern_id": "basic", "reference_note": "예시",
}
SAMPLE_NEWS = {
    "language": "뉴스", "theme": "오늘의 뉴스", "hook": "회의가 사라지는 회사들",
    "headline": "회의 없는 수요일, 진짜 효과 있을까?", "subhead": "글로벌 기업들이 '노 미팅 데이'를 늘리는 이유",
    "source_name": "Example News", "source_url": "https://example.com",
    "what": "여러 글로벌 기업이 일주일에 하루, 사내 회의를 모두 없애는 '노 미팅 데이'를 도입하고 있어요.",
    "why": "회의가 줄면 몰입 시간이 늘어요. 핵심은 회의를 없애는 게 아니라 '꼭 필요한 회의만 남기는 기준'을 만드는 데 있어요.",
    "takeaway": "내 캘린더에도 '집중 블록' 하나 만들어 볼까요?",
    "en_sentence": "More companies are blocking out meeting-free days to protect deep work.",
    "en_sentence_ko": "더 많은 회사가 깊이 몰입하는 시간을 지키려고 회의 없는 날을 정하고 있어요.",
    "key_expression": "blocking out", "key_meaning": "block out: (일정을) 비워 두다, 확보하다",
    "ig_caption": "예시", "threads_text": "예시", "hashtags": ["#스티디365"], "pattern_id": "basic", "reference_note": "예시",
}
SAMPLE_NEWS["expression"], SAMPLE_NEWS["meaning"] = SAMPLE_NEWS["headline"], SAMPLE_NEWS["subhead"]


def today() -> _date:
    return datetime.now(KST).date()


def load_history() -> list[dict]:
    return json.loads(HISTORY.read_text(encoding="utf-8")) if HISTORY.exists() else []


def save_history(items: list[dict]):
    HISTORY.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def card_files(folder: Path, n: int) -> list[str]:
    """시안 n번의 미디어 파일 (릴스 c1.mp4 / 단일 카드 c1.jpg / 캐러셀 c1-1.jpg…)."""
    for one in (f"c{n}.mp4", f"c{n}.jpg"):
        if (folder / one).exists():
            return [one]
    return sorted((p.name for p in folder.glob(f"c{n}-*.jpg")), key=lambda x: int(x.split("-")[1].split(".")[0]))


def render_candidate(c: dict, folder: Path, n: int, d: _date):
    fmt = c.get("format") or ("carousel" if c["language"] == "뉴스" else "card")
    if fmt == "reel":
        from render_reel import render_reel
        render_reel(c, folder, f"c{n}", d)
    elif c["language"] == "뉴스":
        from render_news import render_news
        render_news(c, folder, f"c{n}", d)
    elif fmt == "carousel":
        from render_carousel import render_carousel
        render_carousel(c, folder, f"c{n}", d)
    else:
        from render import render
        render(c, folder / f"c{n}.jpg", d)


def cmd_generate(slots: list[str], sample: bool):
    """슬롯별 시안 후보를 만든다. 게시는 하지 않는다 (검수 후 publish로 직접 게시)."""
    d = _date.fromisoformat(os.environ["DRAFT_DATE"]) if os.environ.get("DRAFT_DATE") else today()
    n = int(os.environ.get("CANDIDATES", "3"))
    if sample:
        render_candidate(SAMPLE, ROOT / "sample", 1, d)
        render_candidate(SAMPLE_NEWS, ROOT / "sample", 2, d)
        print("sample/ 에 예시 카드를 그렸어요.")
        return
    history = load_history()
    failed = []
    for slot in slots:
        folder = POSTS / d.isoformat() / slot
        if list(folder.glob("c*.json")) and os.environ.get("REGENERATE") == "true":  # 글부터 새로 (레퍼런스 붙여서)
            for old in folder.glob("c*"):
                old.unlink()
            print(f"[{slot}] 기존 시안 지우고 새로 만듦")
        if list(folder.glob("c*.json")):
            if os.environ.get("RERENDER") == "true":  # 글은 그대로 두고 화면만 새 템플릿으로 다시 그리기
                for j in sorted(folder.glob("c*.json")):
                    i = int(j.stem[1:])
                    for old in [*folder.glob(f"c{i}.*"), *folder.glob(f"c{i}-*"), *folder.glob(f"c{i}_cover.*")]:
                        if old.suffix != ".json":
                            old.unlink()
                    render_candidate(json.loads(j.read_text(encoding="utf-8")), folder, i, d)
                print(f"[{slot}] 새 템플릿으로 다시 그림")
            else:
                print(f"[{slot}] 이미 시안 있음")
            continue
        try:
            from generate import generate_lang, generate_news
            lang = SLOTS[slot]["language"]
            fmt = slot_format(slot, d)
            recent = [h["expression"] for h in history if h.get("slot") == slot]
            print(f"[{slot}] 오늘 형식: {FORMAT_LABEL[fmt]}")
            cands = generate_news(d, recent, n, fmt) if slot == "news" else generate_lang(d, lang, recent, n, fmt)
            folder.mkdir(parents=True, exist_ok=True)
            for i, c in enumerate(cands, 1):
                (folder / f"c{i}.json").write_text(json.dumps(c, ensure_ascii=False, indent=2), encoding="utf-8")
                render_candidate(c, folder, i, d)
                print(f"[{slot}] 시안 {i}: {c['expression']} — {c['meaning']} ({c.get('pattern_id')})")
        except Exception:  # 한 슬롯이 실패해도 나머지는 계속
            traceback.print_exc()
            failed.append(slot)
    build_index()
    if failed:
        sys.exit(f"시안 생성 실패 슬롯: {', '.join(failed)}")


def slot_status(res: dict) -> str:
    if res.get("instagram") or res.get("threads"):
        return "게시완료"  # 한쪽이라도 아직 올라가 있으면
    if res.get("deleted"):
        return "삭제"
    return "검수대기"


def build_index():
    """관리 화면·시트가 읽는 목록 (posts/index.json, posts/index.csv)."""
    import csv
    days = []
    for day in sorted((p for p in POSTS.iterdir() if p.is_dir()), reverse=True):
        slots = []
        for slot in SLOTS:
            folder = day / slot
            if not folder.is_dir():
                continue
            res = json.loads((folder / "result.json").read_text(encoding="utf-8")) if (folder / "result.json").exists() else {}
            cands = []
            for f in sorted(folder.glob("c*.json"), key=lambda x: int(x.stem[1:])):
                n = int(f.stem[1:])
                c = json.loads(f.read_text(encoding="utf-8"))
                cards = [f"posts/{day.name}/{slot}/{x}" for x in card_files(folder, n)]
                cover = folder / f"c{n}_cover.jpg"
                c.setdefault("format", "carousel" if len(cards) > 1 else "reel" if cards and cards[0].endswith(".mp4") else "card")
                v = sum((folder / Path(x).name).stat().st_size for x in cards if (folder / Path(x).name).exists()) % 1000003
                cands.append({"n": n, "v": v, "cards": cards, "cover": f"posts/{day.name}/{slot}/{cover.name}" if cover.exists() else None, **c})
            if cands:
                fmt = cands[0]["format"]
                slots.append({"slot": slot, "label": SLOTS[slot]["label"], "theme": cands[0]["theme"],
                              "format": fmt, "format_label": FORMAT_LABEL.get(fmt, fmt),
                              "status": slot_status(res), "chosen": res.get("chosen"),
                              "instagram": res.get("instagram"), "threads": res.get("threads"), "candidates": cands})
        rf = day / "refs.json"
        refs = json.loads(rf.read_text(encoding="utf-8")) if rf.exists() else None
        if slots or refs:
            days.append({"date": day.name, "slots": slots, "refs": refs})
    (POSTS / "index.json").write_text(json.dumps(days, ensure_ascii=False, indent=1), encoding="utf-8")
    with open(POSTS / "index.csv", "w", encoding="utf-8", newline="") as fp:
        w = csv.writer(fp)
        w.writerow(["날짜", "슬롯", "상태", "주제", "시안", "선택", "제목/표현", "뜻/부제", "참고 패턴", "참고 이유", "레퍼 링크", "레퍼에서 가져온 것",
                    "인스타 캡션", "쓰레드 글", "해시태그", "카드 이미지"])
        for day in days:
            for s in day["slots"]:
                for c in s["candidates"]:
                    w.writerow([day["date"], s["label"], s["status"], s["theme"], c["n"],
                                "✅" if s["chosen"] == c["n"] else "", c["expression"], c["meaning"],
                                c.get("pattern_id", ""), c.get("reference_note", ""),
                                (c.get("ref") or {}).get("permalink", ""), c.get("ref_borrowed", ""), c["ig_caption"],
                                c["threads_text"], " ".join(c["hashtags"]),
                                " ".join(f"https://raw.githubusercontent.com/{REPO}/main/{x}" for x in c["cards"])])


def image_url_for(rel_path: str) -> str:
    """이미지가 푸시된 커밋의 raw URL. 공개 저장소여야 Meta 서버가 가져갈 수 있다."""
    if os.environ.get("IMAGE_BASE_URL"):
        return os.environ["IMAGE_BASE_URL"].rstrip("/") + "/" + rel_path
    sha = os.environ.get("IMAGE_COMMIT_SHA") or os.environ.get("GITHUB_SHA") or "main"
    return f"https://raw.githubusercontent.com/{os.environ.get('GITHUB_REPOSITORY', REPO)}/{sha}/{rel_path}"


def cmd_publish(d: str, slot: str, n: int):
    """검수한 시안 n번을 게시한다. 사람이 날짜·슬롯·번호를 정해 직접 요청할 때만 호출된다."""
    from publish import post_instagram, post_threads

    folder = POSTS / d / slot
    content = json.loads((folder / f"c{n}.json").read_text(encoding="utf-8"))
    result_path = folder / "result.json"
    result = json.loads(result_path.read_text(encoding="utf-8")) if result_path.exists() else {}
    if result.get("chosen") and result["chosen"] != n and (result.get("instagram") or result.get("threads")):
        sys.exit(f"{d} {slot}에는 이미 시안 {result['chosen']}번이 게시돼 있어요.")
    dr = content.get("draw") or {}  # 수정 중·그림 대기 중인 시안은 게시 막기 (완성되지 않은 그림이 올라가지 않게)
    if dr.get("status") in ("대기", "그리는 중") or content.get("art_status") in ("그림 대기", "그리는 중"):
        sys.exit(f"{d} {slot} 시안 {n}번은 아직 그림이 완성되지 않았어요 (그림 대기 중). 그림을 다 그린 뒤 게시해 주세요.")
    result["chosen"] = n

    files = card_files(folder, n)
    caption = content["ig_caption"].strip() + "\n\n" + " ".join(content["hashtags"])
    if files[0].endswith(".mp4"):  # 릴스
        from publish import post_instagram_reel, post_threads_video
        video = f"{os.environ.get('VIDEO_BASE_URL', PAGES).rstrip('/')}/posts/{d}/{slot}/{files[0]}"
        cover = image_url_for(f"posts/{d}/{slot}/c{n}_cover.jpg") if (folder / f"c{n}_cover.jpg").exists() else None
        targets = [("instagram", lambda: post_instagram_reel(video, caption, cover)),
                   ("threads", lambda: post_threads_video(video, content["threads_text"]))]
    else:
        urls = [image_url_for(f"posts/{d}/{slot}/{x}") for x in files]
        targets = [("instagram", lambda: post_instagram(urls, caption)),
                   ("threads", lambda: post_threads(urls, content["threads_text"]))]
    errors = []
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
    if not errors:  # 저장소 용량 절약: 고르지 않은 릴스 영상은 지운다 (커버·대본은 남김)
        for other in folder.glob("c*.mp4"):
            if other.name != f"c{n}.mp4":
                other.unlink()
    history = load_history()
    if not any(h["date"] == d and h.get("slot") == slot for h in history):
        history.append({"date": d, "slot": slot, "language": content["language"], "expression": content["expression"]})
        save_history(history)
    build_index()
    if errors:
        sys.exit("게시 실패:" + chr(10) + chr(10).join(errors))


def cmd_delete(d: str, slot: str):
    from publish import delete_instagram, delete_threads
    result_path = POSTS / d / slot / "result.json"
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
    build_index()
    if errors:
        sys.exit(chr(10).join(errors))


def cmd_refresh_threads():
    from publish import refresh_threads_token
    data = refresh_threads_token(os.environ["THREADS_ACCESS_TOKEN"])
    print(f"새 토큰 유효기간: {int(data.get('expires_in', 0)) // 86400}일", file=sys.stderr)
    print(data["access_token"])


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        sys.exit(__doc__)
    if args[0] == "generate":
        chosen = [a for a in args[1:] if a in SLOTS] or (os.environ.get("SLOTS", "").split() or list(SLOTS))
        cmd_generate(chosen, "--sample" in args)
    elif args[0] == "publish" and len(args) == 4 and args[2] in SLOTS:
        cmd_publish(args[1], args[2], int(args[3]))
    elif args[0] == "delete" and len(args) == 3:
        cmd_delete(args[1], args[2])
    elif args[0] == "refs":  # 오늘의 레퍼 12 고르기
        from ref_flow import pick_daily
        pick_daily(_date.fromisoformat(args[1]) if len(args) > 1 else today())
        build_index()
    elif args[0] == "make" and len(args) == 3:  # 고른 레퍼로 시안: make 날짜 3,7,9:ja
        from ref_flow import make
        bad = make(_date.fromisoformat(args[1]), args[2], load_history())
        build_index()
        if bad:
            sys.exit(f"만들지 못한 레퍼: {bad}")
    elif args[0] == "finish" and len(args) == 2:  # 힉스필드 그림을 올린 뒤 마무리
        from ref_flow import finish
        bad = finish(_date.fromisoformat(args[1]))
        build_index()
        if bad:
            sys.exit(f"마무리 못 한 시안: {bad}")
    elif args[0] == "swap" and len(args) == 3:  # 레퍼 바꾸기: swap 날짜 3,5 | all
        from ref_flow import swap
        swap(_date.fromisoformat(args[1]), args[2])
        build_index()
    elif args[0] == "edit" and len(args) == 4:  # 시안 고치기: edit 날짜 슬롯 c1 (요청 글은 EDIT_REQUEST 환경변수)
        from ref_flow import edit
        edit(_date.fromisoformat(args[1]), args[2], args[3], os.environ["EDIT_REQUEST"])
        build_index()
    elif args[0] == "tpl-save" and len(args) == 4:  # 우리 양식 저장: tpl-save 날짜 슬롯 c1 (이름은 TPL_NAME)
        from tpl import save
        save(_date.fromisoformat(args[1]), args[2], args[3], os.environ.get("TPL_NAME", ""))
    elif args[0] == "tpl-make" and len(args) == 4:  # 양식으로 만들기: tpl-make 날짜 양식id 슬롯
        from tpl import make as tmake
        tmake(_date.fromisoformat(args[1]), args[2], args[3], load_history())
        build_index()
    elif args[0] == "tpl-rename" and len(args) == 2:  # 이름은 TPL_NAME
        from tpl import rename
        rename(args[1], os.environ.get("TPL_NAME", ""))
    elif args[0] == "tpl-remove" and len(args) == 2:
        from tpl import remove
        remove(args[1])
    elif args[0] == "refstats" and len(args) == 2:  # 오늘의 레퍼 성적표만 다시
        from ref_flow import restat
        restat(_date.fromisoformat(args[1]))
        build_index()
    elif args[0] == "index":
        build_index()
    elif args[0] == "refresh-threads":
        cmd_refresh_threads()
    else:
        sys.exit(__doc__)
