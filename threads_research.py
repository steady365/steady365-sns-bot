"""쓰레드 분석: 지금 쓰레드에서 잘 터지는 글의 패턴을 찾고, 오늘 우리가 올릴 쓰레드 글 초안까지.

  python threads_research.py [YYYY-MM-DD]
근거
 1) 쓰레드 공식 검색(인기순) — 우리 분야 키워드의 인기 글 (권한이 없으면 건너뜀)
 2) 우리 계정 글 성적 — 조회·좋아요·답글·리포스트 (권한이 없으면 건너뜀)
 3) Claude 웹 검색 — 쓰레드 인기 글·운영 팁 기사
결과: posts/threads/YYYY-MM-DD-HHMM.json (기록은 전부 남김), posts/threads/index.json
"""
import json
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import anthropic
import requests


def _final(client, **kw):
    """스트리밍 호출 — 연결이 끊기면 3번까지 다시."""
    for n in range(3):
        try:
            with client.messages.stream(**kw) as s:
                return s.get_final_message()
        except (anthropic.APIConnectionError, anthropic.InternalServerError) as ex:
            print(f"연결 끊김, 다시 시도 {n + 1}/3: {ex}")
            if n == 2:
                raise

ROOT = Path(__file__).parent
OUT = ROOT / "posts" / "threads"
MODEL = "claude-opus-5-5"
KST = timezone(timedelta(hours=9))
G = "https://graph.threads.net/v1.0"
KEYWORDS = ["영어공부", "영어표현", "일본어", "중국어", "재테크", "경제", "AI", "직장인", "자기계발", "공부자극"]

ABOUT = ("스티디365는 한국인 대상 외국어(영어·일본어·중국어) 학습 + 오늘의 경제·AI 뉴스 계정이에요. "
         "캐릭터는 거북이(꾸준함)와 토끼(호기심). 쓰레드 글은 500자 이하.")


def _get(path: str, **params) -> dict:
    tok = os.environ.get("THREADS_ACCESS_TOKEN")
    if not tok:
        return {"error": {"message": "THREADS_ACCESS_TOKEN 없음"}}
    try:
        return requests.get(f"{G}/{path}", params={**params, "access_token": tok}, timeout=30).json()
    except requests.RequestException as ex:
        return {"error": {"message": str(ex)}}


def search_top() -> tuple[list[dict], str]:
    """키워드별 인기 글. 권한(threads_keyword_search)이 없으면 우리 글만 나오거나 오류."""
    me = (_get("me", fields="username") or {}).get("username")
    out, note = [], ""
    for kw in KEYWORDS:
        d = _get("keyword_search", q=kw, search_type="TOP", limit=25,
                 fields="id,text,media_type,permalink,timestamp,username,has_replies,is_quote_post")
        if "error" in d:
            note = f"쓰레드 검색을 쓸 수 없어요: {d['error'].get('message')}"
            break
        for p in d.get("data", []):
            if p.get("username") and p.get("username") != me and p.get("text"):
                out.append({"keyword": kw, "username": p["username"], "text": p["text"][:500], "permalink": p.get("permalink"),
                            "timestamp": p.get("timestamp"), "media_type": p.get("media_type")})
    if not out and not note:
        note = "쓰레드 검색 결과가 우리 글뿐이에요 (검색 권한 심사 전에는 다른 사람 글이 안 나와요)"
    seen, uniq = set(), []
    for p in out:
        if p["permalink"] not in seen:
            seen.add(p["permalink"]); uniq.append(p)
    print(f"쓰레드 인기 글 {len(uniq)}개 {note}")
    return uniq, note


