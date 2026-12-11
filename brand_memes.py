"""트렌드·밈으로 우리 기획: 요즘 브랜드들이 많이 쓰는 밈 형식 + 오늘의 트렌드로, 기획자 3명이 경쟁해 기획안을 만듦 (team.py).

trends.py가 매일 부름 (기록 파일의 brand_memes / our_drafts).
  python brand_memes.py 2026-12-09-1805.json   # 이미 만든 기록에 덧붙이기
"""
import json
import sys
from datetime import date
from pathlib import Path

import anthropic

import team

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


SOURCES = {"type": "array", "description": "이 밈 형식을 확인한 실제 페이지 링크 2~6개: 원본 영상·게시물(유튜브·인스타·쓰레드·X) 먼저, 그다음 밈 정리 글(캐릿·밈뉴스·고구마팜)·기사. 조사 메모·[출처 링크]에 있는 URL만 (지어내지 말 것)",
           "items": {"type": "object", "additionalProperties": False, "required": ["site", "url", "what"],
                     "properties": {"site": {"type": "string", "description": "사이트 이름 (예: 유튜브, 캐릿, 밈뉴스, 스포츠월드)"},
                                    "url": {"type": "string"}, "what": {"type": "string", "description": "무엇을 볼 수 있나 한 줄 (예: 원본 예능 장면, 브랜드 사례 모음)"}}}}
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["formats", "lessons"], "properties": {
    "formats": {"type": "array", "description": "지금 브랜드·기관 계정들이 따라 하는 밈 형식 5~10개, 뜨거운 순",
                "items": {"type": "object", "additionalProperties": False,
                          "required": ["name", "origin", "how", "template", "heat", "fresh", "brands", "sources", "fit", "caution"],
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
                              "sources": SOURCES,
                              "fit": {"type": "integer", "description": "교육 브랜드 스티디365에 맞는 정도 1~5"},
                              "caution": {"type": "string", "description": "조심할 점 (저작권·초상권·논란 등, 없으면 빈 문자열)"}}}},
    "lessons": {"type": "array", "description": "교육 브랜드가 재밌게 바이럴되는 원칙 4~6개 (오늘 본 사례 근거)", "items": {"type": "string"}},
}}
DRAFT = {"type": "object", "additionalProperties": False,
                         "required": ["title", "based_on", "format", "slot", "kind", "one_line", "why_edu", "concept", "hook", "scenes", "cast", "lesson",
                                      "why_viral", "caption_dir", "hashtags", "threads_dir", "risk"],
                         "properties": {
                             "title": {"type": "string", "description": "기획안 이름 (짧게)"},
                             "based_on": {"type": "string", "enum": ["브랜드 밈", "오늘 트렌드"], "description": "브랜드 밈 = 요즘 브랜드들이 많이 쓰는 밈 형식을 우리 식으로, 오늘 트렌드 = 오늘의 트렌드로 직접"},
                             "format": {"type": "string", "description": "브랜드 밈이면 위 formats의 name 그대로, 오늘 트렌드면 [오늘의 트렌드]의 제목 그대로"},
                             "slot": {"type": "string", "enum": ["영어", "일본어", "중국어", "뉴스", "공통"]},
                             "kind": {"type": "string", "enum": ["이미지 1장", "캐러셀", "릴스", "쓰레드 글"]},
                             "one_line": {"type": "string", "description": "처음 보는 사람도 바로 아는 한 줄 요약: '○○ 밈 형식으로 △△(배울 것)를 알려주는 □□(형식)'"},
                             "why_edu": {"type": "string", "description": "왜 우리 교육 콘텐츠로 하기 좋은가 (배울 거리가 밈에 자연스럽게 녹는 이유)"},
                             "concept": {"type": "string", "description": "한 줄 컨셉 (무엇을 어떻게 비틀었나)"},
                             "hook": {"type": "string", "description": "첫 화면 핵심 문구 (짧고 세련되게, 억지 말장난 금지)"},
                             "scenes": {"type": "array", "description": "장면(장·컷) 구성 1~6개",
                                        "items": {"type": "object", "additionalProperties": False, "required": ["no", "visual", "text"],
                                                  "properties": {"no": {"type": "integer"},
                                                                 "visual": {"type": "string", "description": "화면에 보이는 것 (한국어, 구체적으로: 장소·구도·캐릭터 표정/포즈·소품)"},
                                                                 "text": {"type": "string", "description": "화면 위 글자 (없으면 빈 문자열)"}}}},
                             "cast": {"type": "string", "enum": ["거북이", "토끼", "거북이+토끼", "캐릭터 없음"]},
                             "lesson": {"type": "string", "description": "슬쩍 넣는 배울 거리 (표현·뜻·읽는 법)"},
                             "why_viral": {"type": "string", "description": "왜 공유·저장될지 (한 줄)"},
                             "caption_dir": {"type": "string", "description": "캡션 방향 (첫 줄 + 흐름, 완성 글 아님)"},
                             "hashtags": {"type": "array", "items": {"type": "string"}},
                             "threads_dir": {"type": "string", "description": "쓰레드로 올릴 때 방향 한 줄"},
                             "risk": {"type": "string", "description": "주의점 (저작권·초상권·사실 확인 등, 없으면 빈 문자열)"}}}


