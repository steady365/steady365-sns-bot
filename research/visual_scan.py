"""잘된 게시물을 '화면'으로 한 개씩 분류해, 우리가 따라 할 레퍼런스 목록(research/visual_refs.json)을 만든다.

- 릴스: 레퍼런스 릴스 상위 + 해시태그 인기 영상 → 영상에서 장면 8개를 뽑아 한 장으로
- 피드: 레퍼런스 캐러셀·단일 이미지 상위 + 해시태그 인기 피드(우리 목록에 없는 계정 포함) → 앞 4장을 한 장으로
- Claude가 화면을 보고: 사람이 나오는지, AI·애니·텍스트 영상인지, 화면 구성·장면 순서, 우리가 자동으로 따라 할 수 있는지
이미지는 저장소에 올리지 않는다(아티팩트로만). visual_refs.json에는 링크와 글 설명만 남긴다.
  python research/visual_scan.py
"""
import base64
import io
import json
import os
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

import anthropic
import requests
from PIL import Image

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from fetch_visuals import fetch_media, save  # noqa: E402
from hashtags import get as hget  # noqa: E402

OUT = HERE / "visual_refs.json"
SHEETS = HERE / "visuals" / "scan"
MODEL = "claude-opus-5-5"
N_REELS = int(os.environ.get("N_REELS", "140"))
N_FEED = int(os.environ.get("N_FEED", "70"))
N_TAG_FEED = int(os.environ.get("N_TAG_FEED", "60"))
# 사람 없이 만든 영상이 잘 걸릴 만한 해시태그 (주 30개 제한 안에서 기존 16개 + 이것)
REEL_TAGS = {"영어": ["영어쇼츠", "영어애니"], "일본어": ["일본어쇼츠"], "중국어": ["중국어쇼츠"]}
FMT_KEY = {"릴스(영상)": "reel", "캐러셀(여러 장)": "carousel", "단일 이미지": "image",
           "VIDEO": "reel", "CAROUSEL_ALBUM": "carousel", "IMAGE": "image"}

ITEM = {"type": "object", "additionalProperties": False,
        "required": ["idx", "people", "production", "ai_likely", "layout", "structure", "why_it_works", "automatable", "borrow"],
        "properties": {
            "idx": {"type": "integer"},
            "people": {"type": "string", "enum": ["없음", "손·몸 일부", "목소리만", "얼굴 나옴"]},
            "production": {"type": "string", "enum": ["AI 생성 이미지·영상", "애니메이션·일러스트", "밈·짤 편집", "텍스트·모션그래픽",
                                                      "실사 풍경·사물", "화면 녹화", "드라마·영화 장면", "사람 출연"]},
            "ai_likely": {"type": "boolean", "description": "AI로 만든 이미지·영상·목소리로 보이면 true"},
            "layout": {"type": "string", "description": "화면 배치 한두 문장 (제목 위치, 글씨 크기·색, 배경)"},
            "structure": {"type": "string", "description": "장(장면) 순서. 예: '상황 질문 → 오답 → 정답 공개 → 예문'"},
            "why_it_works": {"type": "string", "description": "잘된 이유로 보이는 것 한 문장"},
            "automatable": {"type": "string", "enum": ["바로 가능", "소재 있으면 가능", "어려움"],
                            "description": "사진·글씨·TTS·캐릭터 일러스트만으로 자동 제작 가능한지"},
            "borrow": {"type": "string", "description": "스티디365가 가져올 구조 한 문장 (문구 복사 금지)"}}}
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["items"],
          "properties": {"items": {"type": "array", "items": ITEM}}}


def score(r):
    return min(r.get("x_median") or 1, 50) * 0.6 + (r.get("like_count") or 0) / 3000


EXTRA = os.environ.get("EXTRA") == "1"


