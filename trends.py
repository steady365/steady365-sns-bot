"""오늘의 트렌드·밈: 지금 한국 SNS에서 뜨는 밈·유행어·챌린지를 웹에서 찾아, 스티디365가 바이럴에 쓸 아이디어까지 붙인다.

  python trends.py [YYYY-MM-DD]
결과: posts/trends/YYYY-MM-DD.json, posts/trends/index.json (날짜 목록)
1단계 Claude + 웹 검색으로 조사 → 2단계 정해진 모양(JSON)으로 정리.
"""
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import anthropic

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


def trust(item: dict) -> dict:
    """출처를 보고 믿을 만한 정도를 매김. 경제·AI·사건은 언론 기사가 꼭 있어야 '확인됨'."""
    from urllib.parse import urlparse
    src = [{"url": u, "site": urlparse(u).netloc.replace("www.", ""), "kind": kind_of(u)} for u in item.get("sources", [])]
    sites = {s["site"] for s in src if s["kind"] != "개인·자동"}
    press = sum(s["kind"] == "언론" for s in src)
    newsy = item["kind"] in ("경제·AI", "사건·이슈")
    if press >= 2 or (press >= 1 and len(sites) >= 2 and not newsy):
        level, why = "확인됨", f"서로 다른 출처 {len(sites)}곳 (언론 {press}곳)"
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
        "items": {"type": "array", "description": "지금 뜨는 것 8~12개, 뜨거운 순",
                  "items": {"type": "object", "additionalProperties": False,
                            "required": ["title", "kind", "what", "why_hot", "where", "when", "heat", "sources", "ideas", "caution"],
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
                                "caution": {"type": "string", "description": "쓸 때 조심할 점 (연예인 사진·영상 사용 금지, 초상권·저작권, 논란·비하 여부). 없으면 빈 문자열"}}}},
    }}


def research(day: date) -> str:
    client = anthropic.Anthropic()
    msgs = [{"role": "user", "content": (
        f"오늘은 {day:%Y년 %m월 %d일}이에요. 지금(최근 1~2주) 한국 SNS(인스타 릴스, 틱톡, 유튜브 쇼츠, X, 커뮤니티)에서 뜨는 "
        "밈·유행어·챌린지·노래·화제 인물·드라마/예능 장면, 그리고 사람들이 많이 이야기하는 경제·AI 이슈를 웹에서 찾아 주세요. "
        "예를 들어 이런 결: 최근 크게 화제가 된 '산타 카리나', 몇 달 전 유행한 '원이 르센느' 같은 밈. "
        "뉴스 기사·트렌드 정리 글·커뮤니티 인기글을 여러 개 확인해서, 실제로 지금 뜨거운 것만 골라 주세요(오래된 건 빼기). "
        "근거 규칙: 항목마다 서로 다른 곳의 출처를 2개 이상 찾으세요(언론 기사를 먼저). 경제·AI·사건은 언론 기사가 꼭 있어야 해요. "
        "개인 블로그·자동으로 만든 요약 페이지(github.io 등)만 있는 건 빼거나 '확인 못 함'이라고 적으세요. 숫자(금액·환율·날짜)는 기사에 나온 그대로만. "
        "각 항목마다 무엇인지, 왜 뜨는지, 어디서 퍼졌는지, 근거 링크를 적고, "
        f"이걸 우리 계정이 바이럴에 어떻게 쓸 수 있을지 아이디어도 붙여 주세요.\n\n{ABOUT}")}]
    tools = [{"type": "web_search_20260209", "name": "web_search", "max_uses": 15},
             {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": 8}]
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


def organize(day: date, notes: str) -> dict:
    client = anthropic.Anthropic()
    with client.messages.stream(
        model=MODEL, max_tokens=16000, thinking={"type": "adaptive"},
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": f"아래 조사 메모를 정해진 모양으로 정리해 주세요. 메모에 없는 사실은 지어내지 마세요. 날짜: {day}\n\n{ABOUT}\n\n[조사 메모]\n{notes}"}],
    ) as s:
        resp = s.get_final_message()
    if resp.stop_reason in ("refusal", "max_tokens"):
        raise RuntimeError(f"정리 실패: {resp.stop_reason}")
    return json.loads(next(b.text for b in resp.content if b.type == "text"))


def main():
    day = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1] else datetime.now(KST).date()
    data = organize(day, research(day))
    data["items"] = [trust(i) for i in sorted(data["items"], key=lambda x: -x["heat"])]
    now = datetime.now(KST)
    data.update(date=day.isoformat(), at=now.strftime("%m-%d %H:%M"))
    OUT.mkdir(parents=True, exist_ok=True)
    name = f"{day}-{now:%H%M}"  # 같은 날 여러 번 돌려도 덮어쓰지 않고 기록이 다 남음
    (OUT / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    rebuild_index()
    ok = sum(i["trust"] == "확인됨" for i in data["items"])
    print(f"{name} 트렌드 {len(data['items'])}개 (확인됨 {ok}개): " + ", ".join(f"{i['title']}[{i['trust']}]" for i in data["items"]))


def rebuild_index():
    """기록 목록 (최신 먼저, 전부 남김)."""
    out = []
    for p in sorted(OUT.glob("20*.json"), reverse=True):
        d = json.loads(p.read_text(encoding="utf-8"))
        out.append({"file": p.name, "date": d["date"], "at": d.get("at", ""), "count": len(d["items"]),
                    "top": [i["title"] for i in d["items"][:3]]})
    (OUT / "index.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
