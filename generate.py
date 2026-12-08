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
        "hook": {"type": "string", "description": "캡션 첫 줄 훅 (스크롤을 멈추게, 30자 이내)"},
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


def playbook_text(slot_label: str) -> str:
    return _playbook_text(slot_label) + ad_text()


def _playbook_text(slot_label: str) -> str:
    if not PLAYBOOK.exists():
        return ("(경쟁사 분석 플레이북 준비 중) 기본 원칙: 첫 줄에서 '틀리기 쉬운 것·몰랐던 것'으로 궁금증을 만들고, "
                "저장하고 싶게 정보 밀도를 높이고, 댓글로 답하고 싶은 질문으로 끝낸다. pattern_id는 'basic'.")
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


def generate_lang(today: date, lang: str, recent: list[str], n: int = 3) -> list[dict]:
    theme = theme_for(lang, today)
    prompt = (
        f"오늘({today.isoformat()}) 올릴 {lang} 게시물 시안을 정확히 {n}개 만들어 주세요. "
        "담당자가 하나를 골라 게시하므로 시안마다 표현과 훅, 참고 패턴을 서로 다르게 하세요.\n"
        f"- 주제: {theme}\n- 최근에 이미 쓴 표현(겹치지 않게): {', '.join(recent[-60:]) or '(없음)'}\n\n"
        f"{playbook_text(lang)}\n\n"
        "인스타 캡션: hook → 표현과 뜻 → 예문과 해석 → 쓰임 팁 → 저장/공유를 부르는 한 줄 → "
        f"'매일 이런 표현을 카톡으로 받아보고 싶다면 프로필 링크에서 {BRAND['name']}를 만나보세요' 같은 부드러운 안내.\n"
        "쓰레드 글: 더 가볍고 대화하듯, 질문으로 끝내서 댓글을 유도하세요."
    )
    out = []
    for c in _call(prompt, wrap(LANG_ITEM), n):
        c.update(language=lang, theme=theme, hashtags=_hashtags(lang, c.pop("extra_hashtags")))
        c["threads_text"] = c["threads_text"][:500]
        out.append(c)
    return out


def research_news(today: date, recent: list[str]) -> str:
    """웹 검색으로 오늘 다룰 만한 뉴스 후보를 조사한다 (출처 URL 포함 메모)."""
    client = anthropic.Anthropic()
    messages = [{"role": "user", "content": (
        f"오늘은 {today.isoformat()}입니다. 최근 24~48시간의 해외·국내 뉴스 중 '롱블랙·뉴닉' 독자가 좋아할 만한 "
        "비즈니스·테크·트렌드·문화·라이프스타일 뉴스 후보 5개를 웹 검색으로 찾아 주세요. "
        "정치·사건사고·전쟁·재난·특정인 비방은 제외. 영어권 매체 기사를 우선하세요(영어 학습과 연결하기 위해).\n"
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


def generate_news(today: date, recent: list[str], n: int = 3) -> list[dict]:
    brief = research_news(today, recent)
    prompt = (
        f"아래 리서치 메모에서 서로 다른 뉴스 {n}개를 골라, '오늘의 뉴스' 캐러셀 시안을 {n}개 만들어 주세요.\n"
        "톤: 롱블랙·뉴닉처럼 — 어려운 뉴스를 친구에게 설명하듯 쉽게, 하지만 '왜 중요한지'는 한 단계 깊게. "
        "캐러셀 구성: 표지(headline·subhead) → 무슨 일이야?(what) → 왜 중요해?(why·takeaway) → 영어로 한 줄(en_sentence·key_expression). "
        "사실은 리서치 메모에 있는 것만 쓰고, source_url도 메모에 있는 URL만 쓰세요. 기사 문장을 그대로 옮기지 말고 직접 쓰세요.\n\n"
        f"{playbook_text('뉴스')}\n\n[리서치 메모]\n{brief}"
    )
    out = []
    for c in _call(prompt, wrap(NEWS_ITEM), n):
        c.update(language="뉴스", theme="오늘의 뉴스", expression=c["headline"], meaning=c["subhead"],
                 hashtags=_hashtags("뉴스", c.pop("extra_hashtags")))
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
