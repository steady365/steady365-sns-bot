"""인스타 시안 그림 대기열 — 힉스필드 요청서(c["hf_guide"]["art"], 글자 없는 장면 그림)대로 이 컴퓨터의 Claude 예약 작업이 힉스필드로 그림.

시안 파일(posts/날짜/슬롯/cN.json)에 상태를 같이 적어 둠 (여러 작업이 한 파일을 다투지 않게):
  c["draw"]      = {"status": 대기|승인 필요|완료|멈춤, "slides": [장 번호], "est": 예상 크레딧, "at": 시각, "why": 멈춘 이유}
  c["hf_images"] = [{"no": 장, "path": 그림 파일, "prompt": 그릴 때 쓴 지시문}]
  c["chat"]      = 수정 채팅 기록 [{"who": "담당자"|"Claude", "text": ..., "at": ...}]

담당자 결정 (2026-12-11): 한 번에 5크레딧 이하는 묻지 않고 바로 그림, 넘으면 대시보드 '진행' 버튼을 기다림.
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).parent
PRICE = json.loads((ROOT / "assets" / "chars" / "higgsfield_price.json").read_text(encoding="utf-8"))
AUTO_CAP = 5  # 크레딧
KST = timezone(timedelta(hours=9))


HF_RULES = (
    "[이상한 그림이 안 나오게 — 지시문 규칙 (2026-12-11: 12/9 잘 나온 그림 방식)]\n"
    "- 힉스필드는 **글자 없는 장면 그림만** 그려요. 제목·카드·일본어 같은 글자는 나중에 레퍼 배치대로 그림 위에 얹어요(그래서 외국어 철자가 정확해요). "
    "지시문 끝에 꼭: 'No text, no letters, no numbers, no logo, no watermark, no speech bubbles.'\n"
    "- 공통 화풍 문장을 매 지시문에 똑같이: 'Flat 2D cartoon illustration in a clean modern Korean webtoon/animation style with bold simple shapes, "
    "soft cel shading and warm muted colors, like a TV cartoon still.' (사진·실사·3D 금지)\n"
    "- 장면을 영화 한 컷처럼 구체적으로: 장소(어디, 무슨 건물·소품), 시간·빛(아침 햇살, 형광등 밤 교실…), 캐릭터가 화면 어디에 얼마나 크게, 표정·포즈·손에 든 것, "
    "상황을 보여 주는 소품 2~3개, 카메라 구도(정면·살짝 아래에서·상반신). 레퍼 인물이 하던 역할·포즈는 우리 캐릭터가 그대로.\n"
    "- 글자가 올라갈 자리는 비우라고 쓰기 (예: 'keep the upper 40% simpler and darker as empty space for a title overlay').\n"
    "- 캐릭터가 나오면 'Use the character reference images. Keep each character exactly as in the references (same colors, shape, proportions).'로 시작, "
    "거북이가 나오면 'The turtle wears NO headband.' 포함. 한 그림에 캐릭터 최대 2명, 손가락·팔이 이상하지 않게 단순한 포즈. "
    "옷·소품은 장면에 맞게 더해도 되지만 몸 색·모양은 참고 그림 그대로.\n"
    "- 본문 장에 캐릭터만 올릴 그림(transparent)은 'Isolated character only, plain white background, no scenery.'\n"
    "- 레퍼의 로고·문구·인물 그림 자체는 쓰지 않음.\n")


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
    """요청서(hf_guide["art"])가 바뀐 그림만 다시 그리도록 대기열에 올림. 돌려주는 값 = 담당자에게 보일 한 줄.
    c["hf_images"] = [{"id": 그림 id, "path": 그림 파일, "prompt": 그릴 때 쓴 지시문}] — 그린 그림은 posts/날짜/슬롯/art/cN_id.png, 글자는 finish가 얹음."""
    G = c.get("hf_guide") or {}
    arts = G.get("art") or []
    have = {i.get("id"): i.get("prompt") for i in c.get("hf_images", [])}
    todo = [a["id"] for a in arts if have.get(a["id"]) != full_prompt(a)]
    ids = {a["id"] for a in arts}
    c["hf_images"] = [i for i in c.get("hf_images", []) if i.get("id") in ids]  # 없어진 그림·예전 방식 그림은 뺌
    if not todo:
        c["draw"] = {**c.get("draw", {}), "status": "완료" if c["hf_images"] else "대기", "slides": [], "est": 0}
        return "그림은 바뀔 게 없어요"
    c["art_status"] = "그림 대기"
    tr = sum(1 for a in arts if a["id"] in todo and a.get("transparent"))  # 캐릭터만 쓰는 그림은 배경 빼기 비용 추가
    est = round(len(todo) * PRICE["image"] + tr * PRICE.get("bg_remove", 1.0), 2)
    ok = est <= AUTO_CAP
    c["draw"] = {"status": "대기" if ok else "승인 필요", "slides": todo, "est": est, "at": now(), "reason": reason}
    return (f"🎨 그림 {len(todo)}장 힉스필드로 그리기 대기 중 (약 {est}크레딧) — 평일 9~19시엔 10분 안에 힉스필드로 자동으로 그려요 (그 밖엔 Claude에게 “그림 그려줘”)" if ok
            else f"🎨 그림 {len(todo)}장 · 약 {est}크레딧이라 5크레딧을 넘어요 → 위의 '진행'을 눌러 주세요")
