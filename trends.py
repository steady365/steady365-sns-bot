"""오늘의 트렌드·밈: 지금 한국 SNS에서 뜨는 밈·유행어·챌린지를 웹에서 찾아, 스티디365가 바이럴에 쓸 아이디어까지 붙인다.

  python trends.py [YYYY-MM-DD]
결과: posts/trends/YYYY-MM-DD.json, posts/trends/index.json (날짜 목록)
1단계 Claude + 웹 검색으로 조사 → 2단계 정해진 모양(JSON)으로 정리.
"""
import json
import html
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import os
import re
import xml.etree.ElementTree as ET

import anthropic
import requests

ROOT = Path(__file__).parent
OUT = ROOT / "posts" / "trends"
MODEL = "claude-opus-5-5"
KST = timezone(timedelta(hours=9))

# 출처 믿을 만한 정도: 언론사 > 트렌드·마케팅 매체 > 커뮤니티 > 개인 블로그·자동 생성 페이지
PRESS = ("seoul.co.kr", "asiae.co.kr", "hankyung.com", "heraldcorp.com", "ytn.co.kr", "khan.co.kr", "mt.co.kr", "wowtv.co.kr",
         "chosun.com", "joongang.co.kr", "joins.com", "koreajoongangdaily", "donga.com", "hani.co.kr", "mk.co.kr", "sedaily.com",
         "edaily.co.kr", "yna.co.kr", "yonhapnews", "news1.kr", "newsis.com", "kbs.co.kr", "mbc.co.kr", "imbc.com", "sbs.co.kr",
         "jtbc.co.kr", "etnews.com", "zdnet.co.kr", "ddaily.co.kr", "bloter.net", "hankookilbo.com", "segye.com", "kmib.co.kr",
         "munhwa.com", "fnnews.com", "biz.chosun.com", "inews24.com", "dt.co.kr", "nocutnews.co.kr", "ohmynews.com", "sportsseoul.com",
         "starnewskorea.com", "osen.co.kr", "xportsnews.com", "tenasia", "megaeconomy.co.kr", "the-pr.co.kr", "korea.kr", "wikitree.co.kr",
         "insight.co.kr", "kbmaeil.com", "dispatch.co.kr", "mydaily.co.kr", "newsen.com", "topstarnews.net", "heraldk", "koreaherald.com", "koreatimes")
MEDIA = ("gogumafarm.kr", "careet.net", "openads.co.kr", "ditoday.com", "mobiinside", "brunch.co.kr", "tripsoda.com", "eopla.net",
         "trend", "dmcreport", "ppss.kr", "byline.network", "newneek", "uppity", "folin.co")
COMMUNITY = ("dogdrip.net", "theqoo.net", "instiz.net", "fmkorea.com", "ruliweb.com", "dcinside.com", "clien.net", "ppomppu.co.kr",
             "x.com", "twitter.com", "threads.", "instagram.com", "tiktok.com", "youtube.com", "youtu.be", "namu.wiki", "pann.nate.com")


def kind_of(url: str) -> str:
    u = url.lower()
    if "github.io" in u or "slicast" in u:
        return "개인·자동"
    for name, ds in (("언론", PRESS), ("커뮤니티·SNS", COMMUNITY), ("트렌드 매체", MEDIA)):
        if any(d in u for d in ds):
            return name
    return "기타"


def verify_hits(item: dict, ch: dict) -> dict:
    """Claude가 적은 순위를 실제 목록과 맞춰 보고, 맞는 것만 남김 (순위·숫자는 실제 데이터로)."""
    norm = lambda t: re.sub(r"\s+", "", t or "").lower()
    out = []
    for h in item.get("chart_hits", []):
        lst = ch["google"] if h["chart"] == "구글 트렌드" else ch["youtube"]
        m = next((x for x in lst if norm(x["title"]) == norm(h["entry"]) or (len(norm(h["entry"])) >= 4 and norm(h["entry"]) in norm(x["title"]))), None)
        if m:
            out.append({"chart": h["chart"], "rank": m["rank"], "title": m["title"],
                        "detail": f"검색 {m['traffic']}" if h["chart"] == "구글 트렌드" else f"조회 {m['views']:,}",
                        "url": m.get("url") or "https://trends.google.com/trending?geo=KR"})
    item["chart_hits"] = out
    return item


