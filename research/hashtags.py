"""해시태그 인기 게시물 수집 (Instagram Graph API · Hashtag Search).

Meta 앱에 'Instagram Public Content Access' 기능이 있어야 동작한다.
- 개발 모드: 앱 역할이 있는 우리 계정으로 테스트 호출 가능 (심사 신청 전 필수 기록)
- 심사 승인 후: 정식으로 매주 자동 수집
Meta 제한: 계정당 7일 동안 서로 다른 해시태그 30개까지만 검색 가능 → hashtags.json은 30개 이하로 유지.

결과: research/data/hashtag_posts.json  (해시태그별 인기 게시물: 좋아요·댓글·링크·캡션)
  python research/hashtags.py
"""
import json
import os
import time
from pathlib import Path

import requests

HERE = Path(__file__).parent
DATA = HERE / "data"
GRAPH = f"https://graph.facebook.com/{os.environ.get('GRAPH_API_VERSION', 'v23.0')}"
FIELDS = "id,caption,like_count,comments_count,media_type,permalink,timestamp"


def get(path: str, **params) -> dict:
    params["access_token"] = os.environ["IG_ACCESS_TOKEN"]
    d = requests.get(f"{GRAPH}/{path}", params=params, timeout=60).json()
    if "error" in d:
        raise RuntimeError(d["error"].get("message", str(d["error"])))
    return d


def main():
    uid = os.environ["IG_USER_ID"]
    cfg = json.loads((HERE / "hashtags.json").read_text(encoding="utf-8"))
    tags = [t for group, ts in cfg.items() if not group.startswith("_") for t in ts]
    group_of = {t: g for g, ts in cfg.items() if not g.startswith("_") for t in ts}
    ids_path = DATA / "hashtag_ids.json"   # 같은 해시태그를 다시 검색하지 않도록 ID 저장(7일 30개 제한 절약)
    ids = json.loads(ids_path.read_text(encoding="utf-8")) if ids_path.exists() else {}
    out_path = DATA / "hashtag_posts.json"
    out = json.loads(out_path.read_text(encoding="utf-8")) if out_path.exists() else {}

    ok, fail = 0, []
    for tag in tags[:30]:
        try:
            if tag not in ids:
                found = get("ig_hashtag_search", user_id=uid, q=tag).get("data", [])
                if not found:
                    raise RuntimeError("해시태그를 찾을 수 없음")
                ids[tag] = found[0]["id"]
            top = get(f"{ids[tag]}/top_media", user_id=uid, fields=FIELDS, limit=50).get("data", [])
            out[tag] = {"group": group_of[tag], "collected_at": time.strftime("%Y-%m-%d"),
                        "posts": sorted(top, key=lambda p: -(p.get("like_count") or 0))}
            ok += 1
            print(f"#{tag}: 인기 게시물 {len(top)}개")
        except RuntimeError as e:
            fail.append(tag)
            print(f"#{tag}: 실패 — {e}")
            if "permission" in str(e).lower() or "(#10)" in str(e):
                print("→ 앱에 Instagram Public Content Access 권한이 아직 없어요. 나머지는 건너뜁니다.")
                break
        time.sleep(2)

    DATA.mkdir(parents=True, exist_ok=True)
    ids_path.write_text(json.dumps(ids, ensure_ascii=False, indent=1), encoding="utf-8")
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"해시태그 수집 완료: 성공 {ok}개 · 실패 {len(fail)}개 {fail if fail else ''}")


if __name__ == "__main__":
    main()
