"""수집한 경쟁사 게시물에 레퍼런스 기준을 적용하고, Claude로 '잘되는 패턴' 플레이북을 만든다.

입력: research/data/posts.json
출력: research/references.json  기준을 통과한 레퍼런스 게시물 (등급 S/A/B)
      research/stats.json       형식·언어별 통계
      research/playbook.json    시안 생성에 쓰는 패턴·슬롯별 가이드 (generate.py가 읽음)
      research/report.md        사람이 읽는 분석 리포트
"""
import json
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))
KST = timezone(timedelta(hours=9))
CRITERIA = json.loads((HERE / "criteria.json").read_text(encoding="utf-8"))
SLOTS = ["영어", "일본어", "중국어", "뉴스"]


def fmt(p: dict) -> str:
    if p.get("media_product_type") == "REELS" or p.get("media_type") == "VIDEO":
        return "릴스(영상)"
    if p.get("media_type") == "CAROUSEL_ALBUM":
        return "캐러셀(여러 장)"
    return "단일 이미지"


def grade(p: dict) -> str | None:
    likes = p.get("like_count")
    if likes is None:
        return None
    cap = (p.get("caption") or "").lower()
    if any(w in cap for w in CRITERIA["exclude_caption_words"]):
        return None  # 이벤트·경품 글은 좋아요가 부풀려져 레퍼런스에서 뺌
    if likes >= CRITERIA["S_min_likes"]:
        return "S"
    if likes >= CRITERIA["A_min_likes"]:
        return "A"
    med = p.get("account_median_likes") or 0
    if likes >= CRITERIA["B_min_likes"] and med and likes >= med * CRITERIA["B_vs_account_median"]:
        return "B"
    return None


def build_stats(posts: list[dict], refs: list[dict]) -> dict:
    by = defaultdict(list)
    for p in posts:
        if p.get("like_count") is not None:
            by[(p["group"], fmt(p))].append(p["like_count"])
    fmt_stats = [{"분야": g, "형식": f, "게시물": len(v), "좋아요 중간값": int(statistics.median(v)),
                  "좋아요 최대": max(v)} for (g, f), v in sorted(by.items())]
    tier_fmt = Counter((r["grade"], r["format"]) for r in refs)
    hours = Counter(datetime.fromisoformat(r["timestamp"].replace("+0000", "+00:00")).astimezone(KST).hour for r in refs)
    cap_len = lambda xs: int(statistics.median([len(x.get("caption") or "") for x in xs])) if xs else 0
    return {
        "총 게시물": len(posts), "레퍼런스": len(refs),
        "등급별": dict(Counter(r["grade"] for r in refs)),
        "형식별 성과": fmt_stats,
        "레퍼런스 형식 분포": {f"{g}·{f}": n for (g, f), n in sorted(tier_fmt.items())},
        "레퍼런스 게시 시각(KST)": dict(sorted(hours.items())),
        "캡션 길이 중간값": {"레퍼런스": cap_len(refs), "전체": cap_len(posts)},
    }


PATTERN = {
    "type": "object", "additionalProperties": False,
    "required": ["id", "name", "description", "why_it_works", "hook_examples", "best_for", "ref_permalinks"],
    "properties": {
        "id": {"type": "string", "description": "짧은 영문 슬러그 (예: wrong-vs-right)"},
        "name": {"type": "string", "description": "패턴 이름 (한국어, 15자 이내)"},
        "description": {"type": "string", "description": "구성 방식 설명 (2~3문장)"},
        "why_it_works": {"type": "string", "description": "왜 반응이 좋은지 (데이터 근거 포함)"},
        "hook_examples": {"type": "array", "items": {"type": "string"}, "description": "스티디365에 맞게 바꾼 첫 줄 훅 예시 3개"},
        "best_for": {"type": "array", "items": {"type": "string", "enum": SLOTS}},
        "ref_permalinks": {"type": "array", "items": {"type": "string"}, "description": "근거가 된 레퍼런스 게시물 링크 2~5개 (입력에 있는 링크만)"},
    },
}
SLOT_GUIDE = {
    "type": "object", "additionalProperties": False,
    "required": ["slot", "angle", "recommended_format", "hook_rules", "caption_rules", "avoid", "pattern_ids"],
    "properties": {
        "slot": {"type": "string", "enum": SLOTS},
        "angle": {"type": "string", "description": "이 슬롯 콘텐츠의 방향 (2~3문장)"},
        "recommended_format": {"type": "string", "description": "추천 형식과 이유"},
        "hook_rules": {"type": "array", "items": {"type": "string"}},
        "caption_rules": {"type": "array", "items": {"type": "string"}},
        "avoid": {"type": "array", "items": {"type": "string"}},
        "pattern_ids": {"type": "array", "items": {"type": "string"}, "description": "이 슬롯에 우선 쓸 패턴 id"},
    },
}
PLAYBOOK = {
    "type": "object", "additionalProperties": False,
    "required": ["summary", "format_insights", "patterns", "slot_guides", "video_guide", "posting_guide"],
    "properties": {
        "summary": {"type": "array", "items": {"type": "string"}, "description": "핵심 인사이트 5~7개 (숫자 근거 포함)"},
        "format_insights": {"type": "array", "items": {"type": "string"}},
        "patterns": {"type": "array", "items": PATTERN, "description": "잘되는 콘텐츠 패턴 8~12개"},
        "slot_guides": {"type": "array", "items": SLOT_GUIDE, "description": "영어·일본어·중국어·뉴스 슬롯마다 1개씩, 총 4개"},
        "video_guide": {"type": "string", "description": "릴스로 만들 때 구성(초 단위 흐름, 자막, 길이) 가이드"},
        "posting_guide": {"type": "string", "description": "게시 시각·빈도·해시태그 운영 가이드"},
    },
}


