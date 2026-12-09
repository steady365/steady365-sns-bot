"""브랜드 밈 모니터링: 브랜드·기관 계정들이 지금 따라 하는 밈 '형식'을 찾고, 스티디365 버전 초안을 여러 개.

trends.py가 매일 부름 (기록 파일의 brand_memes / our_drafts).
  python brand_memes.py 2026-12-09-1805.json   # 이미 만든 기록에 덧붙이기
"""
import json
import sys
from datetime import date
from pathlib import Path

import anthropic

ROOT = Path(__file__).parent
OUT = ROOT / "posts" / "trends"
MODEL = "claude-opus-5-5"
ABOUT = ("스티디365: 한국인 대상 외국어(영어·일본어·중국어) 학습 + 오늘의 경제·AI 뉴스 인스타그램/쓰레드 계정. "
         "캐릭터는 초록 거북이(꾸준함, 매일 조금씩)와 토끼(호기심). 말투는 친근하고 가볍게, 하지만 배울 거리 하나는 꼭. "
         "교육 브랜드라 비하·혐오·정치·선정·특정인 조롱은 금지.")


def _final(client, **kw):
    for n in range(3):
        try:
            with client.messages.stream(**kw) as s:
                return s.get_final_message()
        except (anthropic.APIConnectionError, anthropic.InternalServerError) as ex:
            print(f"연결 끊김, 다시 시도 {n + 1}/3: {ex}")
            if n == 2:
                raise


SCHEMA = {"type": "object", "additionalProperties": False, "required": ["formats", "drafts", "lessons"], "properties": {
    "formats": {"type": "array", "description": "지금 브랜드·기관 계정들이 따라 하는 밈 형식 5~10개, 뜨거운 순",
                "items": {"type": "object", "additionalProperties": False,
                          "required": ["name", "origin", "how", "template", "heat", "fresh", "brands", "fit", "caution"],
                          "properties": {
                              "name": {"type": "string", "description": "형식 이름 (예: '어벤져스 출연 고사 입장문')"},
                              "origin": {"type": "string", "description": "어디서 시작됐나 (원래 밈·사건)"},
                              "how": {"type": "string", "description": "브랜드들이 어떻게 하나 (화면·글 구성)"},
                              "template": {"type": "string", "description": "따라 할 수 있는 틀 ([브랜드], [이유] 같은 빈칸 포함)"},
                              "heat": {"type": "integer", "description": "1~5"},
                              "fresh": {"type": "string", "description": "언제부터 / 지금 따라 해도 늦지 않았나"},
                              "brands": {"type": "array", "description": "이미 한 브랜드·기관 (실제로 확인한 것만, 링크 있으면)",
                                         "items": {"type": "object", "additionalProperties": False, "required": ["name", "what", "url", "ig_username", "keywords"],
                                                   "properties": {"name": {"type": "string"}, "what": {"type": "string", "description": "어떻게 했나 한 줄 + 반응(알면)"},
                                                                  "url": {"type": "string", "description": "실제 게시물 링크(instagram.com/p/… 또는 /reel/…, threads.com, youtube.com/shorts, x.com) 우선, 없으면 기사 링크, 모르면 빈 문자열"},
                                                                  "ig_username": {"type": "string", "description": "그 브랜드의 인스타그램 아이디 (확실할 때만, 모르면 빈 문자열)"},
                                                                  "keywords": {"type": "array", "items": {"type": "string"}, "description": "그 게시물 캡션에 있을 법한 단어 2~4개 (예: 어벤져스, 둠스데이, 출연)"}}}},
                              "fit": {"type": "integer", "description": "교육 브랜드 스티디365에 맞는 정도 1~5"},
                              "caution": {"type": "string", "description": "조심할 점 (저작권·초상권·논란 등, 없으면 빈 문자열)"}}}},
    "drafts": {"type": "array", "description": "스티디365 기획안 16~20개: 브랜드 밈 형식 따라 하기 7개 이상(형식마다 1~2개) + 오늘 트렌드로 직접 기획 9개 이상",
               "items": {"type": "object", "additionalProperties": False,
                         "required": ["title", "based_on", "format", "slot", "kind", "concept", "hook", "scenes", "cast", "lesson",
                                      "why_viral", "caption_dir", "hashtags", "threads_dir", "risk", "score"],
                         "properties": {
                             "title": {"type": "string", "description": "기획안 이름 (짧게)"},
                             "based_on": {"type": "string", "enum": ["브랜드 밈", "오늘 트렌드"]},
                             "format": {"type": "string", "description": "브랜드 밈이면 위 formats의 name 그대로, 오늘 트렌드면 [오늘의 트렌드]의 제목 그대로"},
                             "slot": {"type": "string", "enum": ["영어", "일본어", "중국어", "뉴스", "공통"]},
                             "kind": {"type": "string", "enum": ["이미지 1장", "캐러셀", "릴스", "쓰레드 글"]},
                             "concept": {"type": "string", "description": "한 줄 컨셉 (무엇을 어떻게 비틀었나)"},
                             "hook": {"type": "string", "description": "첫 화면 핵심 문구 (짧고 세련되게, 억지 말장난 금지)"},
                             "scenes": {"type": "array", "description": "장면(장·컷) 구성 1~6개",
                                        "items": {"type": "object", "additionalProperties": False, "required": ["no", "visual", "text", "prompt"],
                                                  "properties": {"no": {"type": "integer"},
                                                                 "visual": {"type": "string", "description": "화면에 보이는 것 (한국어, 구체적으로: 장소·구도·캐릭터 표정/포즈·소품)"},
                                                                 "text": {"type": "string", "description": "화면 위 글자 (없으면 빈 문자열)"},
                                                                 "prompt": {"type": "string", "description": "힉스필드 이미지 생성용 영어 프롬프트 (캐릭터 참조 이미지를 함께 넣는다고 가정, 'the green turtle mascot' / 'the white fluffy bunny mascot'으로 지칭, 그림체·조명·구도·비율 포함, 글자는 넣지 말 것)"}}}},
                             "cast": {"type": "string", "enum": ["거북이", "토끼", "거북이+토끼", "캐릭터 없음"]},
                             "lesson": {"type": "string", "description": "슬쩍 넣는 배울 거리 (표현·뜻·읽는 법)"},
                             "why_viral": {"type": "string", "description": "왜 공유·저장될지 (한 줄)"},
                             "caption_dir": {"type": "string", "description": "캡션 방향 (첫 줄 + 흐름, 완성 글 아님)"},
                             "hashtags": {"type": "array", "items": {"type": "string"}},
                             "threads_dir": {"type": "string", "description": "쓰레드로 올릴 때 방향 한 줄"},
                             "risk": {"type": "string", "description": "주의점 (저작권·초상권·사실 확인 등, 없으면 빈 문자열)"},
                             "score": {"type": "integer", "description": "바이럴 가능성 자체 평가 1~5 (냉정하게)"}}}},
    "lessons": {"type": "array", "description": "교육 브랜드가 재밌게 바이럴되는 원칙 4~6개 (오늘 본 사례 근거)", "items": {"type": "string"}},
}}


