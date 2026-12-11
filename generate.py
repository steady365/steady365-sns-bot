"""Claude로 슬롯별 시안을 만든다.

- 언어 슬롯(영어·일본어·중국어): 오늘의 표현 카드 1장 + 인스타 캡션 + 쓰레드 글
- 뉴스 슬롯: 웹 검색으로 오늘의 뉴스를 고르고, 롱블랙·뉴닉처럼 쉽고 깊게 풀어낸 4장짜리 캐러셀
경쟁사 분석 결과(research/playbook.json)가 있으면 그 패턴을 근거로 만든다.
"""
import json
from datetime import date
from pathlib import Path

import anthropic

from config import BRAND, MODEL, THEMES, HASHTAGS_BASE, HASHTAGS_LANG

ROOT = Path(__file__).parent
PLAYBOOK = ROOT / "research" / "playbook.json"

REF_FIELDS = {
    "pattern_id": {"type": "string", "description": "참고한 플레이북 패턴 id (플레이북이 없으면 'basic')"},
    "reference_note": {"type": "string", "description": "어떤 잘된 게시물 구조를 왜 참고했는지 한 줄 (검수자용)"},
}
LANG_ITEM = {
    "type": "object", "additionalProperties": False,
    "required": ["hook", "expression", "reading", "pron_ko", "meaning", "example", "example_ko", "tip",
                 "ig_caption", "threads_text", "extra_hashtags", *REF_FIELDS],
    "properties": {
        "hook": {"type": "string", "description": "카드 사진 위 2줄 제목 겸 캡션 첫 줄. 스크롤을 멈추게. 각 줄 13자 이내, 두 줄은 \n으로 나눔"},
        "expression": {"type": "string", "description": "카드에 크게 들어갈 외국어 표현. 짧을수록 좋음 (영어 최대 28자, 일본어·중국어 최대 12자)"},
        "reading": {"type": "string", "description": "일본어는 히라가나 읽기, 중국어는 병음, 영어는 빈 문자열"},
        "pron_ko": {"type": "string", "description": "표현의 한글 발음 표기 (예: 롱 타임 노 씨!)"},
        "meaning": {"type": "string", "description": "자연스러운 한국어 뜻 (최대 25자)"},
        "example": {"type": "string", "description": "짧은 외국어 예문 (최대 70자)"},
        "example_ko": {"type": "string", "description": "예문의 자연스러운 한국어 번역"},
        "tip": {"type": "string", "description": "언제·어떻게 쓰는지 한 줄 팁 (최대 45자)"},
        "ig_caption": {"type": "string", "description": "인스타 캡션 본문(첫 줄은 hook). 해시태그 제외. 400~700자"},
        "threads_text": {"type": "string", "description": "쓰레드 글. 해시태그 없이 대화하듯. 380자 이하"},
        "extra_hashtags": {"type": "array", "items": {"type": "string"}, "description": "추가 해시태그 4~6개"},
        **REF_FIELDS,
    },
}
NEWS_ITEM = {
    "type": "object", "additionalProperties": False,
    "required": ["hook", "headline", "subhead", "source_name", "source_url", "what", "why", "takeaway",
                 "en_sentence", "en_sentence_ko", "key_expression", "key_meaning",
                 "ig_caption", "threads_text", "extra_hashtags", *REF_FIELDS],
    "properties": {
        "hook": {"type": "string", "description": "캡션 첫 줄 훅 (30자 이내)"},
        "headline": {"type": "string", "description": "표지 제목. 궁금하게 만드는 한국어 한 문장 (26자 이내)"},
        "subhead": {"type": "string", "description": "표지 부제 (40자 이내)"},
        "source_name": {"type": "string", "description": "원문 매체 이름"},
        "source_url": {"type": "string", "description": "원문 기사 URL (리서치에서 확인한 것만)"},
        "what": {"type": "string", "description": "무슨 일이야? 쉬운 말로 사실만 (180자 이내)"},
        "why": {"type": "string", "description": "왜 중요해? 맥락과 의미 — 롱블랙처럼 한 단계 깊게 (200자 이내)"},
        "takeaway": {"type": "string", "description": "나에게 주는 한 줄 인사이트 (60자 이내)"},
        "en_sentence": {"type": "string", "description": "기사 내용을 담은 자연스러운 영어 한 문장 (120자 이내, 직접 작성)"},
        "en_sentence_ko": {"type": "string"},
        "key_expression": {"type": "string", "description": "그 문장에서 배울 핵심 영어 표현 (24자 이내)"},
        "key_meaning": {"type": "string", "description": "핵심 표현의 뜻과 쓰임 (40자 이내)"},
        "ig_caption": {"type": "string", "description": "인스타 캡션(첫 줄은 hook). 해시태그 제외. 500~900자, 마지막 줄에 출처 표기"},
        "threads_text": {"type": "string", "description": "쓰레드 글. 핵심만 대화하듯, 질문으로 마무리. 450자 이하"},
        "extra_hashtags": {"type": "array", "items": {"type": "string"}},
        **REF_FIELDS,
    },
}