def hashtag_text() -> str:
    """해시태그 인기 게시물(research/hashtags.py 결과)이 있으면 프롬프트에 넣을 요약."""
    p = HERE / "data" / "hashtag_posts.json"
    if not p.exists():
        return ""
    rows = []
    for tag, v in json.loads(p.read_text(encoding="utf-8")).items():
        for m in v["posts"][:8]:
            rows.append(f"#{tag} ({v['group']}) · {m.get('media_type')} · 좋아요 {m.get('like_count') or 0:,} · "
                        f"댓글 {m.get('comments_count') or 0:,} · {m.get('permalink')}\n  캡션: "
                        f"{(m.get('caption') or '').replace(chr(10), ' / ')[:200]}")
    return ("해시태그 인기 게시물(지금 해당 해시태그 상위 노출 중, 계정 무관):\n" + "\n".join(rows) + "\n\n") if rows else ""


def analyze_with_claude(stats: dict, refs: list[dict], accounts: list[dict]) -> dict:
    import anthropic
    from config import BRAND, MODEL

    sample = sorted(refs, key=lambda r: ("SAB".index(r["grade"]), -r["like_count"]))[:220]
    lines = [f"[{r['grade']}] {r['group']} · @{r['username']}(팔로워 {r['followers']:,}) · {r['format']} · "
             f"좋아요 {r['like_count']:,} · 댓글 {r.get('comments_count', 0):,} · 계정 중간값 대비 {r['x_median']}배 · "
             f"{r['permalink']}\n  캡션: {(r.get('caption') or '').replace(chr(10), ' / ')[:280]}" for r in sample]
    acc = [f"@{a['username']} ({a['group']}) 팔로워 {a['followers_count']:,} · 좋아요 중간값 {a['median_likes']:,.0f}"
           for a in accounts]
    prompt = (
        f"우리 브랜드: {BRAND['name']} — {BRAND['description']}\n"
        "목표: 단순 게시가 아니라 브랜드를 널리 알리는 것. 게시물당 좋아요 1만~10만을 노린다.\n"
        "하루 4개 슬롯을 운영한다: 영어 / 일본어 / 중국어 / 오늘의 뉴스(롱블랙·뉴닉처럼 깊이 있는 인사이트를 쉽게 풀어주는 글).\n\n"
        f"레퍼런스 기준: {json.dumps(CRITERIA, ensure_ascii=False)}\n\n"
        f"수집 계정:\n" + "\n".join(acc) + "\n\n"
        f"통계:\n{json.dumps(stats, ensure_ascii=False, indent=1)}\n\n"
        f"기준을 통과한 레퍼런스 게시물(상위 {len(sample)}개):\n" + "\n".join(lines) + "\n\n"
        + hashtag_text()
        + (f"참고 — Meta 광고 라이브러리에서 오래 게재 중인 경쟁 교육업체 광고 조사:\n"
           f"{(HERE / 'ad_insights.json').read_text(encoding='utf-8')}\n\n" if (HERE / "ad_insights.json").exists() else "")
        +
        "이 데이터를 근거로 스티디365가 따라 할 수 있는 플레이북을 만들어 주세요. "
        "추측이 아니라 위 게시물과 통계에서 보이는 것만 근거로 쓰고, 근거 링크는 위 목록에 있는 링크만 쓰세요. "
        "다른 계정의 문구를 그대로 베끼지 말고 '구조'를 가져오는 방향으로 정리하세요."
    )
    client = anthropic.Anthropic()
    # 레퍼런스가 많아 생각+출력이 길어지므로 넉넉한 한도 + 스트리밍(타임아웃 방지)
    with client.beta.messages.stream(
        model=MODEL, max_tokens=64000,
        betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        thinking={"type": "adaptive"},
        output_config={"effort": "high", "format": {"type": "json_schema", "schema": PLAYBOOK}},
        system="당신은 교육 브랜드의 인스타그램 성장 전략가입니다. 데이터에 근거해 간결하고 실행 가능하게 씁니다.",
        messages=[{"role": "user", "content": prompt}],
    ) as stream:
        resp = stream.get_final_message()
    if resp.stop_reason in ("refusal", "max_tokens"):
        raise RuntimeError(f"분석 실패: {resp.stop_reason}")
    pb = json.loads(next(b.text for b in resp.content if b.type == "text"))
    pb["slot_guides"] = {g.pop("slot"): g for g in pb["slot_guides"]}  # 슬롯 이름으로 찾기 쉽게
    return pb


