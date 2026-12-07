"""Claude로 오늘의 콘텐츠(카드 문구 + 인스타 캡션 + 쓰레드 글)를 만든다."""
import json
from datetime import date

import anthropic

from config import BRAND, MODEL, THEMES, WEEKDAY_LANG, HASHTAGS_BASE, HASHTAGS_LANG

ITEM = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "expression", "reading", "pron_ko", "meaning", "example", "example_ko",
        "tip", "ig_caption", "threads_text", "extra_hashtags",
    ],
    "properties": {
        "expression": {"type": "string", "description": "카드에 크게 들어갈 외국어 표현. 짧을수록 좋음 (영어 최대 28자, 일본어·중국어 최대 12자)"},
        "reading": {"type": "string", "description": "일본어는 히라가나 읽기, 중국어는 병음, 영어는 빈 문자열"},
        "pron_ko": {"type": "string", "description": "표현의 한글 발음 표기 (예: 롱 타임 노 씨!)"},
        "meaning": {"type": "string", "description": "자연스러운 한국어 뜻 (최대 25자)"},
        "example": {"type": "string", "description": "짧은 외국어 예문 (최대 70자)"},
        "example_ko": {"type": "string", "description": "예문의 자연스러운 한국어 번역"},
        "tip": {"type": "string", "description": "언제·어떻게 쓰는지 한 줄 팁 (최대 45자)"},
        "ig_caption": {"type": "string", "description": "인스타그램 캡션 본문. 해시태그 제외. 줄바꿈 포함 400~700자"},
        "threads_text": {"type": "string", "description": "쓰레드 글. 해시태그 없이 대화하듯. 반드시 380자 이하"},
        "extra_hashtags": {
            "type": "array", "items": {"type": "string"},
            "description": "주제에 맞는 추가 해시태그 4~6개, '#' 포함, 띄어쓰기 없음",
        },
    },
}
SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["candidates"],
    "properties": {"candidates": {"type": "array", "items": ITEM,
                                  "description": "서로 다른 표현·다른 훅으로 만든 시안 후보들"}},
}


def todays_plan(today: date) -> tuple[str, str]:
    lang = WEEKDAY_LANG[today.weekday()]
    themes = THEMES[lang]
    theme = themes[(today.toordinal() // 7) % len(themes)]
    return lang, theme


def generate(today: date, recent_expressions: list[str], n: int = 3) -> list[dict]:
    lang, theme = todays_plan(today)
    client = anthropic.Anthropic()

    system = (
        f"당신은 {BRAND['name']}의 SNS 콘텐츠 에디터입니다.\n"
        f"서비스 소개: {BRAND['description']}\n"
        f"말투: {BRAND['tone']}\n"
        "정확성이 가장 중요합니다. 실제 원어민이 쓰는 표현만, 뜻·예문·읽기(후리가나·병음)를 틀리지 않게 쓰세요. "
        "특정 작품의 대사를 그대로 인용하지 말고 그 장르에서 흔히 쓰는 표현을 고르세요. "
        "정치·종교·성별 갈등 등 논란이 될 만한 소재는 쓰지 않습니다."
    )
    avoid = ", ".join(recent_expressions[-60:]) or "(없음)"
    prompt = (
        f"오늘({today.isoformat()}) 올릴 게시물 시안을 정확히 {n}개 만들어 주세요. "
        "담당자가 이 중 하나를 골라 게시하므로, 시안마다 표현과 첫 줄 훅을 서로 다르게 하세요.\n"
        f"- 언어: {lang}\n- 주제: {theme}\n"
        f"- 최근에 이미 쓴 표현(겹치지 않게): {avoid}\n\n"
        "인스타 캡션 구성: 첫 줄은 스크롤을 멈추게 하는 짧은 훅 → 표현과 뜻 → 예문과 해석 → 쓰임 팁 → "
        f"마지막에 '매일 이런 표현을 카톡으로 받아보고 싶다면 프로필 링크에서 {BRAND['name']}를 만나보세요' 같은 부드러운 안내 한 줄.\n"
        "쓰레드 글: 같은 표현을 더 가볍고 대화하듯, 질문으로 끝내서 댓글을 유도하세요."
    )

    response = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        thinking={"type": "adaptive"},
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
        system=system,
        messages=[{"role": "user", "content": prompt}],
    )
    if response.stop_reason == "refusal":
        raise RuntimeError(f"Claude가 생성을 거절했습니다: {response.stop_details}")
    if response.stop_reason == "max_tokens":
        raise RuntimeError("응답이 max_tokens에서 잘렸습니다.")

    text = next(b.text for b in response.content if b.type == "text")
    out = []
    for data in json.loads(text)["candidates"][:n]:
        data["language"] = lang
        data["theme"] = theme
        data["hashtags"] = _hashtags(lang, data.pop("extra_hashtags"))
        if len(data["threads_text"]) > 500:  # Threads 한도 500자
            data["threads_text"] = data["threads_text"][:497] + "…"
        out.append(data)
    return out


def _hashtags(lang: str, extra: list[str]) -> list[str]:
    tags = []
    for t in HASHTAGS_BASE + HASHTAGS_LANG[lang] + extra:
        t = "#" + t.lstrip("#").replace(" ", "")
        if t not in tags:
            tags.append(t)
    return tags[:15]