def trust(item: dict) -> dict:
    """출처를 보고 믿을 만한 정도를 매김. 공식 순위(구글 트렌드·유튜브 인급동)에 있으면 언론 1곳만큼 쳐 줌."""
    from urllib.parse import urlparse
    src = [{"url": u, "site": urlparse(u).netloc.replace("www.", ""), "kind": kind_of(u)} for u in item.get("sources", [])]
    sites = {s["site"] for s in src if s["kind"] != "개인·자동"} | {h["chart"] for h in item.get("chart_hits", [])}
    press = sum(s["kind"] == "언론" for s in src) + min(1, len(item.get("chart_hits", [])))
    newsy = item["kind"] in ("경제·AI", "사건·이슈")
    if press >= 2 or (press >= 1 and len(sites) >= 2 and not newsy):
        level, why = "확인됨", f"서로 다른 출처 {len(sites)}곳" + (" · 공식 순위에 있음" if item.get("chart_hits") else "")
    elif press == 1 or len(sites) >= 2:
        level, why = "대체로 맞음", f"출처 {len(sites)}곳{' (언론 1곳)' if press else ' (언론 기사 없음)'} — 한 번 더 확인 추천"
    else:
        level, why = "확인 필요", "출처가 1곳뿐이거나 개인 페이지예요 — 쓰기 전에 직접 확인하세요"
    item["sources"] = src
    item["trust"], item["trust_why"] = level, why
    return item


ABOUT = ("스티디365는 한국인 대상 외국어(영어·일본어·중국어) 학습 + 오늘의 경제·AI 뉴스 인스타그램/쓰레드 계정이에요. "
         "캐릭터는 거북이(꾸준함)와 토끼(호기심) 둘. 게시물은 캐러셀·이미지·릴스.")

SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["summary", "items"],
    "properties": {
        "summary": {"type": "string", "description": "오늘 분위기 한 줄 요약"},
        "items": {"type": "array", "description": "지금 뜨는 것 18~22개 (SNS 놀이거리 12개 이상 + 경제·AI 5~6개, 정치·사건사고·개별 종목 제외), 뜨거운 순",
                  "items": {"type": "object", "additionalProperties": False,
                            "required": ["title", "kind", "what", "why_hot", "where", "when", "heat", "sources", "ideas", "chart_hits", "caution"],
                            "properties": {
                                "title": {"type": "string", "description": "밈·유행어 이름 그대로 (예: '산타 카리나')"},
                                "kind": {"type": "string", "enum": ["밈", "유행어", "챌린지", "노래·춤", "드라마·예능", "인물·화제", "사건·이슈", "경제·AI"]},
                                "what": {"type": "string", "description": "처음 듣는 사람도 알게 무엇인지 2문장"},
                                "why_hot": {"type": "string", "description": "왜 뜨는지, 어디서 시작됐는지 1~2문장"},
                                "where": {"type": "string", "description": "주로 퍼진 곳 (인스타 릴스, 틱톡, X, 유튜브 쇼츠, 커뮤니티 등)"},
                                "when": {"type": "string", "description": "언제부터 떴는지 (예: '지난주부터', '12월 초')"},
                                "heat": {"type": "integer", "description": "지금 화제성 1~5 (5가 제일 뜨거움)"},
                                "sources": {"type": "array", "description": "근거 링크 1~3개 (실제로 본 페이지)", "items": {"type": "string"}},
                                "ideas": {"type": "array", "description": "스티디365가 이걸로 만들 게시물 아이디어 2~3개 (우리 분야별)",
                                          "items": {"type": "object", "additionalProperties": False, "required": ["slot", "idea"],
                                                    "properties": {"slot": {"type": "string", "enum": ["영어", "일본어", "중국어", "뉴스"]},
                                                                   "idea": {"type": "string", "description": "표지 문구 + 내용 한 줄. 예: '산타 카리나 대사를 일본어로? — 크리스마스 인사 5개'"}}}},
                                "chart_hits": {"type": "array", "description": "이 항목이 오른 공식 순위 (메모에 적힌 것만, 없으면 빈 배열)",
                                               "items": {"type": "object", "additionalProperties": False, "required": ["chart", "entry"],
                                                         "properties": {"chart": {"type": "string", "enum": ["구글 트렌드", "유튜브 인급동"]},
                                                                        "entry": {"type": "string", "description": "순위 목록에 있는 제목을 글자 그대로"}}}},
                                "caution": {"type": "string", "description": "쓸 때 조심할 점 (연예인 사진·영상 사용 금지, 초상권·저작권, 논란·비하 여부). 없으면 빈 문자열"}}}},
    }}


