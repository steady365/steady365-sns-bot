"""해시태그 인기 게시물에서 '한국인 대상' 계정을 찾아 경쟁 계정 목록에 넣고, visual_scan이 볼 USERS 목록을 만든다.

  TAGS="재테크,부동산" GROUP=뉴스 MIN_LIKES=1000 python research/find_accounts.py
결과: research/competitors.json 에 새 계정 추가, users.txt 에 "계정:그룹,..." (visual_scan.py USERS 용)
해시태그 검색은 1주일에 30개까지라 꼭 필요한 것만 넣는다.
"""
import json
import os
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

import requests

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from hashtags import get  # noqa: E402


def hangul_ratio(t: str) -> float:
    letters = [c for c in t if c.isalpha()]
    return sum("가" <= c <= "힣" for c in letters) / len(letters) if letters else 0


def username(permalink: str) -> str | None:
    try:
        h = requests.get(permalink.rstrip("/") + "/embed/captioned/", headers={"User-Agent": "Mozilla/5.0"}, timeout=20).text
        m = re.search(r'class="UsernameText">([^<]+)', h)
        return m.group(1) if m else None
    except requests.RequestException:
        return None


def main():
    uid = os.environ["IG_USER_ID"]
    group = os.environ.get("GROUP", "뉴스")
    min_likes = int(os.environ.get("MIN_LIKES", "1000"))
    tags = [t.strip().lstrip("#") for t in os.environ["TAGS"].split(",") if t.strip()]
    comp = json.loads((HERE / "competitors.json").read_text(encoding="utf-8"))
    have = {u for v in comp.values() if isinstance(v, list) for u in v}
    found = defaultdict(lambda: {"likes": 0, "posts": 0})
    for tag in tags:
        try:
            hid = get("ig_hashtag_search", user_id=uid, q=tag)["data"][0]["id"]
            ms = get(f"{hid}/top_media", user_id=uid, fields="like_count,caption,permalink", limit=50).get("data", [])
        except Exception as ex:  # noqa: BLE001
            print(f"#{tag}: {ex}"); continue
        n = 0
        for m in ms:
            if (m.get("like_count") or 0) < min_likes or hangul_ratio(m.get("caption") or "") < 0.35:
                continue
            u = username(m["permalink"])
            time.sleep(0.7)
            if not u:
                continue
            found[u]["likes"] = max(found[u]["likes"], m["like_count"]); found[u]["posts"] += 1; n += 1
        print(f"#{tag}: 좋아요 {min_likes}+ 한국어 게시물 {n}개")
    new = [u for u in sorted(found, key=lambda u: -found[u]["likes"]) if u not in have]
    for u in sorted(found, key=lambda u: -found[u]["likes"]):
        print(f"  @{u} 최고 좋아요 {found[u]['likes']:,} · {found[u]['posts']}개{'' if u in new else ' (이미 있음)'}")
    comp.setdefault(group, []).extend(new)
    (HERE / "competitors.json").write_text(json.dumps(comp, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    Path("users.txt").write_text(",".join(f"{u}:{group}" for u in new), encoding="utf-8")
    print(f"새 계정 {len(new)}개")


if __name__ == "__main__":
    main()
