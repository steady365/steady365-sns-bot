"""시안마다 효과 좋은 해시태그 고르기.

근거 데이터 (이미 모아 둔 것만 씀, 새로 긁지 않음)
- research/data/hashtag_posts.json : 해시태그별 지금 상위에 노출 중인 게시물 (좋아요·댓글)
  → 그 태그 상위 게시물의 좋아요 중앙값 = 그 태그에서 '상위에 들려면 필요한 반응' (경쟁 강도)
  → 상위 게시물들이 같이 단 태그 = 함께 쓰면 좋은 태그 후보
- research/visual_refs.json : 경쟁 계정의 잘된 게시물 (계정 평균 대비 몇 배)
  → 잘된 게시물에 자주 붙은 태그 = 실제로 성과 난 태그
Claude가 이 표와 시안 내용을 보고 큰 태그·중간 태그·작은 태그를 섞어 10개 안팎을 고르고 이유를 적는다.
"""
import json
import re
import statistics
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).parent
HT_POSTS = ROOT / "research" / "data" / "hashtag_posts.json"
VISUAL_REFS = ROOT / "research" / "visual_refs.json"
BAD = {"광고", "협찬", "제작지원", "유료광고", "ad", "sponsored", "릴스", "reels", "fyp", "추천", "팔로우", "맞팔", "좋아요"}
TAG_RE = re.compile(r"#([0-9A-Za-z_가-힣ぁ-んァ-ン一-龥]+)")


def tag_table(group: str, limit: int = 40) -> list[dict]:
    stats = defaultdict(lambda: {"posts": 0, "likes": [], "x": [], "top_median": None, "from": set()})
    ht = json.loads(HT_POSTS.read_text(encoding="utf-8")) if HT_POSTS.exists() else {}
    for tag, v in ht.items():
        likes = [p.get("like_count") or 0 for p in v.get("posts", [])]
        if likes:
            s = stats[tag.lower()]
            s["top_median"] = int(statistics.median(likes))
            s["from"].add("해시태그 상위")
        if v.get("group") != group:
            continue
        for p in v.get("posts", []):  # 상위 게시물이 같이 단 태그
            for t in set(TAG_RE.findall(p.get("caption") or "")):
                s = stats[t.lower()]
                s["posts"] += 1; s["likes"].append(p.get("like_count") or 0); s["from"].add("상위 게시물에 같이 붙음")
    refs = json.loads(VISUAL_REFS.read_text(encoding="utf-8")) if VISUAL_REFS.exists() else []
    for r in refs:
        if r.get("group") != group:
            continue
        for t in set(TAG_RE.findall(r.get("caption") or "")):
            s = stats[t.lower()]
            s["posts"] += 1; s["likes"].append(r.get("like_count") or 0)
            if r.get("x_median"):
                s["x"].append(r["x_median"])
            s["from"].add("경쟁 계정 잘된 글")
    rows = []
    for t, s in stats.items():
        if t in BAD or (s["posts"] < 2 and s["top_median"] is None):
            continue
        rows.append({"tag": "#" + t, "posts": s["posts"],
                     "median_likes": int(statistics.median(s["likes"])) if s["likes"] else None,
                     "median_x": round(statistics.median(s["x"]), 1) if s["x"] else None,
                     "top_median_likes": s["top_median"], "source": " · ".join(sorted(s["from"]))})
    rows.sort(key=lambda r: min(r["median_x"] or 0, 30) * 2 + r["posts"] + (3 if r["top_median_likes"] else 0), reverse=True)
    return rows[:limit]


SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["tags", "summary"],
    "properties": {
        "summary": {"type": "string", "description": "이 조합을 고른 이유 한두 문장 (쉬운 말)"},
        "tags": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["tag", "size", "why"],
            "properties": {"tag": {"type": "string", "description": "#로 시작, 띄어쓰기 없음"},
                           "size": {"type": "string", "enum": ["큰 태그", "중간 태그", "작은 태그", "브랜드"]},
                           "why": {"type": "string", "description": "근거 숫자를 넣어 짧게 (예: 경쟁 계정 잘된 글 5개에 붙음, 평균의 4.2배)"}}}},
    },
}