# ───── 공식 인기 순위 (지어낼 수 없는 데이터) ─────
def google_trends() -> list[dict]:
    """구글 트렌드 한국 급상승 검색어 (키 필요 없음)."""
    try:
        x = requests.get("https://trends.google.com/trending/rss?geo=KR", headers={"User-Agent": "Mozilla/5.0"}, timeout=20).text
        ns = {"ht": "https://trends.google.com/trending/rss"}
        out = []
        for i, it in enumerate(ET.fromstring(x).iter("item"), 1):
            news = [{"title": n.findtext("ht:news_item_title", "", ns), "url": n.findtext("ht:news_item_url", "", ns),
                     "source": n.findtext("ht:news_item_source", "", ns)} for n in it.findall("ht:news_item", ns)]
            for n, el in zip(news, it.findall("ht:news_item", ns)):
                n["picture"] = el.findtext("ht:news_item_picture", "", ns)
            out.append({"rank": i, "title": it.findtext("title", ""), "traffic": it.findtext("ht:approx_traffic", "", ns),
                        "picture": it.findtext("ht:picture", "", ns), "news": news[:3]})
        return out
    except Exception as ex:  # noqa: BLE001
        print(f"구글 트렌드 못 가져옴: {ex}"); return []


def youtube_popular() -> list[dict]:
    """유튜브 한국 인기 급상승 (YOUTUBE_API_KEY 있을 때만)."""
    key = os.environ.get("YOUTUBE_API_KEY")
    if not key:
        print("유튜브 인급동: YOUTUBE_API_KEY가 없어 건너뜀"); return []
    try:
        d = requests.get("https://www.googleapis.com/youtube/v3/videos", timeout=20, params={
            "part": "snippet,statistics", "chart": "mostPopular", "regionCode": "KR", "maxResults": 50, "key": key}).json()
        if "error" in d:
            print(f"유튜브 인급동 오류: {d['error'].get('message')}"); return []
        return [{"rank": i, "id": v["id"], "title": v["snippet"]["title"], "channel": v["snippet"]["channelTitle"],
                 "views": int(v.get("statistics", {}).get("viewCount", 0)), "likes": int(v.get("statistics", {}).get("likeCount", 0) or 0),
                 "comments": int(v.get("statistics", {}).get("commentCount", 0) or 0), "at": v["snippet"].get("publishedAt", "")[:10],
                 "tags": (v["snippet"].get("tags") or [])[:5], "url": f"https://www.youtube.com/watch?v={v['id']}"}
                for i, v in enumerate(d.get("items", []), 1)]
    except Exception as ex:  # noqa: BLE001
        print(f"유튜브 인급동 못 가져옴: {ex}"); return []


def charts_text(ch: dict) -> str:
    g = "\n".join(f"{t['rank']}. {t['title']} (검색 {t['traffic']}) — " + " / ".join(n["title"] for n in t["news"]) for t in ch["google"][:25])
    y = "\n".join(f"{v['rank']}. {v['title']} — {v['channel']} (조회 {v['views']:,})" for v in ch["youtube"][:50])
    return (f"[구글 트렌드 한국 급상승 검색어 — 지금 실제 순위]\n{g or '(못 가져옴)'}\n\n"
            f"[유튜브 한국 인기 급상승 동영상 — 지금 실제 순위]\n{y or '(없음)'}")


