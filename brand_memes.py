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
    "drafts": {"type": "array", "description": "기획자 1차 후보 20~24개: 브랜드 밈 형식 따라 하기 9개 이상 + 오늘 트렌드로 직접 기획 11개 이상 (검수자가 걸러냄)",
               "items": {"type": "object", "additionalProperties": False,
                         "required": ["title", "based_on", "format", "slot", "kind", "one_line", "why_edu", "concept", "hook", "scenes", "cast", "lesson",
                                      "why_viral", "caption_dir", "hashtags", "threads_dir", "risk", "score"],
                         "properties": {
                             "title": {"type": "string", "description": "기획안 이름 (짧게)"},
                             "based_on": {"type": "string", "enum": ["브랜드 밈", "오늘 트렌드"]},
                             "format": {"type": "string", "description": "브랜드 밈이면 위 formats의 name 그대로, 오늘 트렌드면 [오늘의 트렌드]의 제목 그대로"},
                             "slot": {"type": "string", "enum": ["영어", "일본어", "중국어", "뉴스", "공통"]},
                             "kind": {"type": "string", "enum": ["이미지 1장", "캐러셀", "릴스", "쓰레드 글"]},
                             "one_line": {"type": "string", "description": "처음 보는 사람도 바로 아는 한 줄 요약: '○○ 밈 형식으로 △△(배울 것)를 알려주는 □□(형식)'"},
                             "why_edu": {"type": "string", "description": "왜 우리 교육 콘텐츠로 하기 좋은가 (배울 거리가 밈에 자연스럽게 녹는 이유)"},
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
                    "당신은 스티디365의 **기획자**입니다. 아래 조사 메모를 정해진 모양으로 정리하고, 기획안 1차 후보 20~24개(브랜드 밈 9+, 오늘 트렌드 11+)를 짜 주세요. "
                    "선정 기준 1순위는 **우리 교육 콘텐츠로 하기 좋은가**: 밈·트렌드의 구조 자체가 표현·단어·경제 개념을 알려주기 좋은 것(예: 대사 반복 → 외국어 표현 비교, 입장문 → 정중한 거절 표현, 숫자 화제 → 경제 개념)을 고르고, "
                    "배울 거리가 억지로 붙는 것·교육과 거리가 먼 연예 가십은 빼세요. 우리와 맞음(fit) 3 이하 형식은 쓰지 마세요. 촌스러운 말장난 금지, 담백하고 세련되게. "
                    "브랜드 사례·링크는 메모에 있는 것만(지어내지 말 것).\n\n"
                    f"{ABOUT}\n\n[오늘의 트렌드]\n{tr}\n\n[조사 메모]\n{notes}")}])
    out = json.loads(next(b.text for b in r2.content if b.type == "text"))
    out["drafts"] = meeting(client, out["drafts"], tr)
    for f in out["formats"]:
        f["heat"], f["fit"] = max(1, min(5, f["heat"])), max(1, min(5, f["fit"]))
    out["formats"].sort(key=lambda f: -f["heat"])
    out["notes"] = notes
    print(f"브랜드 밈 형식 {len(out['formats'])}개 · 우리 기획안 {len(out['drafts'])}개: " + ", ".join(f["name"] for f in out["formats"]))
    return out


PRICE = json.loads((ROOT / "assets" / "chars" / "higgsfield_price.json").read_text(encoding="utf-8"))
CHARS = json.loads((ROOT / "assets" / "chars" / "higgsfield_refs.json").read_text(encoding="utf-8"))

REVIEW = {"type": "object", "additionalProperties": False, "required": ["reviews"], "properties": {"reviews": {"type": "array", "items": {
    "type": "object", "additionalProperties": False, "required": ["id", "edu", "fun", "fresh", "clear", "verdict", "comment", "fix"],
    "properties": {"id": {"type": "integer"}, "edu": {"type": "integer", "description": "교육 적합 1~5 (배울 거리가 자연스럽고 기억에 남나, 우리 슬롯과 맞나)"},
                   "fun": {"type": "integer", "description": "재미·공유욕 1~5"}, "fresh": {"type": "integer", "description": "지금 올려도 신선한가 1~5"},
                   "clear": {"type": "integer", "description": "3초 안에 이해되나 1~5"},
                   "verdict": {"type": "string", "enum": ["통과", "수정 후 통과", "탈락"]},
                   "comment": {"type": "string", "description": "검수자가 기획자에게 하는 말 (1~2문장, 동료에게 말하듯)"},
                   "fix": {"type": "string", "description": "구체적인 수정 요청 (없으면 빈 문자열)"}}}}}}