S = {"type": "string"}
SCRIPT_FIELDS = {
    "film_script": {"type": "array", "description": "사람이 직접 찍는 버전의 대본 4~8컷 (실제 사람·상황이 보일수록 잘 터짐)",
                    "items": {"type": "object", "additionalProperties": False, "required": ["time", "shot", "line", "caption"],
                              "properties": {"time": {"type": "string", "description": "예: 0~2초"},
                                             "shot": {"type": "string", "description": "누가 어디서 무엇을 하는 장면인지"},
                                             "line": {"type": "string", "description": "말하는 대사 (외국어면 한글 발음 병기)"},
                                             "caption": {"type": "string", "description": "화면 자막"}}}},
    "film_notes": {"type": "string", "description": "촬영 팁: 등장인물, 장소, 소품, 분위기 음악 종류 (2~3줄)"},
}
LANG_REEL = {
    "type": "object", "additionalProperties": False,
    "required": ["hook", "situation", "textbook", "expression", "reading", "pron_ko", "meaning", "example", "example_ko",
                 "tip", "cover_text", *SCRIPT_FIELDS, "ig_caption", "threads_text", "extra_hashtags", *REF_FIELDS],
    "properties": {
        "hook": {"type": "string", "description": "첫 1.5초 화면 큰 글씨. 스크롤을 멈추게 (18자 이내). 예: '이 말 하면 일본인 놀라요'"},
        "situation": {"type": "string", "description": "📍상황 한 줄. 구체적인 사람·장소 (30자 이내)"},
        "textbook": {"type": "string", "description": "한국인이 흔히 쓰는 교과서식·틀린 표현 (외국어). 비교 구도가 아니면 빈 문자열"},
        "expression": {"type": "string", "description": "정답 표현(외국어). 짧게 (영어 28자, 일본어·중국어 14자 이내)"},
        "reading": {"type": "string", "description": "일본어 히라가나 / 중국어 병음 / 영어는 빈 문자열"},
        "pron_ko": {"type": "string", "description": "한글 발음"},
        "meaning": {"type": "string", "description": "한국어 뜻 (20자 이내)"},
        "example": {"type": "string", "description": "짧은 대화 예문 (외국어, 60자 이내)"},
        "example_ko": S,
        "tip": {"type": "string", "description": "마지막 한 줄 팁 (35자 이내)"},
        "cover_text": {"type": "string", "description": "영상 내내 위 검은 띠에 고정되는 2줄 제목(=커버). '첫 줄\n둘째 줄', 각 12자 이내. 둘째 줄은 노란색 — 반전·결과를 둘째 줄에. 예: '일본어 못하는데\n쇼핑은 하고 싶을 때'"},
        **SCRIPT_FIELDS,
        "ig_caption": {"type": "string", "description": "릴스 캡션. 짧게 (한 줄 리액션 + 표현 + 저장 유도 + 부드러운 안내, 200자 이내). 해시태그 제외"},
        "threads_text": {"type": "string", "description": "쓰레드 글. 대화하듯 자연스럽게 마무리 (억지 질문·댓글 유도 금지). 300자 이하"},
        "extra_hashtags": {"type": "array", "items": S},
        **REF_FIELDS,
    },
}
LANG_CAROUSEL = {
    "type": "object", "additionalProperties": False,
    "required": ["hook", "cover_title", "cover_sub", "items", "closing", "ig_caption", "threads_text", "extra_hashtags", *REF_FIELDS],
    "properties": {
        "hook": {"type": "string", "description": "캡션 첫 줄 훅 (30자 이내)"},
        "cover_title": {"type": "string", "description": "사진 표지 왼쪽 아래 2줄 제목. 구체적 상황 + 궁금증, 두 줄은 \n으로 (예: '야쿠자에게 잡혔을 때\n필요한 일본어', 각 줄 12자 이내)"},
        "cover_sub": {"type": "string", "description": "표지 부제 (28자 이내)"},
        "items": {"type": "array", "description": "한 장에 하나씩, 정확히 4개",
                  "items": {"type": "object", "additionalProperties": False,
                            "required": ["situation", "expression", "reading", "pron_ko", "meaning", "note"],
                            "properties": {"situation": {"type": "string", "description": "이럴 때 (16자 이내)"},
                                           "expression": {"type": "string", "description": "외국어 문장 (일본어·중국어 20자, 영어 40자 이내)"},
                                           "reading": {"type": "string", "description": "히라가나/병음, 영어는 빈 문자열"},
                                           "pron_ko": S, "meaning": {"type": "string", "description": "뜻 (24자 이내)"},
                                           "note": {"type": "string", "description": "뉘앙스·주의 한 줄 (30자 이내)"}}}},
        "closing": {"type": "string", "description": "마지막 장 한 줄 (저장·공유 유도, 30자 이내)"},
        "ig_caption": {"type": "string", "description": "캡션(첫 줄은 hook). 해시태그 제외. 200~450자"},
        "threads_text": {"type": "string", "description": "쓰레드 글, 자연스럽게 마무리 (억지 질문·댓글 유도 금지). 350자 이하"},
        "extra_hashtags": {"type": "array", "items": S},
        **REF_FIELDS,
    },
}
NEWS_REEL = {
    "type": "object", "additionalProperties": False,
    "required": ["hook", "headline", "beats", "takeaway", "source_name", "source_url", "en_sentence", "en_sentence_ko",
                 "key_expression", "key_meaning", "cover_text", *SCRIPT_FIELDS, "ig_caption", "threads_text", "extra_hashtags", *REF_FIELDS],
    "properties": {
        "hook": {"type": "string", "description": "첫 1.5초 화면 문구 (18자 이내)"},
        "headline": {"type": "string", "description": "무슨 뉴스인지 한 문장 (26자 이내)"},
        "beats": {"type": "array", "items": S, "description": "정확히 3개. 사실→맥락→의미 순서, 각 40자 이내"},
        "takeaway": {"type": "string", "description": "나에게 주는 한 줄 (30자 이내)"},
        "source_name": S, "source_url": {"type": "string", "description": "리서치 메모에 있는 URL만"},
        "en_sentence": {"type": "string", "description": "기사 내용 영어 한 문장 (90자 이내, 직접 작성)"},
        "en_sentence_ko": S, "key_expression": {"type": "string", "description": "en_sentence 안에 그대로 들어 있는 표현"},
        "key_meaning": {"type": "string", "description": "뜻과 쓰임 (30자 이내)"},
        "cover_text": {"type": "string", "description": "영상 내내 위에 고정되는 2줄 제목(=커버). '첫 줄\n둘째 줄', 각 12자 이내, 둘째 줄이 노란 강조"},
        **SCRIPT_FIELDS,
        "ig_caption": {"type": "string", "description": "캡션 300~600자, 마지막 줄 출처. 해시태그 제외"},
        "threads_text": {"type": "string", "description": "쓰레드 글, 자연스럽게 마무리 (억지 질문·댓글 유도 금지). 400자 이하"},
        "extra_hashtags": {"type": "array", "items": S},
        **REF_FIELDS,
    },
}

