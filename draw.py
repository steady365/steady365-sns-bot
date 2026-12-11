"""인스타 시안 그림 대기열 — 힉스필드 요청서(c["hf_guide"])대로 이 컴퓨터의 Claude 예약 작업이 힉스필드로 그림.

시안 파일(posts/날짜/슬롯/cN.json)에 상태를 같이 적어 둠 (여러 작업이 한 파일을 다투지 않게):
  c["draw"]      = {"status": 대기|승인 필요|완료|멈춤, "slides": [장 번호], "est": 예상 크레딧, "at": 시각, "why": 멈춘 이유}
  c["hf_images"] = [{"no": 장, "path": 그림 파일, "prompt": 그릴 때 쓴 지시문}]
  c["chat"]      = 수정 채팅 기록 [{"who": "담당자"|"Claude", "text": ..., "at": ...}]

담당자 결정 (2026-12-11): 한 번에 10크레딧 이하는 묻지 않고 바로 그림, 넘으면 대시보드 '진행' 버튼을 기다림.
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).parent
PRICE = json.loads((ROOT / "assets" / "chars" / "higgsfield_price.json").read_text(encoding="utf-8"))
AUTO_CAP = 10  # 크레딧
KST = timezone(timedelta(hours=9))


HF_RULES = (
    "[이상한 그림이 안 나오게 — 지시문 규칙]\n"
    "- 지시문 하나만 읽어도 그 장이 완성되게: 매 장 지시문에 공통 스타일 문장(화풍·색·배경)을 똑같이 넣어 장끼리 톤이 같게.\n"
    "- 순서: 화면 비율·구도 → 배경 → 캐릭터(누가, 어디, 크기, 표정, 포즈, 손에 든 것) → 글자(따옴표 안 원문 그대로, 위치·크기·굵기·색) → 금지 사항.\n"
    "- 그림 안 글자는 짧게: 한 장에 제목 1줄 + 4줄 이하. 길면 핵심만 남기고 나머지는 캡션으로 (text_on_image에도 줄인 글 그대로). "
    "외국어는 철자를 정확히, 발음·뜻은 한국어로 같이. 같은 글자를 두 번 쓰지 말 것.\n"
    "- 글자 끝에 꼭: 'Render every quoted text exactly as written, with correct spelling and clean, legible typography. No other text, no watermark, no logo, no signature, no speech-bubble gibberish.'\n"
    "- 캐릭터가 나오면 'Use the character reference images. Keep each character exactly as in the references (same colors, shape, proportions, outfit).'로 시작. "
    "거북이가 나오면 'The turtle wears NO headband.' 포함. 캐릭터는 한 장에 최대 2명, 손가락·팔 개수 이상하지 않게 단순한 포즈. 캐릭터 없는 장은 cast '캐릭터 없음'에 캐릭터 언급 X.\n"
    "- 사진·실사·3D 렌더 금지 ('flat 2D warm webtoon illustration' 명시). 레퍼의 로고·문구·인물은 쓰지 않음.\n")


def now() -> str:
    return datetime.now(KST).strftime("%Y-%m-%d %H:%M")


def full_prompt(s: dict) -> str:
    p = s["prompt"].strip()
    if s.get("cast", "") != "캐릭터 없음" and "turtle" in p.lower() and "NO headband" not in p:
        p += " The turtle wears NO headband."
    return p


def say(c: dict, who: str, text: str):
    c.setdefault("chat", []).append({"who": who, "text": text, "at": now()[5:]})


def queue(c: dict, reason: str = "") -> str:
    """요청서가 바뀐 장만 다시 그리도록 대기열에 올림. 돌려주는 값 = 담당자에게 보일 한 줄."""
    G = c.get("hf_guide") or {}
    have = {i["no"]: i.get("prompt") for i in c.get("hf_images", [])}
    todo = [s["no"] for s in G.get("slides", []) if have.get(s["no"]) != full_prompt(s)]
    nos = {s["no"] for s in G.get("slides", [])}
    c["hf_images"] = [i for i in c.get("hf_images", []) if i["no"] in nos]  # 없어진 장 그림은 뺌
    if not todo:
        c["draw"] = {**c.get("draw", {}), "status": "완료" if c["hf_images"] else "대기", "slides": [], "est": 0}
        return "그림은 바뀔 게 없어요"
    est = round(len(todo) * PRICE["image"], 2)
    ok = est <= AUTO_CAP
    c["draw"] = {"status": "대기" if ok else "승인 필요", "slides": todo, "est": est, "at": now(), "reason": reason}
    return (f"🎨 {len(todo)}장 힉스필드로 그리기 대기 중 (약 {est}크레딧) — 이 컴퓨터가 켜져 있으면 10~20분 안에 그림이 올라와요" if ok
            else f"🎨 {len(todo)}장 · 약 {est}크레딧이라 10크레딧을 넘어요 → 위의 '진행'을 눌러 주세요")