DESIGN = {"type": "object", "additionalProperties": False, "required": ["designs"], "properties": {"designs": {"type": "array", "items": {
    "type": "object", "additionalProperties": False, "required": ["id", "style", "comment", "scenes", "images", "video_clips"],
    "properties": {"id": {"type": "integer"}, "style": {"type": "string", "description": "그림 방향 한 줄 (색감·분위기·구도)"},
                   "comment": {"type": "string", "description": "디자이너가 기획자에게 하는 말 (1~2문장: 그림으로 살릴 포인트, 바꾸자는 것)"},
                   "scenes": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["no", "visual", "prompt"],
                              "properties": {"no": {"type": "integer"}, "visual": {"type": "string", "description": "그림 설명 (쉬운 한국어 한 문장)"},
                                             "prompt": {"type": "string", "description": "힉스필드 영어 프롬프트 (캐릭터 참조 이미지 함께 넣음, 'the green turtle mascot'/'the white fluffy bunny mascot', warm webtoon illustration, 4:5, 글자 없음, 'The turtle wears NO headband')"}}}},
                   "images": {"type": "integer", "description": "힉스필드로 그릴 이미지 장 수 (글자만 있는 장은 빼고, 같은 그림 재사용하면 줄이기)"},
                   "video_clips": {"type": "integer", "description": "릴스면 5초 영상 클립 수, 아니면 0"}}}}}}

FINAL = {"type": "object", "additionalProperties": False, "required": ["plans"], "properties": {"plans": {"type": "array", "items": {
    "type": "object", "additionalProperties": False,
    "required": ["id", "title", "one_line", "why_edu", "hook", "scenes", "lesson", "why_viral", "caption_dir", "hashtags", "threads_dir", "risk", "reply"],
    "properties": {"id": {"type": "integer"}, "title": {"type": "string"}, "one_line": {"type": "string"}, "why_edu": {"type": "string"}, "hook": {"type": "string"},
                   "scenes": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["no", "text"],
                              "properties": {"no": {"type": "integer"}, "text": {"type": "string", "description": "그 장에 들어갈 글자 (짧게)"}}}},
                   "lesson": {"type": "string"}, "why_viral": {"type": "string"}, "caption_dir": {"type": "string"},
                   "hashtags": {"type": "array", "items": {"type": "string"}}, "threads_dir": {"type": "string"}, "risk": {"type": "string"},
                   "reply": {"type": "string", "description": "기획자가 검수자·디자이너에게 답하는 말 (무엇을 어떻게 고쳤는지 1~2문장)"}}}}}}


def _json(client, schema, prompt, effort="medium"):
    r = _final(client, model=MODEL, max_tokens=32000, thinking={"type": "adaptive"},
               output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
               messages=[{"role": "user", "content": prompt}])
    return json.loads(next(b.text for b in r.content if b.type == "text"))