# 형식별 제작 원칙 (docs/format-strategy.md — 경쟁 계정 6,153개 게시물 분석)
FORMAT_GUIDE = {
    "reel": ("[릴스 원칙] 릴스는 '새 사람에게 퍼지는 한 방'입니다. 좋아요 10만+ 게시물의 91%가 릴스였고, 터진 릴스는 모두 "
             "'구체적인 사람 + 상황'이 보였습니다(외국인이 교과서를 꼽주는 POV, 현지인과의 대화, 오해 표현 경고, A vs B 비교 퀴즈, 덕질 한 줄). "
             "첫 1.5초 훅에서 상황이나 반전을 던지고, 정답 공개를 늦추고, 캡션은 짧게(잘된 릴스 캡션 중간값 50~90자). "
             "자동 영상은 잘된 레터박스형 릴스 구성(위에 2줄 제목 고정, 가운데 실사 화면, 아래 자막)으로 '상황 → (교과서식) → 원어민 표현 → 예문 → 저장' 순서, 15~25초입니다. 자막으로 읽히니 situation·meaning·example_ko는 짧게 끊어 쓰세요. "
             "film_script는 사람이 직접 찍을 때 쓸 더 강한 상황극 버전입니다."),
    "carousel": ("[캐러셀 원칙] 캐러셀은 '저장해 둘 가치'와 해시태그 검색 노출 담당입니다(#일본어공부 인기 게시물의 98%가 캐러셀). "
                 "잘된 예: '야쿠자에게 잡혔을 때 생존 일본어', '일본에서 환불받는 법', '마라탕 먹을 때 무조건 쓰는 표현' — "
                 "구체적이고 웃긴 상황 하나에 실전 문장 4개. 표지에서 상황을, 각 장에 한 문장씩."),
    "card": ("[카드 원칙] 영어 단일 이미지는 좋아요 중간값이 가장 높은 형식(946)입니다. 잘된 예는 '이거 한 장으로 끝' 정리형 — "
             "헷갈리는 걸 한 장에 정리해 저장하게 만드는 것. 표현 하나를 확실히 각인시키세요."),
}