def pick_extra() -> list[dict]:
    refs = json.loads((HERE / "references.json").read_text(encoding="utf-8"))
    done = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else []
    seen = {x["id"] for x in done}
    face = defaultdict(list)
    for x in done:
        if x["format"] == "reel":
            face[x["username"]].append(x["people"] == "얼굴 나옴")
    face_only = {u for u, v in face.items() if len(v) >= 2 and all(v)}
    rs = sorted([r for r in refs if r["format"] == "릴스(영상)" and r["id"] not in seen and r["username"] not in face_only
                 and r["like_count"] >= 150], key=score, reverse=True)
    print(f"2차: 얼굴만 나오는 계정 {len(face_only)}개 제외 → 새로 볼 릴스 후보 {len(rs)}개")
    return [{**r, "fmt": "reel", "source": "account"} for r in rs[:N_REELS]]


USERS = [u.strip() for u in os.environ.get("USERS", "").split(",") if u.strip()]  # "계정:그룹,계정:그룹"


def pick_users() -> list[dict]:
    """지정한 계정(우리 목록 밖, 예: 사람 없이 AI로 만드는 계정)의 최근 게시물 중 잘된 릴스."""
    import requests as rq
    from fetch_visuals import GRAPH
    uid, token = os.environ["IG_USER_ID"], os.environ["IG_ACCESS_TOKEN"]
    f = "id,media_type,media_url,thumbnail_url,permalink,like_count,comments_count,caption,timestamp,children{media_type,media_url}"
    out = []
    for spec in USERS:
        u, _, g = spec.partition(":")
        d = rq.get(f"{GRAPH}/{uid}", params={"fields": f"business_discovery.username({u}){{media.limit(50){{{f}}}}}",
                                            "access_token": token}, timeout=60).json()
        if "error" in d:
            print(f"@{u}: {d['error'].get('message')}"); continue
        ms = d["business_discovery"].get("media", {}).get("data", [])
        likes = sorted(m.get("like_count") or 0 for m in ms) or [1]
        med = max(likes[len(likes) // 2], 1)
        vids = sorted([m for m in ms if m.get("media_type") == "VIDEO"], key=lambda m: -(m.get("like_count") or 0))[:8]
        feed = sorted([m for m in ms if m.get("media_type") != "VIDEO"], key=lambda m: -(m.get("like_count") or 0))[:3]
        for m in vids + feed:
            out.append({**m, "username": u, "group": g or "영어", "fmt": FMT_KEY.get(m["media_type"], "image"), "source": "account",
                        "x_median": round((m.get("like_count") or 0) / med, 1), "caption": m.get("caption") or ""})
        print(f"@{u}: 릴스 {len(vids)} · 피드 {len(feed)}")
        time.sleep(2)
    return out


def pick_refs() -> list[dict]:
    if USERS:
        return pick_users()
    if EXTRA:
        return pick_extra()
    refs = json.loads((HERE / "references.json").read_text(encoding="utf-8"))
    out = []
    for fmt, n in (("릴스(영상)", N_REELS), ("캐러셀(여러 장)", N_FEED * 4 // 5), ("단일 이미지", N_FEED // 5)):
        rs = sorted([r for r in refs if r["format"] == fmt and r["like_count"] >= 300], key=score, reverse=True)
        per = defaultdict(int)
        for r in rs:  # 한 계정이 다 차지하지 않게 계정당 6개까지
            if per[r["username"]] < 6:
                out.append({**r, "fmt": FMT_KEY[fmt], "source": "account"})
                per[r["username"]] += 1
            if sum(per.values()) >= n:
                break
    return out


def tag_posts(uid: str) -> list[dict]:
    """해시태그 인기 게시물(우리 목록에 없는 계정 포함): 피드 상위 + 영상 해시태그."""
    ids_path = HERE / "data" / "hashtag_ids.json"
    ids = json.loads(ids_path.read_text(encoding="utf-8")) if ids_path.exists() else {}
    cfg = json.loads((HERE / "hashtags.json").read_text(encoding="utf-8"))
    tags = [(t, g) for g, ts in cfg.items() if not g.startswith("_") for t in ts]
    tags += [(t, g) for g, ts in REEL_TAGS.items() for t in ts]
    fields = "id,media_type,media_url,permalink,like_count,comments_count,caption,children{media_type,media_url}"
    feed, reels = [], []
    for t, g in tags:
        try:
            if t not in ids:
                ids[t] = hget("ig_hashtag_search", user_id=uid, q=t)["data"][0]["id"]
            got = hget(f"{ids[t]}/top_media", user_id=uid, fields=fields, limit=50).get("data", [])
            got += [m for m in hget(f"{ids[t]}/recent_media", user_id=uid, fields=fields, limit=50).get("data", [])
                    if m.get("media_type") == "VIDEO" and (m.get("like_count") or 0) >= 100]
            for m in got:
                p = {**m, "group": g, "username": f"#{t}", "fmt": FMT_KEY.get(m["media_type"], "image"),
                     "source": "hashtag", "x_median": None, "caption": m.get("caption") or ""}
                (reels if p["fmt"] == "reel" else feed).append(p)
        except (RuntimeError, KeyError, IndexError) as ex:
            print(f"#{t}: {ex}")
        time.sleep(1)
    ids_path.write_text(json.dumps(ids, ensure_ascii=False, indent=1), encoding="utf-8")
    seen, uniq = set(), []
    for p in sorted(feed, key=lambda p: -(p.get("like_count") or 0)):
        if p["id"] not in seen:
            seen.add(p["id"]); uniq.append(p)
    print(f"해시태그: 피드 {len(uniq)}개, 영상 {len(reels)}개")
    seen, vids = set(), []
    for p in sorted(reels, key=lambda p: -(p.get("like_count") or 0)):
        if p["id"] not in seen:
            seen.add(p["id"]); vids.append(p)
    return (uniq[:N_TAG_FEED] if not EXTRA else []) + vids[:60]


def sheet_reel(url: str, d: Path) -> Path | None:
    v = d / "v.mp4"
    if not save(url, v):
        return None
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(v)],
                               capture_output=True, text=True).stdout.strip() or 0)
    if dur <= 0:
        return None
    out = d / "sheet.jpg"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(v), "-vf",
                    f"fps={8 / dur:.4f},scale=270:-2,tile=8x1", "-frames:v", "1", str(out)], check=False)
    (d / "duration.txt").write_text(f"{dur:.1f}")
    v.unlink()
    return out if out.exists() else None