def meeting(client, drafts: list[dict], tr: str, keep: int = 14) -> list[dict]:
    """기획자 1차안 → 검수자 리뷰(걸러냄) → 디자이너(그림 방향·프롬프트·장 수) → 기획자 최종 수정. 회의록을 남김."""
    for i, d in enumerate(drafts):
        d["id"] = i
    brief = lambda ds: json.dumps([{k: d[k] for k in ("id", "title", "based_on", "format", "slot", "kind", "one_line", "why_edu", "hook", "scenes", "lesson", "cast")} for d in ds], ensure_ascii=False)
    rv = {r["id"]: r for r in _json(client, REVIEW, (
        "당신은 스티디365의 **검수자**(까다롭지만 동료를 존중하는 콘텐츠 리드)입니다. 기획자의 1차안을 하나씩 검수하세요. "
        "가장 중요한 기준은 **교육 적합(edu)**: 배울 거리가 밈 구조에 자연스럽게 녹아 기억에 남는가, 영어·일본어·중국어·경제 뉴스 슬롯에 맞는가. "
        "그다음 재미·신선함·3초 이해. 억지 말장난, 교육과 상관없는 연예 소비, 사실 확인이 위험한 숫자, 초상권·저작권 문제는 깎으세요. "
        "edu 3 이하이거나 비슷한 기획이 겹치면 '탈락'. 통과는 꼭 고칠 점이 없을 때만.\n\n"
        f"{ABOUT}\n\n[오늘의 트렌드]\n{tr}\n\n[기획자 1차안]\n{brief(drafts)}"))["reviews"]}
    for d in drafts:
        r = rv.get(d["id"]) or {"edu": 1, "fun": 1, "fresh": 1, "clear": 1, "verdict": "탈락", "comment": "", "fix": ""}
        for k in ("edu", "fun", "fresh", "clear"):
            r[k] = max(1, min(5, r[k]))
        r["total"] = r["edu"] * 2 + r["fun"] + r["fresh"] + r["clear"]
        d["review"] = r
    alive = sorted([d for d in drafts if d["review"]["verdict"] != "탈락" and d["review"]["edu"] >= 4], key=lambda d: -d["review"]["total"])
    bm = [d for d in alive if d["based_on"] == "브랜드 밈"][:keep // 2]
    td = [d for d in alive if d["based_on"] != "브랜드 밈"][:keep - len(bm)]
    picked = sorted(bm + td, key=lambda d: -d["review"]["total"])
    print(f"검수: 후보 {len(drafts)}개 → 통과 {len(alive)}개 → 선정 {len(picked)}개")
    withrv = json.dumps([{**json.loads(brief([d]))[0], "검수": {k: d["review"][k] for k in ("comment", "fix")}} for d in picked], ensure_ascii=False)
    ds = {x["id"]: x for x in _json(client, DESIGN, (
        "당신은 스티디365의 **디자이너**입니다. 검수를 통과한 기획안마다 힉스필드로 그릴 그림을 설계하세요. "
        f"캐릭터: 거북이({CHARS['turtle_desc']}), 토끼({CHARS['bunny_desc']}). 따뜻한 웹툰풍 일러스트, 사진 합성 금지, 글자는 그림에 넣지 않고 나중에 얹음. "
        "장면은 기획안 장 구성을 따르되 그림이 필요 없는 장(글자·표만)은 그림 수에서 빼고, 같은 그림을 재활용할 수 있으면 줄여서 비용을 아끼세요. "
        "기획 의도를 그림으로 더 살릴 아이디어가 있으면 comment로 제안하세요.\n\n"
        f"[기획안 + 검수 의견]\n{withrv}"))["designs"]}
    withds = json.dumps([{**json.loads(brief([d]))[0], "검수": {k: d["review"][k] for k in ("comment", "fix")},
                          "디자이너": {k: (ds.get(d["id"]) or {}).get(k, "") for k in ("style", "comment")}} for d in picked], ensure_ascii=False)
    fin = {x["id"]: x for x in _json(client, FINAL, (
        "당신은 스티디365의 **기획자**입니다. 검수자의 수정 요청과 디자이너 의견을 반영해 최종 기획안을 완성하세요. "
        "담당자가 처음 봐도 바로 이해되게 쉬운 말로: one_line은 '무엇을 알려주는 어떤 콘텐츠'인지 한 문장, 장마다 글자는 짧게. "
        "reply에는 검수자·디자이너에게 무엇을 어떻게 고쳤는지 답하세요.\n\n"
        f"{ABOUT}\n\n[기획안 + 검수 + 디자이너]\n{withds}"))["plans"]}
    out = []
    for d in picked:
        f, g, r = fin.get(d["id"]) or {}, ds.get(d["id"]) or {}, d["review"]
        log = [{"who": "기획자", "say": d["one_line"]},
               {"who": "검수자", "say": (r["comment"] + (" → " + r["fix"] if r["fix"] else "")).strip()},
               {"who": "디자이너", "say": g.get("comment", "")}, {"who": "기획자", "say": f.get("reply", "")}]
        texts = {c["no"]: c["text"] for c in f.get("scenes", [])}
        vis = {c["no"]: c for c in g.get("scenes", [])}
        nos = sorted(set(texts) | set(vis)) or [c["no"] for c in d["scenes"]]
        old = {c["no"]: c for c in d["scenes"]}
        scenes = [{"no": n, "text": texts.get(n, (old.get(n) or {}).get("text", "")),
                   "visual": (vis.get(n) or old.get(n) or {}).get("visual", ""), "prompt": (vis.get(n) or old.get(n) or {}).get("prompt", "")} for n in nos]
        imgs, clips = max(0, g.get("images", len(scenes))), max(0, g.get("video_clips", 0))
        p = {**d, **{k: v for k, v in f.items() if k not in ("id", "scenes", "reply")}, "scenes": scenes, "log": [x for x in log if x["say"]],
             "design": {"style": g.get("style", ""), "images": imgs, "video_clips": clips},
             "cost": {"credits": round(imgs * PRICE["image"] + clips * PRICE["video_5s"], 2), "images": imgs, "video_clips": clips,
                      "image": PRICE["image"], "video_5s": PRICE["video_5s"]},
             "score": round(r["total"] / 5), "status": ""}
        out.append(p)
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