def wrap(item: dict) -> dict:
    return {"type": "object", "additionalProperties": False, "required": ["candidates"],
            "properties": {"candidates": {"type": "array", "items": item}}}


def theme_for(lang: str, today: date) -> str:
    themes = THEMES[lang]
    return themes[today.toordinal() % len(themes)]


AD_INSIGHTS = ROOT / "research" / "ad_insights.json"


def ad_text() -> str:
    """광고 라이브러리에서 오래 살아남은 경쟁사 광고의 교훈 (훅·각도 참고용)."""
    if not AD_INSIGHTS.exists():
        return ""
    ads = json.loads(AD_INSIGHTS.read_text(encoding="utf-8"))
    return "\n[경쟁사 광고 라이브러리에서 오래 살아남은 소재의 교훈 — 훅·각도에 참고 (광고 문구처럼 팔지는 말 것)]\n" + \
        "\n".join(f"- {x}" for x in ads["lessons"])


def playbook_text(slot_label: str, fmt: str = "") -> str:
    video = ""
    if fmt == "reel" and PLAYBOOK.exists():
        video = "\n[분석에서 나온 릴스 구성 가이드]\n" + json.loads(PLAYBOOK.read_text(encoding="utf-8")).get("video_guide", "")
    return _playbook_text(slot_label) + video + design_text(fmt) + ad_text()


DESIGN = ROOT / "research" / "design_playbook.json"


def design_text(fmt: str) -> str:
    """잘된 게시물 화면을 직접 보고 뽑은 형식별 제목·구성 규칙 (research/design_analyze.py가 매주 갱신)."""
    if not DESIGN.exists():
        return ""
    want = {"card": "image"}.get(fmt, fmt)
    for r in json.loads(DESIGN.read_text(encoding="utf-8"))["formats"]:
        if r["format"] == want:
            lines = ["[잘된 게시물 화면 분석 — 제목·구성 규칙]", f"- 화면: {r['layout']}",
                     *[f"- 제목: {x}" for x in r["title_rules"]], *[f"- 구성: {x}" for x in r["structure"]],
                     *[f"- 피할 것: {x}" for x in r["avoid"]]]
            return "\n" + "\n".join(lines) + "\n"
    return ""