def cited(msgs: list, resp) -> str:
    """조사 중 인용·검색된 실제 링크 목록 (형식마다 '원본 보기' 링크로 씀)."""
    seen, out = set(), []
    blocks = [b for m in msgs if m["role"] == "assistant" for b in m["content"]] + list(resp.content)
    for b in blocks:
        for c in (getattr(b, "citations", None) or []):
            u = getattr(c, "url", None)
            if u and u not in seen:
                seen.add(u); out.append(f"- {getattr(c, 'title', '') or ''} {u}")
        if getattr(b, "type", "") == "web_search_tool_result" and isinstance(getattr(b, "content", None), list):
            for r in b.content:
                u = getattr(r, "url", None)
                if u and u not in seen:
                    seen.add(u); out.append(f"- {getattr(r, 'title', '') or ''} {u}")
    return ("\n\n[출처 링크]\n" + "\n".join(out[:80])) if out else ""


def add_sources(name: str):
    """이미 만든 기록에 밈 형식별 '원본 보기' 링크만 채우기: python brand_memes.py sources 2026-12-10-1634.json"""
    f = OUT / name
    d = json.loads(f.read_text(encoding="utf-8"))
    bm = d["brand_memes"]
    schema = {"type": "object", "additionalProperties": False, "required": ["formats"], "properties": {"formats": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["name", "sources"], "properties": {"name": {"type": "string"}, "sources": SOURCES}}}}}
    tr = "\n".join(f"- {i['title']}: " + " ".join(s["url"] if isinstance(s, dict) else s for s in i.get("sources", [])) for i in d["items"])
    got = {x["name"]: x["sources"] for x in team.ask(schema, (
        "아래 조사 메모와 트렌드 출처에서, 밈 형식마다 그 형식을 확인한 실제 링크(원본 영상·게시물 먼저, 그다음 정리 글·기사)를 골라 주세요. "
        "메모·출처에 있는 URL만 쓰고(지어내지 말 것), 없으면 빈 목록. name은 아래 형식 이름 그대로.\n\n"
        "[밈 형식]\n" + "\n".join(f"- {x['name']}: {x['origin']}" for x in bm["formats"])
        + f"\n\n[조사 메모]\n{bm.get('notes', '')}\n\n[오늘 트렌드 출처]\n{tr}"), effort="low")["formats"]}
    for x in bm["formats"]:
        x["sources"] = got.get(x["name"], [])
    link_previews(bm["formats"])
    f.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{name}: 원본 링크 " + ", ".join(f"{x['name']} {len(x['sources'])}" for x in bm["formats"]))