def run(day: date, trend_items: list[dict]) -> dict:
    client = anthropic.Anthropic()
    tr = "\n".join(f"- {i['title']} ({i['kind']}): {i['what']}" for i in trend_items[:22])
    msgs = [{"role": "user", "content": (
        f"오늘은 {day:%Y년 %m월 %d일}. 한국에서 지금(최근 2~3주) **브랜드·기업·대학·공공기관 SNS 계정들이 너도나도 따라 하는 밈 형식**을 웹에서 찾아 주세요. "
        "예: 고려사이버대학교가 올린 '〈어벤져스: 둠스데이〉 출연하지 않기로 결정했습니다' 공식 입장문 패러디처럼, 하나의 틀을 여러 브랜드가 자기 이야기로 바꿔 올리는 것. "
        "그 밖에 챌린지 형식, 유행 문장 틀, 드라마·예능 장면 패러디, 공지문·사과문 패러디, 밸런스 게임, 'OO 버전' 시리즈 등. "
        "검색 예: '브랜드 밈 마케팅 최근', '기업 SNS 패러디 화제', '공식 계정 밈 따라하기', '대학교 인스타 밈', '브랜드들 줄줄이 동참', "
        "'출연하지 않기로 결정 패러디', '마케팅 밈 트렌드 12월'. 마케팅 뉴스레터(캐릿, 오픈애즈, 아이보스, 마케팅 기사)도 확인하세요. "
        "형식마다: 시작된 밈, 브랜드들이 하는 방식, 따라 할 틀, 이미 한 브랜드(실제로 확인한 것만, 링크), 지금 해도 늦지 않은지.\n"
        "이미 한 브랜드는 실제 게시물 링크(인스타 /p/·/reel/, 쓰레드, 쇼츠)를 최대한 찾고, 인스타 아이디도 적어 주세요. 형식마다 브랜드 2곳 이상이 목표.\n"
        "그다음 교육 브랜드 스티디365 **기획안** 16~20개를 짜 주세요(완성 글이 아니라 기획안: 컨셉·첫 화면 문구·장면 구성·캐릭터 연출·이미지 프롬프트): (가) 브랜드 밈 형식을 우리 식으로 따라 한 것 7개 이상, (나) 브랜드들이 안 해도 [오늘의 트렌드] 중 하나로 우리가 직접 기획한 것 9개 이상. "
        "톤 기준: 촌스러운 말장난·억지 드립·이모지 남발 금지. 토스·배민·29CM·무신사 같은 세련된 브랜드 계정처럼 담백하고 위트 있게, 밈은 원본의 맛을 살리고 우리 이야기는 한 끗만. "
        "그림은 힉스필드로 그려요: 거북이·토끼 캐릭터가 나오는 따뜻한 웹툰풍 장면(사진 합성 아님). "
        "웃기되 배울 거리(영어·일본어·중국어 표현, 경제 용어)를 하나씩 꼭 슬쩍 넣고, 브랜드를 억지로 홍보하지 마세요.\n\n"
        f"{ABOUT}\n\n[오늘의 트렌드]\n{tr}")}]
    tools = [{"type": "web_search_20260209", "name": "web_search", "max_uses": 30},
             {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": 8}]
    for _ in range(6):
        resp = _final(client, model=MODEL, max_tokens=32000, thinking={"type": "adaptive"},
                      output_config={"effort": "medium"}, tools=tools, messages=msgs)
        if resp.stop_reason != "pause_turn":
            break
        msgs = msgs[:1] + [{"role": "assistant", "content": resp.content}]
    notes = "\n".join(b.text for b in resp.content if b.type == "text")
    r2 = _final(client, model=MODEL, max_tokens=32000, thinking={"type": "adaptive"},
                output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
                messages=[{"role": "user", "content": (
                    "아래 조사 메모를 정해진 모양으로 정리하고, 기획안은 메모의 것을 다듬어 16~20개(브랜드 밈 7+, 오늘 트렌드 9+)로 완성해 주세요. 촌스러운 말장난은 빼고 세련되게. "
                    "브랜드 사례·링크는 메모에 있는 것만(지어내지 말 것).\n\n"
                    f"{ABOUT}\n\n[오늘의 트렌드]\n{tr}\n\n[조사 메모]\n{notes}")}])
    out = json.loads(next(b.text for b in r2.content if b.type == "text"))
    for d in out["drafts"]:
        d["score"] = max(1, min(5, d["score"]))
        d["status"] = ""
    for f in out["formats"]:
        f["heat"], f["fit"] = max(1, min(5, f["heat"])), max(1, min(5, f["fit"]))
    out["formats"].sort(key=lambda f: -f["heat"])
    out["notes"] = notes
    print(f"브랜드 밈 형식 {len(out['formats'])}개 · 우리 기획안 {len(out['drafts'])}개: " + ", ".join(f["name"] for f in out["formats"]))
    return out


def find_posts(formats: list[dict], day: date):
    """브랜드 실제 게시물 찾기: 인스타 공식 계정 조회(Business Discovery)로 최근 글 중 캡션이 맞는 것."""
    import os, re
    import requests
    uid, tok = os.environ.get("IG_USER_ID"), os.environ.get("IG_ACCESS_TOKEN")
    G = f"https://graph.facebook.com/{os.environ.get('GRAPH_API_VERSION', 'v23.0')}"
    f = "id,permalink,caption,like_count,comments_count,timestamp,media_type,media_url,thumbnail_url"
    since = (day.toordinal() - 45)
    for fm in formats:
        for b in fm["brands"]:
            b["post"] = None
            u = (b.get("ig_username") or "").lstrip("@").strip()
            m = re.search(r"instagram\.com/(?:[\w.]+/)?(?:p|reel)/([\w-]+)", b.get("url") or "")
            if not (uid and tok and u):
                if m:
                    b["post"] = {"permalink": f"https://www.instagram.com/p/{m.group(1)}/"}
                continue
            try:
                d = requests.get(f"{G}/{uid}", params={"fields": f"business_discovery.username({u}){{username,followers_count,media.limit(30){{{f}}}}}",
                                                      "access_token": tok}, timeout=40).json()
            except requests.RequestException:
                continue
            if "error" in d:
                print(f"  @{u}: 못 읽음 ({d['error'].get('message', '')[:60]})")
                if m:
                    b["post"] = {"permalink": f"https://www.instagram.com/p/{m.group(1)}/"}
                continue
            bd = d["business_discovery"]
            kws = [k for k in (b.get("keywords") or []) + [w for w in re.findall(r"[가-힣A-Za-z]{2,}", fm["name"])][:3] if len(k) >= 2]
            best = None
            for p in bd.get("media", {}).get("data", []):
                if date.fromisoformat(p["timestamp"][:10]).toordinal() < since:
                    continue
                cap = p.get("caption") or ""
                hit = sum(k.lower() in cap.lower() for k in kws)
                if m and m.group(1) in p["permalink"]:
                    hit += 10
                if hit and (not best or hit > best[0]):
                    best = (hit, p)
            if best:
                p = best[1]
                b["post"] = {"permalink": p["permalink"], "likes": p.get("like_count"), "comments": p.get("comments_count"),
                             "caption": (p.get("caption") or "")[:300], "at": p["timestamp"][:10], "type": p.get("media_type"),
                             "img": p.get("thumbnail_url") or p.get("media_url"), "followers": bd.get("followers_count")}
                print(f"  @{u}: 실제 게시물 찾음 ♥{p.get('like_count')} {p['permalink']}")
            elif m:
                b["post"] = {"permalink": f"https://www.instagram.com/p/{m.group(1)}/"}
            else:
                print(f"  @{u}: 최근 글에서 못 찾음 ({', '.join(kws)})")


def preview(url: str) -> dict | None:
    """원본 게시물 미리보기 (로그인 없이 공개된 것): X·유튜브·쓰레드."""
    import re
    import requests
    try:
        m = re.search(r"(?:x|twitter)\.com/\w+/status/(\d+)", url)
        if m:
            d = requests.get("https://cdn.syndication.twimg.com/tweet-result", params={"id": m.group(1), "lang": "ko", "token": "a"},
                             headers={"User-Agent": "Mozilla/5.0"}, timeout=15).json()
            img = next((x.get("media_url_https") for x in d.get("mediaDetails", [])), None) or (d.get("video") or {}).get("poster")
            return {"site": "X", "text": d.get("text", "")[:400], "likes": d.get("favorite_count"), "replies": d.get("conversation_count"),
                    "author": "@" + d.get("user", {}).get("screen_name", ""), "img": img, "at": d.get("created_at", "")[:10]}
        m = re.search(r"(?:youtu\.be/|shorts/|[?&]v=)([\w-]{11})", url)
        if m:
            d = requests.get("https://www.youtube.com/oembed", params={"url": f"https://www.youtube.com/watch?v={m.group(1)}", "format": "json"}, timeout=15).json()
            return {"site": "유튜브", "text": d.get("title", ""), "author": d.get("author_name", ""), "img": f"https://i.ytimg.com/vi/{m.group(1)}/hqdefault.jpg",
                    "yt": m.group(1), "short": "shorts" in url}
        if re.search(r"threads\.(?:com|net)/@[\w.]+/post/", url):
            from threads_refs import read_post
            p = read_post(url)
            if p:
                return {"site": "쓰레드", "text": p["text"][:400], "likes": p["likes"], "replies": p["replies"], "author": "@" + p["username"],
                        "img": (p["images"] or [None])[0], "at": p["when"]}
    except Exception as ex:  # noqa: BLE001
        print(f"  미리보기 실패 {url}: {ex}")
    return None


def attach(data: dict, day: date) -> dict:
    try:
        bm = run(day, data["items"])
        find_posts(bm["formats"], day)
        for f in bm["formats"]:
            for b in f["brands"]:
                if b.get("post") and b["post"].get("img"):
                    b["preview"] = {"site": "인스타", "text": b["post"].get("caption", ""), "likes": b["post"].get("likes"),
                                    "replies": b["post"].get("comments"), "author": b["name"], "img": b["post"]["img"], "at": b["post"].get("at")}
                elif b.get("url"):
                    b["preview"] = preview(b["url"])
        data["brand_memes"] = {k: bm[k] for k in ("formats", "lessons", "notes")}
        data["our_drafts"] = bm["drafts"]
    except Exception as ex:  # noqa: BLE001 — 트렌드 본체는 살림
        print(f"브랜드 밈 실패: {ex}")
    return data


def request(name: str, idx: int, note: str = ""):
    """대시보드 '만들기 요청' 버튼: 기획안에 요청 표시 + 만들기 대기열(make_queue.json)에 넣기 → 채팅에서 힉스필드로 생성."""
    from datetime import datetime, timezone, timedelta
    f = OUT / name
    d = json.loads(f.read_text(encoding="utf-8"))
    pl = d["our_drafts"][idx]
    at = datetime.now(timezone(timedelta(hours=9))).strftime("%Y-%m-%d %H:%M")
    pl["status"], pl["requested"], pl["req_note"] = "요청됨", at, note
    f.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    q = OUT / "make_queue.json"
    ql = json.loads(q.read_text(encoding="utf-8")) if q.exists() else []
    ql = [x for x in ql if not (x["file"] == name and x["idx"] == idx)]
    ql.append({"file": name, "idx": idx, "title": pl["title"], "kind": pl["kind"], "at": at, "note": note, "done": False})
    q.write_text(json.dumps(ql, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"만들기 요청: {pl['title']}")


if __name__ == "__main__":
    if sys.argv[1] == "request":
        request(sys.argv[2], int(sys.argv[3]), __import__("os").environ.get("NOTE", ""))
        sys.exit()
    f = OUT / sys.argv[1]
    d = json.loads(f.read_text(encoding="utf-8"))
    attach(d, date.fromisoformat(d["date"]))
    f.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
