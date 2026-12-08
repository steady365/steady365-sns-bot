"""잘된 레퍼런스 게시물의 실제 화면(이미지·캐러셀 장·릴스 프레임)을 내려받는다 — 디자인·구성 분석용.

다른 계정의 이미지라 저장소에는 올리지 않고(.gitignore), GitHub Actions 아티팩트로만 잠깐 보관한다.
  python research/fetch_visuals.py          → research/visuals/{형식}/{분야}_{순위}_{계정}/...
"""
import json
import os
import subprocess
import time
from collections import defaultdict
from pathlib import Path

import requests

HERE = Path(__file__).parent
OUT = HERE / "visuals"
GRAPH = f"https://graph.facebook.com/{os.environ.get('GRAPH_API_VERSION', 'v23.0')}"
FIELDS = "id,media_type,media_product_type,media_url,thumbnail_url,permalink,children{media_type,media_url,thumbnail_url}"
FMT = {"릴스(영상)": "reel", "캐러셀(여러 장)": "carousel", "단일 이미지": "image"}
PER = int(os.environ.get("PER_CELL", "6"))  # 분야 × 형식마다 몇 개


def pick(refs: list[dict]) -> list[dict]:
    cells = defaultdict(list)
    for r in refs:
        if r["like_count"] >= 800:
            cells[(r["group"], r["format"])].append(r)
    out = []
    for (g, f), rs in cells.items():
        # 계정 평균 대비 배수 + 절대 좋아요를 함께 보고, 한 계정이 독식하지 않게 계정당 2개까지
        rs.sort(key=lambda r: -(min(r["x_median"], 300) * 0.5 + r["like_count"] / 2000))
        seen = defaultdict(int)
        for r in rs:
            if seen[r["username"]] < 2:
                out.append(r)
                seen[r["username"]] += 1
            if sum(seen.values()) >= PER:
                break
    return out


def fetch_media(username: str, want: set[str]) -> dict:
    uid, token = os.environ["IG_USER_ID"], os.environ["IG_ACCESS_TOKEN"]
    found, after = {}, None
    for _ in range(4):
        media = f"media.limit(50){'.after(' + after + ')' if after else ''}{{{FIELDS}}}"
        d = requests.get(f"{GRAPH}/{uid}", params={"fields": f"business_discovery.username({username}){{{media}}}",
                                                    "access_token": token}, timeout=60).json()
        if "error" in d:
            if "request limit" in d["error"].get("message", ""):
                print("요청 한도 — 15분 대기"); time.sleep(900); continue
            raise RuntimeError(d["error"].get("message"))
        page = d["business_discovery"].get("media", {})
        for m in page.get("data", []):
            if m["id"] in want:
                found[m["id"]] = m
        after = page.get("paging", {}).get("cursors", {}).get("after")
        if want <= set(found) or not after:
            break
    return found


def save(url: str, path: Path) -> bool:
    try:
        r = requests.get(url, timeout=60)
        if r.ok and r.content:
            path.write_bytes(r.content)
            return True
    except requests.RequestException:
        pass
    return False


def main():
    refs = json.loads((HERE / "references.json").read_text(encoding="utf-8"))
    chosen = pick(refs)
    by_user = defaultdict(set)
    for r in chosen:
        by_user[r["username"]].add(r["id"])
    media = {}
    for u, ids in by_user.items():
        try:
            media.update(fetch_media(u, ids))
        except RuntimeError as e:
            print(f"@{u}: {e}")
    index = []
    rank = defaultdict(int)
    for r in chosen:
        m = media.get(r["id"])
        if not m:
            continue
        rank[(r["group"], r["format"])] += 1
        d = OUT / FMT.get(r["format"], "etc") / f"{r['group']}_{rank[(r['group'], r['format'])]}_{r['username']}"
        d.mkdir(parents=True, exist_ok=True)
        files = []
        if m["media_type"] == "VIDEO":
            if m.get("thumbnail_url") and save(m["thumbnail_url"], d / "cover.jpg"):
                files.append("cover.jpg")
            if m.get("media_url") and save(m["media_url"], d / "video.mp4"):
                # 구성 분석용 프레임: 0.5초 간격 처음 6초 + 이후 2초 간격
                subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(d / "video.mp4"), "-vf",
                                "select='lt(t,6)*not(mod(n,15))+gte(t,6)*not(mod(n,60))',scale=360:-1,tile=8x3",
                                "-vsync", "vfr", "-frames:v", "1", str(d / "frames.jpg")], check=False)
                subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                str(d / "video.mp4")], check=False, stdout=open(d / "duration.txt", "w"))
                (d / "video.mp4").unlink()
                files.append("frames.jpg")
        elif m["media_type"] == "CAROUSEL_ALBUM":
            for i, ch in enumerate(m.get("children", {}).get("data", [])[:10], 1):
                u = ch.get("media_url") if ch.get("media_type") == "IMAGE" else ch.get("thumbnail_url")
                if u and save(u, d / f"{i:02d}.jpg"):
                    files.append(f"{i:02d}.jpg")
        elif m.get("media_url") and save(m["media_url"], d / "01.jpg"):
            files.append("01.jpg")
        meta = {k: r.get(k) for k in ("username", "group", "format", "grade", "like_count", "comments_count",
                                      "x_median", "followers", "permalink")}
        meta["caption"] = (r.get("caption") or "")[:600]
        meta["files"] = files
        (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
        index.append({**meta, "dir": str(d.relative_to(OUT))})
    (OUT / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"화면 수집: {len(index)}개 게시물")


if __name__ == "__main__":
    main()
