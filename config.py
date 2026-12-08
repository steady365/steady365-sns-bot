"""브랜드·콘텐츠 설정. 톤이나 주제를 바꾸고 싶으면 이 파일만 고치면 됩니다."""

BRAND = {
    "name": "스티디365",
    "handle": "@steady365",
    "tagline": "카톡으로 매일 10분, 외국어 습관",
    "description": (
        "스티디365는 카카오톡으로 매일 아침 짧은 어학 콘텐츠를 보내주는 구독 서비스입니다. "
        "미드·일드·중드 같은 실제 영상 속 표현, 뉴스, 비즈니스 회화, 여행 표현, 시험 단어(토익·JPT·HSK) 등을 "
        "하루 10분 분량으로 꾸준히 학습하도록 돕습니다."
    ),
    "tone": (
        "친근하고 다정한 존댓말(~해요체). 부담 없이 따라 하고 싶게. 과장 광고·이모지 남발 금지(캡션당 2~4개). "
        "학습자를 가르치려 들지 말고 '오늘 하나만 챙겨가요' 느낌."
    ),
}

# 요일별 언어 로테이션 (0=월 … 6=일)
WEEKDAY_LANG = {
    0: "영어", 1: "일본어", 2: "영어", 3: "중국어", 4: "영어", 5: "일본어", 6: "영어",
}

# 언어별로 돌아가며 쓰는 주제 (날짜에 따라 순환)
THEMES = {
    "영어": ["미드 속 생활 표현", "회사에서 바로 쓰는 비즈니스 표현", "여행 필수 표현", "원어민이 자주 쓰는 짧은 리액션", "토익 빈출 단어"],
    "일본어": ["일드 속 생활 표현", "애니 속 생활 표현", "여행 필수 표현", "비즈니스 일본어 표현", "JPT 빈출 단어"],
    "중국어": ["중드 속 생활 표현", "여행 필수 표현", "HSK 빈출 단어", "비즈니스 중국어 표현"],
}

# 주제별 카드 배경 사진 (assets/bg/*.jpg — 스티디365 광고 소재와 같은 사진)
THEME_BG = {
    "미드 속 생활 표현": "drama-english",
    "회사에서 바로 쓰는 비즈니스 표현": "business-english",
    "여행 필수 표현": "travel-english",
    "원어민이 자주 쓰는 짧은 리액션": "daily-english",
    "토익 빈출 단어": "english-vocab",
    "일드 속 생활 표현": "jdrama-japanese",
    "애니 속 생활 표현": "anime-japanese",
    "비즈니스 일본어 표현": "business-japanese",
    "JPT 빈출 단어": "jpt-vocab",
    "중드 속 생활 표현": "cdrama-chinese",
    "HSK 빈출 단어": "hsk-vocab",
    "비즈니스 중국어 표현": "business-chinese",
}
# 같은 이름의 주제가 언어마다 다른 배경을 쓰는 경우
THEME_BG_BY_LANG = {
    ("일본어", "여행 필수 표현"): "travel-japanese",
    ("중국어", "여행 필수 표현"): "travel-chinese",
}

HASHTAGS_BASE = ["#스티디365", "#외국어공부", "#하루10분"]
HASHTAGS_LANG = {
    "영어": ["#영어공부", "#영어표현", "#생활영어"],
    "일본어": ["#일본어공부", "#일본어표현", "#일본어회화"],
    "중국어": ["#중국어공부", "#중국어표현", "#중국어회화"],
}

MODEL = "claude-opus-5-5"

# 하루 4개 슬롯 (키는 폴더 이름)
SLOTS = {
    "en": {"label": "영어", "language": "영어"},
    "ja": {"label": "일본어", "language": "일본어"},
    "zh": {"label": "중국어", "language": "중국어"},
    "news": {"label": "오늘의 뉴스", "language": "뉴스"},
}
HASHTAGS_LANG["뉴스"] = ["#오늘의뉴스", "#영어뉴스", "#뉴스로영어공부", "#인사이트"]

# 요일별 형식 편성 (0=월 … 6=일). docs/format-strategy.md 분석 근거:
#   릴스 = 새 사람에게 퍼지는 '한 방'  /  카드·캐러셀 = 꾸준한 반응 + 해시태그 검색 노출
#   reel: 세로 영상(자동 렌더 + 사람이 찍을 대본)   card: 표현 카드 1장   carousel: 여러 장 캐러셀
# 주당 릴스 13 · 정적 15. 영어는 정리형 이미지가, 일본어는 캐러셀이, 중국어는 릴스가, 뉴스는 캐러셀이 강하다.
FORMAT_PLAN = {
    "en":   {0: "card", 1: "reel", 2: "card", 3: "reel", 4: "card", 5: "reel", 6: "card"},
    "ja":   {0: "reel", 1: "carousel", 2: "reel", 3: "carousel", 4: "reel", 5: "carousel", 6: "carousel"},
    "zh":   {0: "reel", 1: "reel", 2: "carousel", 3: "reel", 4: "reel", 5: "carousel", 6: "reel"},
    "news": {0: "carousel", 1: "carousel", 2: "reel", 3: "carousel", 4: "carousel", 5: "reel", 6: "carousel"},
}
FORMAT_LABEL = {"reel": "릴스", "card": "카드", "carousel": "캐러셀"}

# 자동 릴스의 원어민 음성 (Microsoft Edge 음성)
TTS_VOICE = {"영어": "en-US-AvaNeural", "일본어": "ja-JP-NanamiNeural", "중국어": "zh-CN-XiaoxiaoNeural",
             "뉴스": "en-US-AndrewNeural"}