def _playbook_text(slot_label: str) -> str:
    if not PLAYBOOK.exists():
        return ("(경쟁사 분석 플레이북 준비 중) 기본 원칙: 첫 줄에서 '틀리기 쉬운 것·몰랐던 것'으로 궁금증을 만들고, "
                "저장하고 싶게 정보 밀도를 높이고, 자연스럽게 끝낸다 ('여러분이라면 ~?' 같은 억지 질문 금지). pattern_id는 'basic'.")
    pb = json.loads(PLAYBOOK.read_text(encoding="utf-8"))
    guide = pb["slot_guides"].get(slot_label, {})
    pats = [p for p in pb["patterns"] if slot_label in p["best_for"] or p["id"] in guide.get("pattern_ids", [])]
    lines = ["[경쟁사 레퍼런스 분석에서 나온 플레이북 — 반드시 이 패턴 중 하나를 골라 구조를 가져오세요]",
             *[f"- 인사이트: {s}" for s in pb["summary"][:5]],
             f"- 이 슬롯 방향: {guide.get('angle', '')}",
             *[f"- 훅 규칙: {x}" for x in guide.get("hook_rules", [])],
             *[f"- 캡션 규칙: {x}" for x in guide.get("caption_rules", [])],
             *[f"- 피할 것: {x}" for x in guide.get("avoid", [])], "패턴:"]
    for p in pats[:8]:
        lines.append(f"  · {p['id']} — {p['name']}: {p['description']} (훅 예: {' / '.join(p['hook_examples'][:2])})")
    return "\n".join(lines)


def _system() -> str:
    return (f"당신은 {BRAND['name']}의 SNS 콘텐츠 에디터입니다.\n서비스 소개: {BRAND['description']}\n말투: {BRAND['tone']}\n"
            "목표는 단순 게시가 아니라 브랜드를 널리 알리는 것 — 저장·공유·댓글이 나오게 만드세요. "
            "정확성이 가장 중요합니다. 실제 원어민이 쓰는 표현만, 뜻·예문·읽기를 틀리지 않게 쓰세요. "
            "다른 계정의 문구를 베끼지 말고 구조만 참고하세요. 특정 작품 대사를 그대로 인용하지 마세요. "
            "정치·종교·성별 갈등 등 논란 소재는 쓰지 않습니다.")


VISUAL_REFS = ROOT / "research" / "visual_refs.json"


def ref_options(group: str, fmt: str, k: int = 6) -> list[dict]:
    """오늘 시안이 따라 할 실제 잘된 게시물 후보 (research/visual_scan.py가 화면을 보고 분류한 것)."""
    if not VISUAL_REFS.exists():
        return []
    refs = json.loads(VISUAL_REFS.read_text(encoding="utf-8"))
    want = {"card": ["image", "carousel"], "carousel": ["carousel"], "reel": ["reel"]}[fmt]
    ok = [r for r in refs if r["format"] in want and r["automatable"] != "어려움"
          and (fmt != "reel" or r["people"] != "얼굴 나옴")]
    if group == "뉴스":  # 뉴스는 노래·춤 애니 말고 글씨·사진·AI 화면 위주
        ok = [r for r in ok if r["production"] in ("텍스트·모션그래픽", "실사 풍경·사물", "AI 생성 이미지·영상", "화면 녹화")
              and not any(w in r["structure"] for w in ("가사", "노래", "춤"))]
    rank = lambda r: (r["format"] != want[0], -min(r.get("x_median") or 1, 30) * 3000 - (r.get("like_count") or 0))
    mine = sorted([r for r in ok if r["group"] == group], key=rank)
    rest = sorted([r for r in ok if r["group"] != group], key=rank)
    out, per = [], {}
    for r in mine + rest:  # 한 계정은 2개까지만 — 여러 계정의 방식을 섞어 보게
        if per.get(r["username"], 0) < 2:
            out.append(r); per[r["username"]] = per.get(r["username"], 0) + 1
        if len(out) >= k:
            break
    return out


def ref_text(opts: list[dict]) -> str:
    if not opts:
        return ""
    lines = ["[오늘 따라 할 실제 잘된 게시물 — 시안마다 서로 다른 것 하나를 골라 ref_id에 넣고, 그 화면 구성·장 순서를 그대로 따르세요. 문구는 베끼지 마세요]"]
    for r in opts:
        x = f", 계정 평균의 {r['x_median']}배" if r.get("x_median") else ""
        lines.append(f"- ref_id {r['id']}: {r['username']} ({r['group']}·{r['format']}·좋아요 {r.get('like_count') or 0:,}{x}) "
                     f"/ 제작: {r.get('production', '-')}, 사람: {r.get('people', '-')} / 화면: {r.get('layout', '-')} / 구성: {r.get('structure', '-')} / 가져올 것: {r.get('borrow', '-')}")
    return "\n".join(lines) + "\n"