def research(day: date, ch: dict) -> str:
    client = anthropic.Anthropic()
    msgs = [{"role": "user", "content": (
        f"오늘은 {day:%Y년 %m월 %d일}이에요. 지금(최근 1~2주) 한국 SNS(인스타 릴스, 틱톡, 유튜브 쇼츠, X, 커뮤니티)에서 뜨는 "
        "밈·유행어·챌린지·노래·화제 인물·드라마/예능 장면, 그리고 사람들이 많이 이야기하는 경제·AI 이슈를 웹에서 찾아 주세요. "
        "예를 들어 이런 결: 최근 크게 화제가 된 '산타 카리나', 몇 달 전 유행한 '원이 르센느' 같은 밈. "
        "뉴스 기사·트렌드 정리 글·커뮤니티 인기글을 여러 개 확인해서, 실제로 지금 뜨거운 것만 골라 주세요(오래된 건 빼기). "
        "근거 규칙: 항목마다 서로 다른 곳의 출처를 2개 이상 찾으세요(언론 기사를 먼저). 경제·AI·사건은 언론 기사가 꼭 있어야 해요. "
        "출처가 약해도(블로그·커뮤니티 1곳) 지금 뜨는 게 맞으면 빼지 말고 그대로 적으세요(우리가 따로 '확인 필요'로 표시해요). 자동으로 만든 요약 페이지(github.io 등)는 출처로 쓰지 마세요. 숫자(금액·환율·날짜)는 기사에 나온 그대로만. "
        "각 항목마다 무엇인지, 왜 뜨는지, 어디서 퍼졌는지, 근거 링크를 적고, "
        f"이걸 우리 계정이 바이럴에 어떻게 쓸 수 있을지 아이디어도 붙여 주세요. "
        "모두 18~22개: 밈·유행어·챌린지·노래/춤·드라마/예능·스포츠·연말 시즌 같은 SNS 놀이거리를 12개 이상, 경제·AI 이슈를 5~6개. "
        "아래 공식 순위(구글 트렌드·유튜브 인기 급상승)는 지금 실제 데이터예요. 목록을 이것으로 채우라는 게 아니라 근거 보강용이에요: "
        "찾은 항목이 순위에 있으면 몇 위인지 적고, 순위에 오른 것 중 SNS에서 밈·화제로 번진 게 있으면 넣어 주세요. "
        "단순 사건사고·정치·범죄·외교·주가 개별 종목은 우리 계정에 맞지 않으니 빼세요.\n\n"
        f"{ABOUT}\n\n{charts_text(ch)}")}]
    tools = [{"type": "web_search_20260209", "name": "web_search", "max_uses": 40},
             {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": 10}]
    for _ in range(6):  # 서버 도구가 길어지면 pause_turn으로 멈추므로 이어서
        with client.messages.stream(model=MODEL, max_tokens=32000, thinking={"type": "adaptive"},
                                    output_config={"effort": "medium"}, tools=tools, messages=msgs) as s:
            resp = s.get_final_message()
        if resp.stop_reason != "pause_turn":
            break
        msgs = msgs[:1] + [{"role": "assistant", "content": resp.content}]
    if resp.stop_reason in ("refusal", "max_tokens"):
        raise RuntimeError(f"조사 실패: {resp.stop_reason}")
    return "\n".join(b.text for b in resp.content if b.type == "text")


def organize(day: date, notes: str, ch: dict) -> dict:
    client = anthropic.Anthropic()
    with client.messages.stream(
        model=MODEL, max_tokens=16000, thinking={"type": "adaptive"},
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": f"아래 조사 메모의 항목을 빠짐없이(18~22개) 정해진 모양으로 정리해 주세요. 메모에 없는 사실은 지어내지 마세요. 날짜: {day}\n\n{ABOUT}\n\n[조사 메모]\n{notes}\n\n{charts_text(ch)}"}],
    ) as s:
        resp = s.get_final_message()
    if resp.stop_reason in ("refusal", "max_tokens"):
        raise RuntimeError(f"정리 실패: {resp.stop_reason}")
    return json.loads(next(b.text for b in resp.content if b.type == "text"))


def _og_image(url: str) -> str | None:
    try:
        h = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=12).text[:200000]
    except requests.RequestException:
        return None
    m = None
    for tag in re.findall(r"<meta[^>]*>", h, re.I):
        if re.search(r"(?:property|name)\s*=\s*.(?:og:image|twitter:image)", tag, re.I):
            m = re.search(r"content\s*=\s*[\"']([^\"']+)", tag, re.I)
            if m:
                break
    u = m and html.unescape(m.group(1))
    return u if u and u.startswith("http") else None


def _yt_search(q: str, day: date) -> list[dict]:
    key = os.environ.get("YOUTUBE_API_KEY")
    if not key:
        return []
    try:
        d = requests.get("https://www.googleapis.com/youtube/v3/search", timeout=20, params={
            "part": "snippet", "q": q, "type": "video", "regionCode": "KR", "relevanceLanguage": "ko", "maxResults": 4,
            "order": "relevance", "publishedAfter": f"{day - timedelta(days=45)}T00:00:00Z", "key": key}).json()
    except requests.RequestException:
        return []
    out = []
    for v in d.get("items", []):
        sn, vid = v["snippet"], v["id"].get("videoId")
        if vid:
            out.append({"id": vid, "title": html.unescape(sn["title"]), "channel": sn["channelTitle"],
                        "thumb": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg", "at": sn["publishedAt"][:10]})
    if d.get("error"):
        print("유튜브 검색 오류:", d["error"].get("message"))
    return out


def add_media(item: dict, day: date) -> dict:
    """트렌드마다 실제 영상(유튜브 검색)과 기사·게시물 대표 이미지."""
    imgs = []
    for s in item.get("sources", [])[:4]:
        u = _og_image(s["url"])
        if u and u not in [i["src"] for i in imgs]:
            imgs.append({"src": u, "link": s["url"], "site": s["site"]})
        if len(imgs) >= 3:
            break
    vids = _yt_search(item.get("search") or item["title"], day)
    for h in item.get("chart_hits", []):  # 인급동에 직접 오른 영상은 맨 앞에
        m = re.search(r"v=([\w-]{11})", h.get("url") or "")
        if m and m.group(1) not in [v["id"] for v in vids]:
            vids.insert(0, {"id": m.group(1), "title": h.get("title", ""), "channel": f"유튜브 인급동 {h.get('rank', '')}위",
                            "thumb": f"https://i.ytimg.com/vi/{m.group(1)}/hqdefault.jpg", "at": ""})
    item["media"] = {"videos": vids[:4], "images": imgs}
    return item


def main():
    day = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1] else datetime.now(KST).date()
    ch = {"google": google_trends(), "youtube": youtube_popular()}
    print(f"공식 순위: 구글 트렌드 {len(ch['google'])}개 · 유튜브 인급동 {len(ch['youtube'])}개")
    notes = research(day, ch)
    data = organize(day, notes, ch)
    data["notes"] = notes  # 조사 원문도 기록으로 남김
    data["items"] = [trust(verify_hits(i, ch)) for i in sorted(data["items"], key=lambda x: -x["heat"])]
    data["items"] = [add_media(i, day) for i in data["items"]]
    from brand_memes import attach
    attach(data, day)  # 브랜드들이 따라 하는 밈 형식 + 우리 초안
    data["charts"] = {"google": ch["google"], "youtube": ch["youtube"][:50]}
    now = datetime.now(KST)
    data.update(date=day.isoformat(), at=now.strftime("%m-%d %H:%M"))
    OUT.mkdir(parents=True, exist_ok=True)
    name = f"{day}-{now:%H%M}"  # 같은 날 여러 번 돌려도 덮어쓰지 않고 기록이 다 남음
    (OUT / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    rebuild_index()
    ok = sum(i["trust"] == "확인됨" for i in data["items"])
    print(f"{name} 트렌드 {len(data['items'])}개 (확인됨 {ok}개): " + ", ".join(f"{i['title']}[{i['trust']}]" for i in data["items"]))


KEEP_DAYS = 90  # 지난 트렌드·기획안은 3달 보관 (그보다 오래된 건 정리, git 기록에는 남음)


def rebuild_index():
    """기록 목록 (최신 먼저). 3달 지난 기록은 정리."""
    cut = (datetime.now(KST).date() - timedelta(days=KEEP_DAYS)).isoformat()
    out = []
    for p in sorted(OUT.glob("20*.json"), reverse=True):
        if p.name[:10] < cut:
            p.unlink()
            print(f"3달 지난 기록 정리: {p.name}")
            continue
        d = json.loads(p.read_text(encoding="utf-8"))
        out.append({"file": p.name, "date": d["date"], "at": d.get("at", ""), "count": len(d["items"]),
                    "plans": len(d.get("our_drafts") or []), "top": [i["title"] for i in d["items"][:3]]})
    (OUT / "index.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


def backfill(name: str):
    """이미 만든 기록에 영상·이미지만 덧붙이기: python trends.py --media 2026-12-09-1625.json"""
    f = OUT / name
    d = json.loads(f.read_text(encoding="utf-8"))
    d["items"] = [add_media(i, date.fromisoformat(d["date"])) for i in d["items"]]
    f.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{name}: 영상 {sum(len(i['media']['videos']) for i in d['items'])}개 · 이미지 {sum(len(i['media']['images']) for i in d['items'])}개")


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--media":
        backfill(sys.argv[2])
    else:
        main()