def link_previews(formats: list[dict]):
    """원본 링크마다 미리보기 그림·제목 (유튜브·X·쓰레드는 내용까지, 그 밖엔 대표 이미지)."""
    from trends import _og_image
    for fm in formats:
        for s in fm.get("sources", []):
            v = preview(s["url"])
            s["img"] = (v or {}).get("img") or _og_image(s["url"])
            if v:
                s["preview"] = {k: v.get(k) for k in ("site", "text", "likes", "replies", "author", "yt")}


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
        f"{ABOUT}\n\n[오늘의 트렌드]\n{tr}")}]
    tools = [{"type": "web_search_20260209", "name": "web_search", "max_uses": 45},
             {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": 15}]
    for _ in range(6):
        resp = _final(client, model=MODEL, max_tokens=32000, thinking={"type": "adaptive"},
                      output_config={"effort": "medium"}, tools=tools, messages=msgs)
        if resp.stop_reason != "pause_turn":
            break
        msgs = msgs[:1] + [{"role": "assistant", "content": resp.content}]
    notes = "\n".join(b.text for b in resp.content if b.type == "text") + cited(msgs, resp)
    out = team.ask(SCHEMA, ("아래 조사 메모를 정해진 모양으로 정리해 주세요. 브랜드 사례·링크는 메모에 있는 것만(지어내지 말 것). "
                            "우리와 맞음(fit)은 교육 브랜드 스티디365가 이 형식으로 배울 거리를 자연스럽게 전할 수 있는 정도.\n\n"
                            f"{ABOUT}\n\n[오늘의 트렌드]\n{tr}\n\n[조사 메모]\n{notes}"), max_tokens=32000)
    for f in out["formats"]:
        f["heat"], f["fit"] = max(1, min(5, f["heat"])), max(1, min(5, f["fit"]))
    out["formats"].sort(key=lambda f: -f["heat"])
    fm = "\n".join(f"- {f['name']} (우리와 맞음 {f['fit']}/5): {f['how']} / 틀: {f['template']}" for f in out["formats"] if f["fit"] >= 3)
    drafts = team.propose((
        "오늘의 밈·트렌드로 스티디365 **기획안 8개**를 내 주세요(완성 글이 아니라 기획안). "
        "(가) 요즘 브랜드들이 많이 쓰는 밈 형식을 우리 식으로 창의적으로 비튼 것 3개 이상(based_on '브랜드 밈', format은 아래 형식 이름 그대로), "
        "(나) [오늘의 트렌드] 중 하나로 우리가 직접 기획한 것 4개 이상(based_on '오늘 트렌드', format은 트렌드 제목 그대로). "
        "선정 기준 1순위는 **우리 교육 콘텐츠로 하기 좋은가**: 밈·트렌드의 구조 자체가 표현·단어·경제 개념을 알려주기 좋은 것(예: 대사 반복 → 외국어 표현 비교, "
        "입장문 → 정중한 거절 표현, 숫자 화제 → 경제 개념). 배울 거리가 억지로 붙는 것·교육과 먼 연예 가십은 빼세요. "
        "그림은 힉스필드로 그려요: 거북이·토끼가 나오는 따뜻한 웹툰풍 장면(사진 합성 아님). 원본 밈의 맛을 살리고 우리 이야기는 한 끗만.\n"
        f"{team.REF_RULE} (여기서 원본 = 그 밈·트렌드의 원래 영상·게시글. 원본 속 인물의 대사·포즈·상황을 거북이·토끼가 그대로 연기)\n\n"
        f"[요즘 브랜드들이 쓰는 밈 형식]\n{fm}\n\n[오늘의 트렌드]\n{tr}"), DRAFT, "기획안 8개")
    out["drafts"], out["reserve"] = meeting(drafts, tr)
    out["notes"] = notes
    print(f"밈 형식 {len(out['formats'])}개 · 우리 기획안 {len(out['drafts'])}개 (예비 {len(out['reserve'])}개)")
    return out


PRICE = json.loads((ROOT / "assets" / "chars" / "higgsfield_price.json").read_text(encoding="utf-8"))
CHARS = json.loads((ROOT / "assets" / "chars" / "higgsfield_refs.json").read_text(encoding="utf-8"))
from draw import HF_RULES as DRAW_RULES  # noqa: E402

DESIGN = {"type": "object", "additionalProperties": False, "required": ["designs"], "properties": {"designs": {"type": "array", "items": {
    "type": "object", "additionalProperties": False, "required": ["id", "style", "characters", "comment", "scenes", "images", "video_clips"],
    "properties": {"id": {"type": "integer"}, "style": {"type": "string", "description": "모든 장 공통 그림 방향 (한국어 2~3문장: 화풍·색감·배경·글자 느낌)"},
                   "characters": {"type": "string", "description": "캐릭터 연출 (한국어): 누가 나오고 어떤 표정·포즈·소품인지 장 흐름대로"},
                   "comment": {"type": "string", "description": "디자이너가 기획자에게 하는 말 (1~2문장: 그림으로 살릴 포인트, 바꾸자는 것)"},
                   "scenes": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["no", "visual", "text_on_image", "prompt"],
                              "properties": {"no": {"type": "integer"},
                                             "visual": {"type": "string", "description": "담당자가 크레딧 쓰기 전에 확인하는 그림 방향 (한국어 2~3문장, 구체적으로: 배경·구도·캐릭터가 어디서 어떤 표정/포즈·소품·글자 위치)"},
                                             "text_on_image": {"type": "string", "description": "그림 위에 얹을 글자 그대로 (짧게, 없으면 빈 문자열) — 그림 자체엔 글자 없음"},
                                             "prompt": {"type": "string", "description": "힉스필드(gpt_image_2_6)에 그대로 넣을 영어 지시문 — 글자 없는 장면 그림, 얹을 글자 자리는 비우게, 규칙대로"}}}},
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


BRIEF = ("title", "based_on", "format", "slot", "kind", "one_line", "why_edu", "hook", "scenes", "lesson", "cast")


def meeting(drafts: list[dict], tr: str, keep: int = 14) -> tuple[list[dict], list[dict]]:
    """기획자 3명 안 → 검수자 점수(걸러냄) → 동료 기획자 보강 의견 → 디자이너(그림·프롬프트·장 수) → 작성 기획자 최종. 회의록을 남김."""
    team.review(drafts, BRIEF, ref=True, extra=f"여기서 원본 = 각 안이 바탕으로 한 밈 형식·트렌드.\n[오늘의 트렌드]\n{tr}")
    alive = [d for d in team.rank(drafts) if d["review"]["verdict"] != "탈락" and d["review"]["edu"] >= 4]
    bm = [d for d in alive if d["based_on"] == "브랜드 밈"][:keep // 2]
    td = [d for d in alive if d["based_on"] != "브랜드 밈"][:keep - len(bm)]
    picked = sorted(bm + td, key=lambda d: -d["review"]["total"])
    reserve = [{k: d.get(k) for k in ("title", "based_on", "format", "slot", "kind", "one_line", "hook", "lesson", "by")} | {"review": d["review"]}
               for d in alive if d not in picked][:8]
    by = {}
    for d in drafts:
        by[d.get("by")] = by.get(d.get("by"), 0) + 1
    print(f"검수: 후보 {len(drafts)}개 ({', '.join(f'{k} {v}' for k, v in by.items())}) → 통과 {len(alive)}개 → 선정 {len(picked)}개")
    notes = team.peers(picked, BRIEF)
    brief = lambda d: {**{k: d[k] for k in ("id", *BRIEF)}, "검수": {k: d["review"][k] for k in ("comment", "fix")}, "동료 의견": notes.get(d["id"], [])}
    ds = {x["id"]: x for x in team.ask(DESIGN, (
        "당신은 스티디365의 **디자이너**입니다. 검수를 통과한 기획안마다 힉스필드로 그릴 그림을 설계하세요. "
        f"캐릭터: 거북이({CHARS['turtle_desc']}), 토끼({CHARS['bunny_desc']}). 따뜻한 웹툰풍 일러스트, 사진 합성 금지, **힉스필드는 글자 없는 장면 그림만**(글자는 편집할 때 위에 얹어요 — 외국어가 정확하게). 장면은 영화 한 컷처럼 장소·빛·소품·표정·구도까지 자세히. "
        "담당자가 크레딧을 쓰기 전에 style·characters·장마다 visual만 읽고 어떤 그림이 나올지 정확히 알 수 있게 쓰세요. "
        f"\n{DRAW_RULES}\n"
        "장면은 기획안 장 구성을 따르되 그림이 필요 없는 장(글자·표만)은 그림 수에서 빼고, 같은 그림을 재활용할 수 있으면 줄여서 비용을 아끼세요. "
        "원본 밈·트렌드 속 인물이 하던 역할·포즈·표정·구도를 거북이·토끼가 그대로 크게 연기하게 그리세요(구석에 작은 장식 X). "
        "기획 의도를 그림으로 더 살릴 아이디어가 있으면 comment로 제안하세요.\n\n"
        f"[기획안 + 검수 + 동료 의견]\n{json.dumps([brief(d) for d in picked], ensure_ascii=False)}"), max_tokens=64000)["designs"]}
    withds = json.dumps([{**brief(d), "작성 기획자": d.get("by"), "디자이너": {k: (ds.get(d["id"]) or {}).get(k, "") for k in ("style", "comment")}} for d in picked], ensure_ascii=False)
    fin = {x["id"]: x for x in team.ask(FINAL, (
        "스티디365 기획 회의 마지막 단계입니다. 기획안마다 **그 안을 쓴 기획자**가 되어, 검수자의 수정 요청·동료 기획자 의견·디자이너 의견 중 좋은 것을 반영해 최종 기획안을 완성하세요. "
        "담당자가 처음 봐도 바로 이해되게 쉬운 말로: one_line은 '무엇을 알려주는 어떤 콘텐츠'인지 한 문장, 장마다 글자는 짧게. "
        "의견을 받아도 원본 밈·트렌드의 잘된 이유(주제·방향·톤·구성·인물 역할)에서 벗어나면 안 돼요. "
        "reply에는 무엇을 받아들여 어떻게 고쳤는지(안 받은 건 이유) 답하세요.\n\n"
        f"{ABOUT}\n\n[기획안 + 검수 + 동료 + 디자이너]\n{withds}"), max_tokens=64000)["plans"]}
    out = []
    for d in picked:
        f, g, r = fin.get(d["id"]) or {}, ds.get(d["id"]) or {}, d["review"]
        texts = {c["no"]: c["text"] for c in f.get("scenes", [])}
        vis = {c["no"]: c for c in g.get("scenes", [])}
        nos = sorted(set(texts) | set(vis)) or [c["no"] for c in d["scenes"]]
        old = {c["no"]: c for c in d["scenes"]}
        scenes = [{"no": n, "text": texts.get(n, (old.get(n) or {}).get("text", "")),
                   **{k: (vis.get(n) or old.get(n) or {}).get(k, "") for k in ("visual", "text_on_image", "prompt")}} for n in nos]
        imgs, clips = max(0, g.get("images", len(scenes))), max(0, g.get("video_clips", 0))
        p = {**d, **{k: v for k, v in f.items() if k not in ("id", "scenes", "reply")}, "scenes": scenes,
             "log": team.log_of(d, notes.get(d["id"], []), f.get("reply", ""), g.get("comment", "")),
             "design": {"style": g.get("style", ""), "characters": g.get("characters", ""), "images": imgs, "video_clips": clips},
             "cost": {"credits": round(imgs * PRICE["image"] + clips * PRICE["video_5s"], 2), "images": imgs, "video_clips": clips,
                      "image": PRICE["image"], "video_5s": PRICE["video_5s"]},
             "score": round(r["total"] / 5), "status": ""}
        out.append(p)
    try:  # 언어 담당자들이 오타·철자·발음·뜻 확인 (기획안 전체 한 번에)
        keys = ("title", "one_line", "hook", "lesson", "scenes", "caption_dir", "threads_dir")
        fixed, lg = team.lang_check([{k: p.get(k) for k in keys} for p in out], "트렌드·밈 기획안들")
        for p, f in zip(out, fixed):
            p.update(f)
            p["log"] = p["log"] + lg
    except Exception as ex:  # noqa: BLE001
        print(f"언어 검수 실패: {ex}")
    return out, reserve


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
        link_previews(bm["formats"])
        for f in bm["formats"]:
            for b in f["brands"]:
                if b.get("post") and b["post"].get("img"):
                    b["preview"] = {"site": "인스타", "text": b["post"].get("caption", ""), "likes": b["post"].get("likes"),
                                    "replies": b["post"].get("comments"), "author": b["name"], "img": b["post"]["img"], "at": b["post"].get("at")}
                elif b.get("url"):
                    b["preview"] = preview(b["url"])
        data["brand_memes"] = {k: bm[k] for k in ("formats", "lessons", "notes", "reserve")}
        data["our_drafts"] = bm["drafts"]
    except Exception as ex:  # noqa: BLE001 — 트렌드 본체는 살림
        print(f"브랜드 밈 실패: {ex}")
    return data


def request(name: str, idx: int, note: str = ""):
    """대시보드 '진행' 버튼 (APPROVE=1): 대기열(make_queue.json)에 승인으로 넣음 → 이 컴퓨터의 Claude 예약 작업(make_art.py)이 힉스필드로 그림."""
    from datetime import datetime, timezone, timedelta
    f = OUT / name
    d = json.loads(f.read_text(encoding="utf-8"))
    pl = d["our_drafts"][idx]
    at = datetime.now(timezone(timedelta(hours=9))).strftime("%Y-%m-%d %H:%M")
    go = __import__("os").environ.get("APPROVE") == "1"
    n = len([c for c in pl.get("scenes", []) if (c.get("prompt") or "").strip() and not c["prompt"].strip().upper().startswith("N/A")])
    credits = round(n * (pl.get("cost") or {}).get("image", 0.75), 2)
    pl["status"], pl["requested"], pl["req_note"] = ("진행 승인 · 곧 그려요" if go else "요청됨"), at, note
    pl.pop("hold", None)
    f.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    q = OUT / "make_queue.json"
    ql = json.loads(q.read_text(encoding="utf-8")) if q.exists() else []
    ql = [x for x in ql if not (x["file"] == name and x["idx"] == idx)]
    ql.append({"file": name, "idx": idx, "title": pl["title"], "kind": pl["kind"], "at": at, "note": note, "done": False,
               "approved": go, "credits": credits, "images": n})
    q.write_text(json.dumps(ql, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"만들기 {'진행 승인' if go else '요청'}: {pl['title']} · 그림 {n}장 · {credits}크레딧")


def _cost(pl: dict):
    n = len([c for c in pl.get("scenes", []) if (c.get("prompt") or "").strip() and not c["prompt"].strip().upper().startswith("N/A")])
    clips = (pl.get("cost") or {}).get("video_clips", 0)
    pl["design"] = {**pl.get("design", {}), "images": n}
    pl["cost"] = {"credits": round(n * PRICE["image"] + clips * PRICE["video_5s"], 2), "images": n, "video_clips": clips,
                  "image": PRICE["image"], "video_5s": PRICE["video_5s"]}


def redesign(name: str, which: str = ""):
    """이미 만든 기획안의 그림 방향(공통 스타일·캐릭터·장마다 그림 설명·얹을 글자·지시문)을 새 기준으로 다시 씀. which = 번호 또는 빈칸(전부)."""
    f = OUT / name
    d = json.loads(f.read_text(encoding="utf-8"))
    idx = [int(which)] if str(which).strip().isdigit() else list(range(len(d.get("our_drafts", []))))
    brief = [{"id": i, **{k: d["our_drafts"][i].get(k) for k in BRIEF}} for i in idx]
    ds = {x["id"]: x for x in team.ask(DESIGN, (
        "당신은 스티디365의 **디자이너**입니다. 아래 기획안마다 힉스필드로 그릴 그림을 설계하세요 (장 구성·장마다 글자는 기획안 그대로). "
        f"캐릭터: 거북이({CHARS['turtle_desc']}), 토끼({CHARS['bunny_desc']}). 따뜻한 웹툰풍 일러스트, 사진 합성 금지, **힉스필드는 글자 없는 장면 그림만**(글자는 위에 얹어요). 장면은 장소·빛·소품·표정·구도까지 자세히. "
        "담당자가 크레딧을 쓰기 전에 style·characters·장마다 visual만 읽고 어떤 그림이 나올지 정확히 알 수 있게 쓰세요. "
        f"comment는 빈 문자열로.\n{DRAW_RULES}\n[기획안]\n{json.dumps(brief, ensure_ascii=False)}"), max_tokens=64000)["designs"]}
    for i in idx:
        g, pl = ds.get(i), d["our_drafts"][i]
        if not g:
            continue
        vis = {c["no"]: c for c in g["scenes"]}
        pl["scenes"] = [{**c, **{k: (vis.get(c["no"]) or {}).get(k, c.get(k, "")) for k in ("visual", "text_on_image", "prompt")}} for c in pl["scenes"]]
        pl["design"] = {**pl.get("design", {}), "style": g["style"], "characters": g["characters"]}
        _cost(pl)
    f.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"그림 방향 다시 씀: {len(ds)}개")


CHAT = {"type": "object", "additionalProperties": False,
        "required": ["summary", "title", "one_line", "hook", "lesson", "caption_dir", "threads_dir", "style", "characters", "scenes"],
        "properties": {"summary": {"type": "string", "description": "무엇을 어떻게 고쳤는지 담당자에게 쉬운 말로 1~2문장"},
                       "title": {"type": "string"}, "one_line": {"type": "string"}, "hook": {"type": "string"}, "lesson": {"type": "string"},
                       "caption_dir": {"type": "string"}, "threads_dir": {"type": "string"},
                       "style": {"type": "string"}, "characters": {"type": "string"},
                       "scenes": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                  "required": ["no", "text", "visual", "text_on_image", "prompt"],
                                  "properties": {"no": {"type": "integer"}, "text": {"type": "string"}, "visual": {"type": "string"},
                                                 "text_on_image": {"type": "string"}, "prompt": {"type": "string"}}}}}}


def chat_edit(name: str, idx: int, request: str):
    """대시보드 기획안 채팅: 담당자 요청대로 기획안·그림 방향을 고침 (그림은 담당자가 '이대로 그리기'를 눌러야 그림)."""
    from draw import now
    f = OUT / name
    d = json.loads(f.read_text(encoding="utf-8"))
    pl = d["our_drafts"][idx]
    cur = {k: pl.get(k) for k in ("title", "one_line", "hook", "lesson", "caption_dir", "threads_dir", "kind", "cast", "slot", "format")}
    cur |= {"style": (pl.get("design") or {}).get("style", ""), "characters": (pl.get("design") or {}).get("characters", ""),
            "scenes": [{k: c.get(k, "") for k in ("no", "text", "visual", "text_on_image", "prompt")} for c in pl.get("scenes", [])]}
    out = team.ask(CHAT, (
        f"스티디365 트렌드·밈 기획안을 담당자가 이렇게 고쳐 달라고 했어요: 「{request}」\n"
        "요청한 부분만 고치고 나머지는 그대로 두세요 (상관없는 장의 prompt는 글자 하나 바꾸지 말 것 — 그대로면 다시 안 그려요). "
        "그림 방향을 고치면 visual(한국어 설명)과 prompt(영어 지시문)를 같이 맞추세요. visual만 읽어도 어떤 그림이 나올지 알 수 있게.\n"
        f"캐릭터: 거북이({CHARS['turtle_desc']}), 토끼({CHARS['bunny_desc']}).\n{DRAW_RULES}\n{ABOUT}\n\n[지금 기획안]\n{json.dumps(cur, ensure_ascii=False)}"),
        effort="medium", max_tokens=32000)
    for k in ("title", "one_line", "hook", "lesson", "caption_dir", "threads_dir"):
        pl[k] = out[k]
    pl["scenes"] = out["scenes"]
    pl["design"] = {**pl.get("design", {}), "style": out["style"], "characters": out["characters"]}
    _cost(pl)
    t = now()[5:]
    pl.setdefault("chat", []).extend([{"who": "담당자", "text": request, "at": t}, {"who": "Claude", "text": out["summary"], "at": t}])
    if pl.get("status") in ("완성", "멈춤"):
        pl["status"] = "고침 · 다시 그리려면 '이대로 그리기'"
    f.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{pl['title']}: {out['summary']}")


if __name__ == "__main__":
    if sys.argv[1] == "sources":
        add_sources(sys.argv[2])
        sys.exit()
    if sys.argv[1] == "request":
        request(sys.argv[2], int(sys.argv[3]), __import__("os").environ.get("NOTE", ""))
        sys.exit()
    f = OUT / sys.argv[1]
    d = json.loads(f.read_text(encoding="utf-8"))
    attach(d, date.fromisoformat(d["date"]))
    f.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