def with_ref(item: dict, opts: list[dict]) -> dict:
    if not opts:
        return item
    item = json.loads(json.dumps(item))
    item["properties"].update({
        "ref_id": {"type": "string", "enum": [r["id"] for r in opts], "description": "따라 한 레퍼런스 ref_id"},
        "ref_borrowed": {"type": "string", "description": "레퍼에서 그대로 가져온 구조 (검수자용, 한 문장)"},
        "ref_changed": {"type": "string", "description": "우리 서비스에 맞게 바꾼 점 (검수자용, 한 문장)"}})
    item["required"] = item["required"] + ["ref_id", "ref_borrowed", "ref_changed"]
    return item


def attach_ref(c: dict, opts: list[dict]):
    r = next((r for r in opts if r["id"] == c.get("ref_id")), None)
    if r:
        c["ref"] = {k: r.get(k) for k in ("id", "username", "group", "format", "like_count", "x_median", "permalink",
                                          "production", "people", "layout", "structure", "duration")}


def _call(prompt: str, schema: dict, n: int) -> list[dict]:
    client = anthropic.Anthropic()
    resp = client.beta.messages.create(
        model=MODEL, max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        thinking={"type": "adaptive"},
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": schema}},
        system=_system(), messages=[{"role": "user", "content": prompt}],
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError(f"Claude가 생성을 거절했습니다: {resp.stop_details}")
    if resp.stop_reason == "max_tokens":
        raise RuntimeError("응답이 max_tokens에서 잘렸습니다.")
    return json.loads(next(b.text for b in resp.content if b.type == "text"))["candidates"][:n]


def generate_lang(today: date, lang: str, recent: list[str], n: int = 3, fmt: str = "card", opts: list[dict] | None = None, hint: str = "") -> list[dict]:
    theme = theme_for(lang, today)
    opts = ref_options(lang, fmt) if opts is None else opts
    what = {"card": "표현 카드 1장", "reel": "세로 릴스(15~25초)", "carousel": "6장짜리 캐러셀(표지 + 문장 4장 + 마무리)"}[fmt]
    prompt = (
        f"오늘({today.isoformat()}) 올릴 {lang} {what} 시안을 정확히 {n}개 만들어 주세요. "
        "담당자가 하나를 골라 게시하므로 시안마다 표현과 훅, 참고 패턴을 서로 다르게 하세요.\n"
        f"- 주제: {theme}\n- 최근에 이미 쓴 표현(겹치지 않게): {', '.join(recent[-60:]) or '(없음)'}\n\n"
        f"{FORMAT_GUIDE[fmt]}\n\n{ref_text(opts)}\n{playbook_text(lang, fmt)}\n\n"
        "인스타 캡션: hook으로 시작 → 핵심 → 저장/공유를 부르는 한 줄 → "
        f"'매일 이런 표현을 카톡으로 받아보고 싶다면 프로필 링크에서 {BRAND['name']}를 만나보세요' 같은 부드러운 안내.\n"
        "쓰레드 글: 더 가볍고 대화하듯. '여러분이라면 몇 번째?' 같은 억지 질문·댓글 유도로 끝내지 말고, 정보나 공감 한 줄로 자연스럽게 마무리하세요."
        + (f"\n\n[담당자 요청 — 가장 우선해서 따르세요]\n{hint}" if hint else "")
    )
    schema = {"card": LANG_ITEM, "reel": LANG_REEL, "carousel": LANG_CAROUSEL}[fmt]
    out = []
    for c in _call(prompt, wrap(with_ref(schema, opts)), n):
        attach_ref(c, opts)
        c.update(language=lang, theme=theme, format=fmt, hashtags=_hashtags(lang, c.pop("extra_hashtags")))
        if fmt == "carousel":  # 목록·히스토리용 대표 표현
            c["expression"], c["meaning"] = c["cover_title"], c["cover_sub"]
        c["threads_text"] = c["threads_text"][:500]
        out.append(c)
    return out


def research_news(today: date, recent: list[str]) -> str:
    """웹 검색으로 오늘 다룰 만한 뉴스 후보를 조사한다 (출처 URL 포함 메모)."""
    client = anthropic.Anthropic()
    messages = [{"role": "user", "content": (
        f"오늘은 {today.isoformat()}입니다. 최근 24~48시간 뉴스 중 한국 2030 직장인이 궁금해할 "
        "경제(금리·환율·주식·물가·월급), 부동산(집값·청약·전월세·대출), AI 트렌드(새 서비스·일자리·빅테크) 뉴스 후보 5개를 "
        "웹 검색으로 찾아 주세요. 세 분야가 고르게 섞이게 하고, 내 돈·내 일에 어떤 영향이 있는지 말할 수 있는 뉴스를 고르세요. "
        "정치·사건사고·전쟁·재난·특정인 비방은 제외. 국내·해외 매체 모두 좋아요(영어 문장은 나중에 직접 씁니다).\n"
        f"최근에 이미 다룬 주제(제외): {', '.join(recent[-20:]) or '(없음)'}\n"
        "후보마다: 제목, 매체, 날짜, URL, 핵심 사실 3줄, 왜 흥미로운지 1줄. 기사에서 확인한 사실만 쓰세요.")}]
    for _ in range(6):
        resp = client.messages.create(
            model=MODEL, max_tokens=12000, thinking={"type": "adaptive"},
            tools=[{"type": "web_search_20260209", "name": "web_search", "max_uses": 8}],
            messages=messages,
        )
        if resp.stop_reason == "pause_turn":
            messages.append({"role": "assistant", "content": resp.content})
            continue
        break
    return "\n".join(b.text for b in resp.content if b.type == "text")


def generate_news(today: date, recent: list[str], n: int = 3, fmt: str = "carousel", opts: list[dict] | None = None, hint: str = "") -> list[dict]:
    brief = research_news(today, recent)
    opts = ref_options("뉴스", fmt) if opts is None else opts
    if fmt == "reel":
        shape = ("세로 릴스(20~30초) 시안. 구성: 훅 → 헤드라인 → 3단 설명(beats: 사실→맥락→의미) → 한 줄 인사이트 → "
                 "영어로 한 줄(원어민 음성) → 핵심 표현. 잘된 뉴스 릴스는 '사람 한 명'의 이야기와 얼굴이 보였어요 "
                 "(theSkimm 인터뷰 42만). 뉴스 속 인물 한 명에 초점을 맞추세요.\n" + FORMAT_GUIDE["reel"])
    else:
        shape = ("캐러셀 시안. 구성: 표지(headline·subhead) → 무슨 일이야?(what) → 왜 중요해?(why·takeaway) → "
                 "영어로 한 줄(en_sentence·key_expression). 잘된 뉴스 캐러셀은 사람 한 명의 이야기(롱블랙), 세대 트렌드(캐릿)였어요.")
    prompt = (
        f"아래 리서치 메모에서 서로 다른 뉴스 {n}개를 골라, '오늘의 뉴스' {shape}\n시안을 {n}개 만들어 주세요.\n"
        "톤: 롱블랙·뉴닉처럼 — 어려운 뉴스를 친구에게 설명하듯 쉽게, 하지만 '왜 중요한지'는 한 단계 깊게. "
        "사실은 리서치 메모에 있는 것만 쓰고, source_url도 메모에 있는 URL만 쓰세요. 기사 문장을 그대로 옮기지 말고 직접 쓰세요.\n\n"
        f"{ref_text(opts)}\n{playbook_text('뉴스', fmt)}\n\n[리서치 메모]\n{brief}"
        + (f"\n\n[담당자 요청 — 가장 우선해서 따르세요. 지정한 뉴스 주제가 메모에 없으면 확인된 사실만 짧게 쓰세요]\n{hint}" if hint else "")
    )
    out = []
    for c in _call(prompt, wrap(with_ref(NEWS_REEL if fmt == "reel" else NEWS_ITEM, opts)), n):
        attach_ref(c, opts)
        c.update(language="뉴스", theme="오늘의 뉴스", format=fmt, expression=c["headline"],
                 meaning=c.get("subhead") or c["takeaway"], hashtags=_hashtags("뉴스", c.pop("extra_hashtags")))
        c["threads_text"] = c["threads_text"][:500]
        out.append(c)
    return out


def _hashtags(lang: str, extra: list[str]) -> list[str]:
    tags = []
    for t in HASHTAGS_BASE + HASHTAGS_LANG[lang] + extra:
        t = "#" + t.lstrip("#").replace(" ", "")
        if t not in tags:
            tags.append(t)
    return tags[:15]