def our_posts() -> tuple[list[dict], str]:
    """우리 계정 최근 글 + 성적."""
    d = _get("me/threads", fields="id,text,permalink,timestamp,media_type", limit=30)
    if "error" in d:
        return [], f"우리 글을 못 읽었어요: {d['error'].get('message')}"
    out = []
    for p in d.get("data", []):
        ins = _get(f"{p['id']}/insights", metric="views,likes,replies,reposts,quotes")
        m = {x["name"]: (x.get("values") or [{}])[0].get("value", x.get("total_value", {}).get("value"))
             for x in ins.get("data", [])} if "error" not in ins else {}
        out.append({"text": (p.get("text") or "")[:300], "permalink": p.get("permalink"), "timestamp": p.get("timestamp"),
                    "media_type": p.get("media_type"), **{k: m.get(k) for k in ("views", "likes", "replies", "reposts", "quotes")}})
    out.sort(key=lambda x: -((x.get("views") or 0) + 30 * ((x.get("likes") or 0) + 2 * (x.get("replies") or 0) + 3 * (x.get("reposts") or 0))))
    print(f"우리 쓰레드 글 {len(out)}개")
    return out, ""


SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["summary", "patterns", "hooks", "avoid", "best_time", "examples", "ideas"],
    "properties": {
        "summary": {"type": "string", "description": "지금 쓰레드에서 잘 터지는 글을 한 줄로"},
        "patterns": {"type": "array", "description": "잘 터지는 글 유형 5~8개",
                     "items": {"type": "object", "additionalProperties": False,
                               "required": ["name", "what", "why", "example", "for_us", "evidence"],
                               "properties": {"name": {"type": "string", "description": "예: '공감 한 줄 + 질문'"},
                                              "what": {"type": "string", "description": "어떻게 생긴 글인지"},
                                              "why": {"type": "string", "description": "왜 터지는지 (답글·리포스트를 부르는 이유)"},
                                              "example": {"type": "string", "description": "실제로 본 글을 짧게 바꿔 쓴 예 (그대로 베끼지 말 것)"},
                                              "for_us": {"type": "string", "description": "스티디365가 쓰는 법 한 줄"},
                                              "evidence": {"type": "string", "description": "근거: 쓰레드 검색 몇 개에서 봤는지 / 우리 글 성적 / 기사"}}}},
        "hooks": {"type": "array", "description": "첫 줄 훅 예시 8~10개 (우리 분야로)", "items": {"type": "string"}},
        "avoid": {"type": "array", "description": "쓰레드에서 안 먹히는 것 3~5개", "items": {"type": "string"}},
        "best_time": {"type": "string", "description": "올리기 좋은 시간대와 근거 (근거가 약하면 그렇다고)"},
        "examples": {"type": "array", "description": "참고할 실제 인기 글 5~10개 (받은 목록이나 웹 검색으로 직접 본 threads.com 글만, 링크 필수, 좋아요·답글 수를 봤으면 why에 적기)",
                     "items": {"type": "object", "additionalProperties": False, "required": ["username", "gist", "why", "url"],
                               "properties": {"username": {"type": "string"}, "gist": {"type": "string", "description": "무슨 글인지 한 줄 요약"},
                                              "why": {"type": "string"}, "url": {"type": "string"}}}},
        "ideas": {"type": "array", "description": "오늘 바로 올릴 우리 쓰레드 글 초안 4개 (영어·일본어·중국어·뉴스 하나씩), 오늘 트렌드를 활용",
                  "items": {"type": "object", "additionalProperties": False, "required": ["slot", "pattern", "text"],
                            "properties": {"slot": {"type": "string", "enum": ["영어", "일본어", "중국어", "뉴스"]},
                                           "pattern": {"type": "string", "description": "위 패턴 중 어떤 것"},
                                           "text": {"type": "string", "description": "그대로 올릴 수 있는 글 (500자 이하)"}}}},
    }}


