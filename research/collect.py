"""경쟁사 인스타 게시물 수집 (Instagram Graph API · Business Discovery).

우리 계정 토큰으로 다른 '비즈니스/크리에이터' 계정의 공개 게시물과 좋아요·댓글 수를 가져온다.
결과: research/data/posts.json (게시물 전체), research/data/accounts.json (계정별 요약)

  python research/collect.py            competitors.json의 모든 계정 수집
  PER_ACCOUNT=150 python research/collect.py
"""
import json
import os
import statistics
import sys
import time
from pathlib import Path

import requests

HERE = Path(__file__).parent
DATA = HERE / "data"
GRAPH = f"https://graph.facebook.com/{os.environ.get('GRAPH_API_VERSION', 'v23.0')}"
MEDIA_FIELDS = "id,caption,like_count,comments_count,media_type,media_product_type,permalink,timestamp"


def fetch_account(username: str, per_account: int) -> tuple[dict, list[dict]]:
    uid, token = os.environ["IG_USER_ID"], os.environ["IG_ACCESS_TOKEN"]
    posts, after, profile = [], None, {}
    while len(posts) < per_account:
        media = f"media.limit(50){'.after(' + after + ')' if after else ''}{{{MEDIA_FIELDS}}}"
        fields = f"business_discovery.username({username}){{username,name,biography,followers_count,media_count,{media}}}"
        r = requests.get(f"{GRAPH}/{uid}", params={"fields": fields, "access_token": token}, timeout=60)
        data = r.json()
        if "error" in data:
            raise RuntimeError(data["error"].get("message", str(data["error"])))
        bd = data["business_discovery"]
        profile = {k: bd.get(k) for k in ("username", "name", "biography", "followers_count", "media_count")}
        page = bd.get("media", {})
        posts += page.get("data", [])
        after = page.get("paging", {}).get("cursors", {}).get("after")
        if not after or not page.get("data"):
            break
        time.sleep(1)
    return profile, posts[:per_account]


def token_check():
    """토큰 권한 진단 (토큰 값은 출력하지 않음)."""
    t = os.environ["IG_ACCESS_TOKEN"]
    d = requests.get(f"{GRAPH}/debug_token", params={"input_token": t, "access_token": t}, timeout=30).json()
    info = d.get("data", d)
    print("토큰 진단:", {k: info.get(k) for k in ("type", "app_id", "is_valid", "scopes", "error")})


def main():
    token_check()
    per_account = int(os.environ.get("PER_ACCOUNT", "100"))
    groups = json.loads((HERE / "competitors.json").read_text(encoding="utf-8"))
    DATA.mkdir(parents=True, exist_ok=True)
    all_posts, accounts, failed = [], [], []
    for group, names in groups.items():
        if group.startswith("_"):
            continue
        for name in names:
            try:
                profile, posts = fetch_account(name, per_account)
            except Exception as e:
                failed.append({"username": name, "group": group, "error": str(e)[:160]})
                print(f"  ✗ {name}: {str(e)[:100]}")
                continue
            likes = [p["like_count"] for p in posts if p.get("like_count") is not None]
            median = statistics.median(likes) if likes else 0
            for p in posts:
                p.update(username=profile["username"], group=group, followers=profile["followers_count"],
                         account_median_likes=median)
            all_posts += posts
            accounts.append({**profile, "group": group, "collected": len(posts),
                             "median_likes": median, "max_likes": max(likes) if likes else None,
                             "likes_hidden": len(posts) - len(likes)})
            print(f"  ✓ {name}: 팔로워 {profile['followers_count']:,} · 게시물 {len(posts)}개 · 좋아요 중간값 {median:,.0f}")
            time.sleep(1)
    (DATA / "posts.json").write_text(json.dumps(all_posts, ensure_ascii=False, indent=1), encoding="utf-8")
    (DATA / "accounts.json").write_text(json.dumps({"accounts": accounts, "failed": failed},
                                                   ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n수집 완료: 계정 {len(accounts)}개 · 게시물 {len(all_posts)}개 · 실패 {len(failed)}개")
    if not all_posts:
        sys.exit("수집된 게시물이 없습니다.")


if __name__ == "__main__":
    main()
