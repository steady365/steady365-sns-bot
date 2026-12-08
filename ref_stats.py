"""오늘의 레퍼 성적표: 지금 숫자(좋아요·댓글·조회수·팔로워)를 다시 받아 기준점으로 등급을 매기고 추천 3~4개를 고른다.

받을 수 있는 숫자 (Instagram Graph API · Business Discovery, 다른 계정 공개 게시물)
- 좋아요, 댓글, 팔로워 수, 그 계정 최근 50개 게시물 → 계정 평균 대비 몇 배, 계정 안에서 몇 위
- 조회수(view_count)는 인스타가 주는 경우에만 (안 주면 비워 둠)
- 공유·저장 수는 인스타가 다른 계정 것은 공개하지 않음 → 표시하지 않음

기준점 (BASELINE)
- 계정 평균 대비: 그 계정이 평소 받는 좋아요(최근 50개 중앙값)의 몇 배인지 → 계정 크기와 상관없이 '이 글이 특히 잘됐다'
- 반응률: (좋아요+댓글) ÷ 팔로워 → 팔로워 대비 얼마나 반응했는지
- 등급  S: 평균의 20배↑ 또는 반응률 20%↑ / A: 8배↑ 또는 5%↑ / B: 2배↑ 또는 1.5%↑ / C: 기준 미달
"""
import math
import os
import statistics
from datetime import datetime, timezone

import requests

GRAPH = f"https://graph.facebook.com/{os.environ.get('GRAPH_API_VERSION', 'v23.0')}"
BASE_F = "id,permalink,like_count,comments_count,timestamp,media_type"
BASELINE = {"S": (20, 20.0), "A": (8, 5.0), "B": (2, 1.5)}  # (평균 대비 배수, 반응률 %)


def _discover(user: str) -> dict | None:
    uid, token = os.environ.get("IG_USER_ID"), os.environ.get("IG_ACCESS_TOKEN")
    if not uid or not token:
        return None
    for f in (BASE_F + ",view_count", BASE_F):  # 조회수를 못 주면 빼고 다시
        d = requests.get(f"{GRAPH}/{uid}", params={
            "fields": f"business_discovery.username({user}){{followers_count,media.limit(50){{{f}}}}}",
            "access_token": token}, timeout=60).json()
        if "error" not in d:
            return d["business_discovery"]
    print(f"@{user}: 숫자를 못 받았어요 ({d['error'].get('message')})")
    return None


def grade(x: float | None, er: float | None) -> str:
    for g, (bx, ber) in BASELINE.items():
        if (x or 0) >= bx or (er or 0) >= ber:
            return g
    return "C"


def score(s: dict) -> float:
    return round(min(s.get("x_median") or 0, 10) * 6 + min(s.get("er") or 0, 10) * 4
                 + math.log10((s.get("likes") or 0) + 1) * 5, 1)


def enrich(items: list[dict]) -> None:
    cache = {}
    now = datetime.now(timezone.utc)
    for r in items:
        u = r["username"]
        if u not in cache:
            cache[u] = _discover(u)
        bd = cache[u]
        s = {"likes": r.get("like_count"), "x_median": r.get("x_median"), "live": False}
        if bd:
            ms = bd.get("media", {}).get("data", [])
            short = (r.get("permalink") or "").rstrip("/").split("/")[-1]
            m = next((m for m in ms if m["id"] == r["id"] or (short and short in (m.get("permalink") or ""))), None)
            likes_all = sorted(x.get("like_count") or 0 for x in ms)
            med = statistics.median(likes_all) if likes_all else None
            s["followers"] = bd.get("followers_count")
            s["account_median_likes"] = int(med) if med is not None else None
            if m:
                s.update(live=True, likes=m.get("like_count"), comments=m.get("comments_count"), views=m.get("view_count"))
                if med:
                    s["x_median"] = round((s["likes"] or 0) / max(med, 1), 1)
                s["rank"] = 1 + sum((x.get("like_count") or 0) > (s["likes"] or 0) for x in ms)
                s["rank_of"] = len(ms)
                try:
                    s["days_ago"] = (now - datetime.fromisoformat(m["timestamp"].replace("+0000", "+00:00"))).days
                except Exception:
                    pass
        if s.get("followers"):
            s["er"] = round(((s.get("likes") or 0) + (s.get("comments") or 0)) / s["followers"] * 100, 2)
        s["grade"] = grade(s.get("x_median"), s.get("er"))
        s["score"] = score(s)
        r["stats"] = s
    # 추천: 기준 통과(S·A·B) 중 점수 높은 순, 분야가 겹치지 않게 먼저 → 최대 4개
    # 추천도 같은 규칙: 좋아요 1천 개 미만은 빼고, 1만 개 이상을 먼저
    lk = lambda r: r["stats"].get("likes") if r["stats"].get("likes") is not None else (r.get("like_count") or 0)
    ok = sorted([r for r in items if r["stats"]["grade"] != "C" and lk(r) >= 1000],
                key=lambda r: (lk(r) < 10000, -r["stats"]["score"]))
    rec, groups = [], set()
    for first in (True, False):
        for r in ok:
            if len(rec) >= 4:
                break
            if r in rec or (first and r["group"] in groups):
                continue
            rec.append(r); groups.add(r["group"])
    for r in items:
        r["recommend"] = r in rec
        r["rec_rank"] = rec.index(r) + 1 if r in rec else None