def analyze(day: date, top: list[dict], mine: list[dict], trend: dict | None) -> dict:
    client = anthropic.Anthropic()
    data = (f"[쓰레드 공식 검색 — 인기순 글 {len(top)}개]\n" + "\n".join(
        f"- ({p['keyword']}) @{p['username']}: {p['text'][:220].replace(chr(10), ' / ')} {p['permalink']}" for p in top[:120])
        + f"\n\n[우리 계정 최근 글 성적 {len(mine)}개 — 조회·좋아요·답글·리포스트]\n" + "\n".join(
        f"- 조회 {p.get('views')} 좋아요 {p.get('likes')} 답글 {p.get('replies')} 리포스트 {p.get('reposts')}: {p['text'][:150].replace(chr(10), ' / ')}" for p in mine[:20])
        + ("\n\n[오늘의 트렌드·밈]\n" + "\n".join(f"- {i['title']}: {i['what']}" for i in trend["items"][:10]) if trend else ""))
    msgs = [{"role": "user", "content": (
        f"오늘은 {day:%Y년 %m월 %d일}. 한국 쓰레드(Threads)에서 지금 잘 터지는(답글·리포스트·좋아요가 많은) 글의 패턴을 분석해 주세요. "
        "아래 데이터를 먼저 보고, 웹 검색으로 실제 쓰레드 인기 글을 직접 찾아 보강하세요: 키워드마다 'site:threads.com 영어공부', 'site:threads.com 일본어', 'site:threads.com 중국어', 'site:threads.com 재테크', 'site:threads.com 직장인'처럼 검색해 공개된 쓰레드 글을 읽고, 좋아요·답글 수가 보이면 적고, 링크(threads.com/@아이디/post/…)를 꼭 남기세요. 운영 팁 기사도 참고하세요. "
        "패턴마다 근거를 적고, 근거 없는 일반론은 쓰지 마세요. 남의 글을 그대로 베끼지 말고 우리 말로 바꿔 쓰세요. "
        "마지막에 오늘 트렌드를 활용한 우리 쓰레드 글 초안 4개(영어·일본어·중국어·뉴스)를 써 주세요.\n\n"
        f"{ABOUT}\n\n{data}")}]
    tools = [{"type": "web_search_20260209", "name": "web_search", "max_uses": 25},
             {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": 6}]
    for _ in range(6):
        resp = _final(client, model=MODEL, max_tokens=32000, thinking={"type": "adaptive"},
                                    output_config={"effort": "medium"}, tools=tools, messages=msgs)
        if resp.stop_reason != "pause_turn":
            break
        msgs = msgs[:1] + [{"role": "assistant", "content": resp.content}]
    notes = "\n".join(b.text for b in resp.content if b.type == "text")
    r2 = _final(client, model=MODEL, max_tokens=16000, thinking={"type": "adaptive"},
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": f"아래 분석 메모를 정해진 모양으로 정리해 주세요. 메모와 데이터에 없는 사실·링크는 지어내지 마세요.\n\n{ABOUT}\n\n[분석 메모]\n{notes}\n\n{data}"}],)
    if r2.stop_reason in ("refusal", "max_tokens"):
        raise RuntimeError(f"정리 실패: {r2.stop_reason}")
    out = json.loads(next(b.text for b in r2.content if b.type == "text"))
    out["notes"] = notes
    for i in out["ideas"]:
        i["text"] = i["text"][:500]
    return out


def latest_trend() -> dict | None:
    fs = sorted((ROOT / "posts" / "trends").glob("20*.json"))
    return json.loads(fs[-1].read_text(encoding="utf-8")) if fs else None


def rebuild_index():
    out = []
    for p in sorted(OUT.glob("20*.json"), reverse=True):
        d = json.loads(p.read_text(encoding="utf-8"))
        out.append({"file": p.name, "date": d["date"], "at": d.get("at", ""), "summary": d.get("summary", "")})
    (OUT / "index.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


def main():
    day = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1] else datetime.now(KST).date()
    top, n1 = search_top()
    mine, n2 = our_posts()
    data = analyze(day, top, mine, latest_trend())
    now = datetime.now(KST)
    data.update(date=day.isoformat(), at=now.strftime("%m-%d %H:%M"),
                sources={"threads_search": len(top), "our_posts": len(mine), "notes": [n for n in (n1, n2) if n]},
                our_posts=mine[:10], search_sample=top[:30])
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{day}-{now:%H%M}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    rebuild_index()
    print(f"쓰레드 분석: 패턴 {len(data['patterns'])}개 · 예시 {len(data['examples'])}개 · 초안 {len(data['ideas'])}개")


if __name__ == "__main__":
    main()