def pick_tags(c: dict, group: str) -> dict:
    """시안 내용 + 태그 성과표 → {'tags': [...], 'summary': str}."""
    import anthropic
    from config import MODEL
    table = tag_table(group)
    prompt = (
        "인스타그램 게시물에 붙일 해시태그를 골라 주세요. 목표: 이 게시물을 볼 한국인 2030이 실제로 검색·팔로우하는 태그로 노출을 최대로.\n"
        "규칙: 9~12개. 큰 태그(상위 게시물 좋아요가 수천 이상, 경쟁 셈) 2~3개 + 중간 태그 4~5개 + 작은 태그(구체적·틈새, 상위에 들기 쉬움) 2~3개 + #스티디365.\n"
        "아래 성과표에 있는 태그를 우선 쓰고, 표에 없는 태그는 이 게시물 주제에 꼭 맞는 구체적 태그만 2개까지. "
        "광고·협찬·아이돌 이름·주제와 무관한 태그는 빼세요. why에는 표의 숫자를 넣으세요(표에 없으면 '주제 맞춤').\n\n"
        f"[분야] {group}\n[태그 성과표] posts=붙은 잘된 글 수, median_x=그 글들이 계정 평균의 몇 배였는지(중앙값), median_likes=그 글들 좋아요 중앙값, top_median_likes=그 태그 상위 노출 글 좋아요 중앙값\n"
        f"{json.dumps(table, ensure_ascii=False)}\n\n[게시물]\n제목/표현: {c.get('expression')}\n뜻: {c.get('meaning')}\n캡션: {c.get('ig_caption')}\n"
        f"지금 붙은 태그: {' '.join(c.get('hashtags') or [])}")
    resp = anthropic.Anthropic().messages.create(
        model=MODEL, max_tokens=4000,
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": prompt}])
    out = json.loads(next(b.text for b in resp.content if b.type == "text"))
    seen, tags = set(), []
    for t in out["tags"]:
        t["tag"] = "#" + t["tag"].lstrip("#").replace(" ", "")
        if t["tag"].lower() not in seen:
            seen.add(t["tag"].lower()); tags.append(t)
    if "#스티디365" not in seen:
        tags.append({"tag": "#스티디365", "size": "브랜드", "why": "우리 계정 태그"})
    return {"tags": tags[:15], "summary": out["summary"]}


def tag_score(row: dict | None) -> int:
    """효과 점수 0~100: 잘된 글에 많이 붙을수록(40) · 그 글들이 계정 평균보다 잘될수록(40) · 인기 해시태그 목록에 있을수록(20)."""
    if not row:
        return 0
    return round(min(row["posts"], 30) / 30 * 40 + min(row.get("median_x") or 0, 10) / 10 * 40
                 + (20 if row.get("top_median_likes") else 0))


def attach(notes: list[dict], group: str) -> list[dict]:
    """고른 태그마다 근거 숫자를 붙이고 효과 점수 순으로 정렬."""
    table = {}
    for g in [group] + [x for x in ("영어", "일본어", "중국어", "뉴스") if x != group]:  # 다른 분야 성적도 참고 (더 많이 쓰인 쪽)
        for r in tag_table(g, limit=400):
            k = r["tag"].lower()
            if k not in table or r["posts"] > table[k]["posts"]:
                table[k] = r
    for t in notes:
        row = table.get(t["tag"].lower())
        t["data"] = {k: row.get(k) for k in ("posts", "median_likes", "median_x", "top_median_likes", "source")} if row else None
        t["score"] = tag_score(row)
    brand = [t for t in notes if t["size"] == "브랜드"]
    rest = sorted([t for t in notes if t["size"] != "브랜드"], key=lambda t: -t["score"])
    return rest + brand


def apply(c: dict, group: str):
    try:
        res = pick_tags(c, group)
        c["hashtags"] = [t["tag"] for t in res["tags"]]
        c["hashtag_notes"] = attach(res["tags"], group)
        c["hashtag_summary"] = res["summary"]
    except Exception as ex:  # 해시태그 분석이 실패해도 시안은 살린다
        print(f"해시태그 분석 실패(기본 태그 유지): {ex}")