def report_md(stats: dict, pb: dict, refs: list[dict], accounts: list[dict], failed: list[dict]) -> str:
    out = [f"# 경쟁사 레퍼런스 분석 ({datetime.now(KST):%Y-%m-%d})", "",
           f"계정 {len(accounts)}개 · 게시물 {stats['총 게시물']}개 수집 → 레퍼런스 {stats['레퍼런스']}개 "
           f"(S {stats['등급별'].get('S', 0)} · A {stats['등급별'].get('A', 0)} · B {stats['등급별'].get('B', 0)})", "",
           "## 핵심 인사이트", *[f"- {s}" for s in pb["summary"]], "", "## 형식", *[f"- {s}" for s in pb["format_insights"]],
           "", "## 잘되는 패턴"]
    for p in pb["patterns"]:
        out += [f"### {p['name']} (`{p['id']}`)", p["description"], f"- 왜 먹히나: {p['why_it_works']}",
                f"- 훅 예시: " + " / ".join(p["hook_examples"]), f"- 추천 슬롯: {', '.join(p['best_for'])}",
                "- 근거: " + " ".join(p["ref_permalinks"]), ""]
    out += ["## 슬롯별 가이드"]
    for s, g in pb["slot_guides"].items():
        out += [f"### {s}", g["angle"], f"- 형식: {g['recommended_format']}", *[f"- 훅: {x}" for x in g["hook_rules"]],
                *[f"- 캡션: {x}" for x in g["caption_rules"]], *[f"- 피하기: {x}" for x in g["avoid"]], ""]
    out += ["## 영상(릴스) 가이드", pb["video_guide"], "", "## 게시 운영", pb["posting_guide"], "",
            "## 상위 레퍼런스 30", "| 등급 | 분야 | 계정 | 형식 | 좋아요 | 링크 |", "|---|---|---|---|---|---|"]
    for r in sorted(refs, key=lambda r: -r["like_count"])[:30]:
        out.append(f"| {r['grade']} | {r['group']} | @{r['username']} | {r['format']} | {r['like_count']:,} | {r['permalink']} |")
    if failed:
        out += ["", "## 수집 못 한 계정 (개인 계정이거나 아이디가 다름)", ", ".join(f"@{f['username']}" for f in failed)]
    return "\n".join(out) + "\n"


def main():
    posts = json.loads((HERE / "data" / "posts.json").read_text(encoding="utf-8"))
    acc = json.loads((HERE / "data" / "accounts.json").read_text(encoding="utf-8"))
    since = datetime.now(timezone.utc) - timedelta(days=CRITERIA["recent_days"])
    recent = [p for p in posts if datetime.fromisoformat(p["timestamp"].replace("+0000", "+00:00")) >= since]
    refs = []
    for p in recent:
        g = grade(p)
        if g:
            med = p.get("account_median_likes") or 0
            refs.append({**p, "grade": g, "format": fmt(p), "x_median": round(p["like_count"] / med, 1) if med else None})
    stats = build_stats(recent, refs)
    (HERE / "references.json").write_text(json.dumps(sorted(refs, key=lambda r: -r["like_count"]), ensure_ascii=False, indent=1), encoding="utf-8")
    (HERE / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=1))
    if not refs:
        sys.exit("기준을 통과한 레퍼런스가 없습니다.")
    pb = analyze_with_claude(stats, refs, acc["accounts"])
    pb["generated_at"] = datetime.now(KST).isoformat(timespec="minutes")
    (HERE / "playbook.json").write_text(json.dumps(pb, ensure_ascii=False, indent=1), encoding="utf-8")
    (HERE / "report.md").write_text(report_md(stats, pb, refs, acc["accounts"], acc["failed"]), encoding="utf-8")
    print(f"플레이북 완료: 패턴 {len(pb['patterns'])}개")


if __name__ == "__main__":
    main()