def sheet_feed(m: dict, d: Path) -> Path | None:
    urls = []
    if m.get("media_type") == "CAROUSEL_ALBUM":
        for ch in m.get("children", {}).get("data", [])[:4]:
            urls.append(ch.get("media_url") if ch.get("media_type") == "IMAGE" else ch.get("thumbnail_url"))
    else:
        urls.append(m.get("media_url") or m.get("thumbnail_url"))
    ims = []
    for i, u in enumerate([u for u in urls if u]):
        p = d / f"{i}.jpg"
        if save(u, p):
            im = Image.open(p).convert("RGB"); im.thumbnail((400, 500)); ims.append(im)
    if not ims:
        return None
    s = Image.new("RGB", (sum(i.width for i in ims) + 6 * len(ims), max(i.height for i in ims)), "white")
    x = 0
    for im in ims:
        s.paste(im, (x, 0)); x += im.width + 6
    out = d / "sheet.jpg"
    s.save(out, quality=80)
    return out


def b64(p: Path) -> dict:
    im = Image.open(p).convert("RGB"); im.thumbnail((1600, 1600))
    buf = io.BytesIO(); im.save(buf, "JPEG", quality=78)
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(buf.getvalue()).decode()}}


def classify(batch: list[dict]) -> list[dict]:
    content = []
    for i, p in enumerate(batch):
        kind = "릴스 — 시간순 장면 8개" if p["fmt"] == "reel" else ("캐러셀 앞 4장" if p["fmt"] == "carousel" else "단일 이미지")
        content.append({"type": "text", "text": f"[idx {i}] {kind} · {p['group']} · {p['username']} · 좋아요 {p.get('like_count') or 0:,}"
                                                f"{' · 길이 ' + p['duration'] + '초' if p.get('duration') else ''} · 캡션: {(p.get('caption') or '')[:100]}"})
        content.append(b64(p["sheet"]))
    content.append({"type": "text", "text":
        "각 게시물을 화면에 보이는 것만 근거로 분류하세요. 스티디365는 카톡으로 매일 외국어 표현을 보내는 서비스이고, "
        "사람이 출연하지 않는 콘텐츠를 사진·글씨·음성합성·캐릭터 일러스트(초록 마스코트)로 자동 제작합니다. "
        "automatable은 그 재료만으로 비슷한 구성을 만들 수 있는지로 판단하세요(AI 이미지 생성이 꼭 필요하면 '소재 있으면 가능')."})
    client = anthropic.Anthropic()
    with client.beta.messages.stream(
        model=MODEL, max_tokens=24000, betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        thinking={"type": "adaptive"}, output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
        system="당신은 인스타그램 교육 콘텐츠의 아트 디렉터입니다. 보이는 것만 근거로 짧게 씁니다.",
        messages=[{"role": "user", "content": content}],
    ) as stream:
        resp = stream.get_final_message()
    if resp.stop_reason in ("refusal", "max_tokens"):
        print(f"분류 실패: {resp.stop_reason}")
        return []
    return json.loads(next(b.text for b in resp.content if b.type == "text"))["items"]


def main():
    uid = os.environ["IG_USER_ID"]
    posts = pick_refs()
    by_user = defaultdict(set)
    for p in posts:
        by_user[p["username"]].add(p["id"])
    media = {}
    for u, ids in ({} if USERS else by_user).items():
        try:
            media.update(fetch_media(u, ids))
        except RuntimeError as ex:
            print(f"@{u}: {ex}")
    for p in posts:
        p.update({k: v for k, v in media.get(p["id"], {}).items() if k in ("media_url", "thumbnail_url", "children", "media_type")})
    if not USERS:
        posts += tag_posts(uid)
    ready = []
    for p in posts:
        d = SHEETS / p["fmt"] / p["id"]
        d.mkdir(parents=True, exist_ok=True)
        if p["fmt"] == "reel":
            s = sheet_reel(p["media_url"], d) if p.get("media_url") else None
            if s:
                p["duration"] = (d / "duration.txt").read_text()
        else:
            s = sheet_feed(p, d) if (p.get("media_url") or p.get("children") or p.get("thumbnail_url")) else None
        if s:
            p["sheet"] = s
            ready.append(p)
    print(f"화면 준비: {len(ready)}개 (릴스 {sum(p['fmt'] == 'reel' for p in ready)})")
    out = []
    for i in range(0, len(ready), 10):
        batch = ready[i:i + 10]
        for it in classify(batch):
            if 0 <= it["idx"] < len(batch):
                p = batch[it.pop("idx")]
                out.append({"id": p["id"], "username": p["username"], "group": p["group"], "format": p["fmt"],
                            "source": p["source"], "like_count": p.get("like_count"), "x_median": p.get("x_median"),
                            "permalink": p["permalink"], "duration": p.get("duration"),
                            "caption": (p.get("caption") or "")[:200], "sheet": str(p["sheet"].relative_to(HERE / "visuals")), **it})
        print(f"분류 {min(i + 10, len(ready))}/{len(ready)}")
    if (EXTRA or USERS) and OUT.exists():
        old = json.loads(OUT.read_text(encoding="utf-8"))
        ids = {x["id"] for x in out}
        out = [x for x in old if x["id"] not in ids] + out
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    (HERE / "visuals" / "scan" / "index.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    fl = [x for x in out if x["format"] == "reel" and x["people"] in ("없음", "손·몸 일부", "목소리만")]
    print(f"완료: {len(out)}개 · 사람 얼굴 없는 릴스 {len(fl)}개 · AI로 보이는 것 {sum(x['ai_likely'] for x in out)}개")


if __name__ == "__main__":
    main()
