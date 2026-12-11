"""기획팀: 기획자 3명이 따로 기획안을 내고 → 검수자가 점수 매겨 고르고 → 동료 기획자들이 보강 의견 → 작성자가 최종 수정.

트렌드·밈 기획(brand_memes.py), 인스타 시안(ref_flow.make), 쓰레드 초안(threads_refs.py)이 같이 씀.
선정된 안 + 아깝게 떨어진 안 2개를 함께 남겨서, 담당자가 대시보드에서 다른 안으로 바꿀 수 있게 함.
"""
import json
from concurrent.futures import ThreadPoolExecutor

import anthropic

MODEL = "claude-opus-5-5"
ABOUT = ("스티디365: 한국인 대상 외국어(영어·일본어·중국어) 학습 + 오늘의 경제·AI 뉴스 인스타그램/쓰레드 계정. "
         "캐릭터는 초록 거북이(꾸준함, 매일 조금씩)와 하얀 토끼(호기심). 말투는 친근하고 가볍게, 하지만 배울 거리 하나는 꼭. "
         "교육 브랜드라 비하·혐오·정치·선정·특정인 조롱은 금지. 촌스러운 말장난·억지 드립·이모지 남발 금지, 토스·배민·29CM처럼 담백하고 위트 있게.")

PLANNERS = [
    {"name": "기획자 A", "role": "교육 설계", "icon": "🎓",
     "focus": "배울 거리가 한 번 보면 기억에 남게 설계하는 사람. 표현·단어·경제 개념을 '왜 이렇게 말하는지'까지 쉽게 풀고, 비교·반전·예문으로 머리에 박히게 만든다."},
    {"name": "기획자 B", "role": "밈·바이럴", "icon": "🔥",
     "focus": "지금 SNS에서 뭐가 저장·공유되는지 아는 사람. 첫 3초 훅, 원본 밈의 맛, '이거 친구한테 보내야지' 포인트를 살린다. 단, 배울 거리는 빼지 않는다."},
    {"name": "기획자 C", "role": "카피·캐릭터", "icon": "✍️",
     "focus": "세련된 브랜드 카피와 캐릭터 연출을 잘하는 사람. 거북이·토끼가 상황 속에서 살아 움직이게 하고, 짧고 담백한 문장으로 끝까지 읽히게 만든다."},
]
WHO = {p["name"]: p for p in PLANNERS}

# 레퍼(원본)를 고르는 이유: 잘됐으니까. 잘된 이유는 그대로 두고 나머지만 우리 식으로 (2026-12-11 담당자 결정).
# 트렌드·밈 기획 / 인스타 시안 / 쓰레드 초안 모두 같은 규칙.
REF_RULE = ("**레퍼(원본) 따라가기 규칙 — 담당자가 이 원본을 고른 건 잘됐기 때문이에요. 잘된 이유는 그대로 두고 나머지만 우리 식으로 바꿔요.**\n"
            "- 그대로 둘 것(잘된 이유): 주제·소재, 기획 방향(무엇을 어떤 재미로 보여 주는지), 톤·분위기, 훅의 종류, 장 구성·순서·한 장에 담는 양, "
            "원본 속 인물·일러스트가 하는 역할·포즈·표정(예: 원본에 양아치 일러스트가 쪼그려 앉아 째려보면 → 우리 거북이·토끼가 그 양아치 역을 그 포즈로 크게 연기).\n"
            "- 바꿀 것: 원본과 겹치지 않는 우리 표현·예시 고르기, 정확한 뜻·발음·쓰임, 우리 캐릭터(거북이·토끼)와 우리 색, 원본 문장·로고·그림은 베끼지 않기.\n"
            "- 하면 안 되는 것: 원본에 없던 장치로 방향 틀기(예: 표현 모음을 '규칙 설명'·'쓰지 말라는 경고'·'정정 콩트'로 바꾸기), 캐릭터를 구석에 작게 장식처럼 두기, "
            "다른 주제로 바꾸기. 배울 거리를 더하고 싶으면 원본 방향 안에서 한 줄 정도만.\n"
            "- 글 마무리: '여러분이라면 몇 번째를 고르실 거예요?'처럼 억지로 댓글을 유도하는 질문으로 끝내지 않기 (담당자가 억지스럽다고 함). 정보·공감 한 줄로 자연스럽게.")
REF_REVIEW = ("**원본 따라가기 검수**: 각 안이 원본의 '잘된 이유'(주제·기획 방향·톤·장 구성·인물 역할과 포즈)를 지켰는지 보세요. "
              "주제를 바꿨거나, 원본에 없던 장치로 방향을 틀었거나(규칙 설명·경고·정정 콩트 등), 캐릭터가 원본 인물 역할을 안 하고 장식처럼 작게만 나오면 '탈락' 또는 edu·fun을 크게 깎고, "
              "fix에 원본처럼 되돌릴 점을 적으세요.")


def _final(client, **kw):
    for n in range(3):
        try:
            with client.messages.stream(**kw) as s:
                return s.get_final_message()
        except (anthropic.APIConnectionError, anthropic.InternalServerError) as ex:
            print(f"연결 끊김, 다시 시도 {n + 1}/3: {ex}")
            if n == 2:
                raise


def ask(schema: dict, prompt: str, effort: str = "medium", max_tokens: int = 48000, system: str | None = None) -> dict:
    kw = dict(model=MODEL, max_tokens=max_tokens, thinking={"type": "adaptive"},
              output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
              messages=[{"role": "user", "content": prompt}])
    if system:
        kw["system"] = system
    r = _final(anthropic.Anthropic(), **kw)
    if r.stop_reason in ("refusal", "max_tokens"):
        raise RuntimeError(f"응답 실패: {r.stop_reason}")
    return json.loads(next(b.text for b in r.content if b.type == "text"))


def par(fns: list) -> list:
    with ThreadPoolExecutor(max_workers=len(fns)) as ex:
        return [f.result() for f in [ex.submit(fn) for fn in fns]]


def persona(p: dict) -> str:
    return f"당신은 스티디365 기획팀의 **{p['name']}({p['role']})**입니다. {p['focus']} 다른 기획자 두 명도 같은 과제로 따로 기획안을 내고, 검수자가 셋 중 가장 좋은 안을 고릅니다."


def propose(task: str, item_schema: dict, count: str) -> list[dict]:
    """기획자 3명이 동시에 기획안을 냄. 각 안에 by(기획자 이름)를 붙여 한 목록으로."""
    schema = {"type": "object", "additionalProperties": False, "required": ["items"],
              "properties": {"items": {"type": "array", "description": count, "items": item_schema}}}

    def one(p):
        try:
            out = ask(schema, f"{persona(p)}\n\n{task}\n\n{ABOUT}")["items"]
        except Exception as ex:  # noqa: BLE001 — 한 명이 실패해도 회의는 진행
            print(f"{p['name']} 기획 실패: {ex}")
            return []
        for x in out:
            x["by"] = p["name"]
        print(f"{p['name']}({p['role']}) 기획안 {len(out)}개")
        return out
    return [x for xs in par([lambda p=p: one(p) for p in PLANNERS]) for x in xs]


REVIEW = {"type": "object", "additionalProperties": False, "required": ["reviews"], "properties": {"reviews": {"type": "array", "items": {
    "type": "object", "additionalProperties": False, "required": ["id", "edu", "fun", "fresh", "clear", "verdict", "comment", "fix"],
    "properties": {"id": {"type": "integer"}, "edu": {"type": "integer", "description": "교육 적합 1~5 (배울 거리가 자연스럽고 기억에 남나, 우리 분야와 맞나)"},
                   "fun": {"type": "integer", "description": "재미·저장·공유욕 1~5"}, "fresh": {"type": "integer", "description": "지금 올려도 신선한가 1~5"},
                   "clear": {"type": "integer", "description": "3초 안에 이해되나 1~5"},
                   "verdict": {"type": "string", "enum": ["통과", "수정 후 통과", "탈락"]},
                   "comment": {"type": "string", "description": "검수자가 그 기획자에게 하는 말 (1~2문장, 동료에게 말하듯)"},
                   "fix": {"type": "string", "description": "구체적인 수정 요청 (없으면 빈 문자열)"}}}}}}


def review(items: list[dict], brief_keys: tuple, extra: str = "", ref: bool = False) -> list[dict]:
    """검수자: 모든 안에 점수 (ref=True면 원본 따라가기도 검수). total = 교육×2 + 재미 + 신선 + 이해 (25점 만점)."""
    for i, d in enumerate(items):
        d["id"] = i
    brief = json.dumps([{"id": d["id"], "기획자": d.get("by", ""), **{k: d.get(k) for k in brief_keys}} for d in items], ensure_ascii=False)
    rv = {r["id"]: r for r in ask(REVIEW, (
        "당신은 스티디365의 **검수자**(까다롭지만 동료를 존중하는 콘텐츠 리드)입니다. 기획자 A·B·C가 낸 안을 하나씩 검수하세요. "
        "가장 중요한 기준은 **교육 적합(edu)**: 배울 거리가 자연스럽게 녹아 기억에 남는가, 영어·일본어·중국어·경제 뉴스 분야에 맞는가. "
        "그다음 재미·신선함·3초 이해. 억지 말장난, 교육과 상관없는 연예 소비, 사실 확인이 위험한 숫자, 초상권·저작권 문제는 깎으세요. "
        "edu 3 이하이거나 다른 안과 거의 같으면 '탈락'. 통과는 고칠 점이 없을 때만. 누가 썼는지는 보지 말고 안만 보세요.\n\n"
        + (REF_REVIEW + "\n" if ref else "") +
        f"{extra}\n\n{ABOUT}\n\n[기획안들]\n{brief}"))["reviews"]}
    for d in items:
        r = rv.get(d["id"]) or {"edu": 1, "fun": 1, "fresh": 1, "clear": 1, "verdict": "탈락", "comment": "", "fix": ""}
        for k in ("edu", "fun", "fresh", "clear"):
            r[k] = max(1, min(5, int(r[k])))
        r["total"] = r["edu"] * 2 + r["fun"] + r["fresh"] + r["clear"]
        d["review"] = r
    return items


PEERS = {"type": "object", "additionalProperties": False, "required": ["notes"], "properties": {"notes": {"type": "array", "items": {
    "type": "object", "additionalProperties": False, "required": ["id", "by", "say"],
    "properties": {"id": {"type": "integer"}, "by": {"type": "string", "enum": [p["name"] for p in PLANNERS]},
                   "say": {"type": "string", "description": "동료 기획안을 더 좋게 만들 한 가지 제안 (1~2문장, 구체적으로: 무엇을 어떻게)"}}}}}}


def peers(items: list[dict], brief_keys: tuple) -> dict[int, list[dict]]:
    """선정된 안마다 '쓴 사람이 아닌' 기획자 두 명이 보강 의견 하나씩."""
    brief = json.dumps([{"id": d["id"], "작성": d.get("by", ""), **{k: d.get(k) for k in brief_keys},
                         "검수": {k: d["review"][k] for k in ("comment", "fix")}} for d in items], ensure_ascii=False)
    team = "\n".join(f"- {p['name']}({p['role']}): {p['focus']}" for p in PLANNERS)
    out: dict[int, list[dict]] = {}
    try:
        notes = ask(PEERS, (
            "스티디365 기획 회의입니다. 아래 기획안은 검수를 통과했어요. 기획안마다 **작성자가 아닌 나머지 기획자 두 명**이 "
            "각자 자기 전문 관점에서 더 좋게 만들 제안을 하나씩 하세요(칭찬 말고 구체적인 보강: 훅 문장, 배울 거리 넣는 방식, 장면 연출 등).\n\n"
            f"[기획팀]\n{team}\n\n{ABOUT}\n\n[기획안]\n{brief}"), effort="low")["notes"]
    except Exception as ex:  # noqa: BLE001
        print(f"동료 의견 실패: {ex}")
        return out
    for n in notes:
        d = next((x for x in items if x["id"] == n["id"]), None)
        if d and n["by"] != d.get("by"):
            out.setdefault(n["id"], []).append({"who": n["by"], "say": n["say"]})
    return out


def rank(items: list[dict]) -> list[dict]:
    alive = [d for d in items if d["review"]["verdict"] != "탈락"]
    key = lambda d: (-d["review"]["total"], -d["review"]["edu"])
    return sorted(alive, key=key) + sorted([d for d in items if d not in alive], key=key)


def log_of(d: dict, peer_notes: list[dict], reply: str = "", designer: str = "") -> list[dict]:
    """회의록: 작성 기획자 → 검수자 → 동료 기획자 → (디자이너) → 작성 기획자 답."""
    r = d["review"]
    who = d.get("by") or "기획자"
    log = [{"who": who, "say": d.get("one_line") or d.get("title") or ""},
           {"who": "검수자", "say": (f"[{r['total']}점] " + r["comment"] + (" → " + r["fix"] if r["fix"] else "")).strip()}]
    log += peer_notes
    if designer:
        log.append({"who": "디자이너", "say": designer})
    if reply:
        log.append({"who": who, "say": reply})
    return [x for x in log if x["say"]]


# ───────────── 언어 담당 검수: 그 언어 원어민 담당자가 오타·철자·발음·뜻 확인 ─────────────
LANGS = {"일본어": "일본어 원어민 담당자 (히라가나·가타카나·한자 오타, 후리가나·읽기, 한글 발음 표기, 뜻·뉘앙스, 실제로 그렇게 말하는지)",
         "영어": "영어 원어민 담당자 (철자·문법·관사·대소문자, 실제로 쓰는 표현인지, 뜻·뉘앙스, 한글 발음 표기)",
         "중국어": "중국어 원어민 담당자 (간체자 오타, 병음·성조, 한글 발음 표기, 뜻·뉘앙스, 실제로 쓰는 표현인지)",
         "한국어": "한국어 교정 담당자 (맞춤법·띄어쓰기·오타, 어색한 문장, 뜻풀이가 정확한지)"}
LANG_FIX = {"type": "object", "additionalProperties": False, "required": ["fixes", "say"], "properties": {
    "fixes": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["wrong", "right", "why"], "properties": {
        "wrong": {"type": "string", "description": "틀린 부분 — 받은 글에 있는 그대로 정확히 복사 (짧게, 고칠 단어·구절만)"},
        "right": {"type": "string", "description": "고친 글"}, "why": {"type": "string", "description": "왜 틀렸는지 (한국어 한 문장)"}}}},
    "say": {"type": "string", "description": "회의록에 남길 한마디 (한국어 1문장: 무엇을 봤고 무엇을 고쳤는지, 없으면 '이상 없음')"}}}


def langs_in(text: str) -> list[str]:
    """글에 나오는 언어 → 담당자 목록 (한국어 교정은 항상)."""
    import re
    out = []
    if re.search(r"[\u3040-\u30ff]", text):
        out.append("일본어")
    elif re.search(r"[\u4e00-\u9fff]", text) or "중국어" in text:
        out.append("중국어")
    if re.search(r"[A-Za-z]{3,}.*[A-Za-z]{3,}", text) and ("영어" in text or not out):
        out.append("영어")
    return out + ["한국어"]


def lang_check(obj, where: str = "", langs: list[str] | None = None):
    """언어 담당자들이 따로 오타·철자·발음·뜻을 보고 고친 것을 obj에 바로 반영. (고친 obj, 회의록 줄들) 반환."""
    text = json.dumps(obj, ensure_ascii=False)
    langs = langs or langs_in(text)

    def one(lg):
        try:
            return lg, ask(LANG_FIX, (
                f"당신은 스티디365의 **{LANGS[lg]}**입니다. 아래 {where or '기획안'}에서 {lg} 부분만 꼼꼼히 확인하세요. "
                "틀린 게 있을 때만 fixes에 넣고(취향·문체 바꾸기 X), wrong은 받은 글에 있는 글자 그대로 복사하세요. 맞으면 fixes는 빈 목록.\n\n" + text),
                effort="medium", max_tokens=16000)
        except Exception as ex:  # noqa: BLE001
            print(f"{lg} 검수 실패: {ex}")
            return lg, None
    log = []
    for lg, out in par([lambda lg=lg: one(lg) for lg in langs]):
        if not out:
            continue
        done = 0
        for f in out["fixes"]:
            w, r = json.dumps(f["wrong"], ensure_ascii=False)[1:-1], json.dumps(f["right"], ensure_ascii=False)[1:-1]
            if w and w != r and w in text:
                text = text.replace(w, r)
                done += 1
        print(f"{lg} 담당 검수: 고침 {done}개")
        log.append({"who": f"{lg} 담당", "say": out["say"] + (f" (고침 {done}곳)" if done else "")})
    try:
        return json.loads(text), log
    except ValueError:
        return obj, log


# ───────────── 인스타 시안: 레퍼 1개 → 기획안 3개 경쟁 ─────────────
PLAN = {"type": "object", "additionalProperties": False,
        "required": ["title", "one_line", "why_edu", "topic", "hook", "slides", "lesson", "cast"],
        "properties": {
            "title": {"type": "string", "description": "기획안 이름 (짧게)"},
            "one_line": {"type": "string", "description": "처음 보는 사람도 바로 아는 한 줄: '무엇을 알려주는 어떤 콘텐츠'"},
            "why_edu": {"type": "string", "description": "왜 우리 교육 콘텐츠로 좋은가 (한 문장)"},
            "topic": {"type": "string", "description": "다룰 핵심: 외국어면 표현(원문) + 뜻, 뉴스면 오늘의 소식 한 줄"},
            "hook": {"type": "string", "description": "첫 화면 문구 (짧고 세련되게)"},
            "slides": {"type": "array", "description": "장(장면) 구성. 레퍼의 장 수·순서를 따름",
                       "items": {"type": "object", "additionalProperties": False, "required": ["no", "text", "visual"],
                                 "properties": {"no": {"type": "integer"}, "text": {"type": "string", "description": "그 장 글자 (짧게)"},
                                                "visual": {"type": "string", "description": "그 장 그림·화면 (쉬운 한국어 한 문장: 레퍼 인물이 하던 역할·포즈를 우리 캐릭터가 어떻게 하는지 포함)"}}}},
            "lesson": {"type": "string", "description": "배울 거리 (표현·뜻·읽는 법 / 경제 개념)"},
            "cast": {"type": "string", "enum": ["거북이", "토끼", "거북이+토끼", "캐릭터 없음"]}}}
FINAL_ONE = {"type": "object", "additionalProperties": False, "required": ["plan", "reply"],
             "properties": {"plan": PLAN, "reply": {"type": "string", "description": "검수자·동료에게 무엇을 어떻게 고쳤는지 답 (1~2문장)"}}}
PLAN_KEYS = ("title", "one_line", "why_edu", "topic", "hook", "slides", "lesson", "cast")


def plan_for_ref(ref_text: str, what: str, recent: list[str], trend: str = "") -> dict:
    """레퍼 하나로 만들 인스타 기획안: 기획자 3명이 1개씩 → 검수 → 동료 의견 → 작성자 최종. 나머지 2개는 대안으로."""
    task = (f"아래 레퍼런스(잘된 실제 게시물)로 스티디365 {what} 기획안을 **1개** 내 주세요. "
            "완성 디자인이 아니라 기획안입니다(무엇을, 어떤 훅으로, 장마다 무슨 글자·그림).\n"
            f"{REF_RULE}\n"
            f"- 최근에 이미 쓴 표현(겹치지 않게): {', '.join(recent[-40:]) or '(없음)'}\n"
            + (f"- 오늘의 트렌드(자연스러우면 활용, 억지로 넣지 말 것):\n{trend}\n" if trend else "")
            + f"\n[레퍼런스]\n{ref_text}")
    items = propose(task, PLAN, "기획안 1개")
    if not items:
        return {}
    review(items, PLAN_KEYS, ref=True, extra=(f"이번 과제: 레퍼런스의 잘된 이유를 그대로 이어받아 만드는 {what}. "
                                              f"셋 중 무엇이 가장 좋은지 점수로 가려 주세요.\n[레퍼런스]\n{ref_text}"))
    ranked = rank(items)
    best = ranked[0]
    notes = peers([best], PLAN_KEYS).get(best["id"], [])
    author = WHO.get(best.get("by"), PLANNERS[0])
    try:
        fin = ask(FINAL_ONE, (
            f"{persona(author)}\n\n당신의 기획안이 선정됐어요. 검수자의 수정 요청과 동료 기획자 의견을 반영해 최종 기획안을 완성하세요. "
            "좋은 의견만 받아들이고, 안 받는 건 이유를 답에 짧게. 담당자가 처음 봐도 바로 이해되게 쉬운 말로. "
            "의견을 받아도 레퍼의 잘된 이유(주제·방향·톤·구성·인물 역할)에서 벗어나면 안 돼요.\n" + REF_RULE + "\n\n"
            f"{ABOUT}\n\n[레퍼런스]\n{ref_text}\n\n[내 기획안]\n{json.dumps({k: best[k] for k in PLAN_KEYS}, ensure_ascii=False)}\n\n"
            f"[검수자] {best['review']['comment']} / 수정 요청: {best['review']['fix'] or '없음'}\n"
            f"[동료 의견]\n" + "\n".join(f"- {n['who']}: {n['say']}" for n in notes)))
        final, reply = fin["plan"], fin["reply"]
    except Exception as ex:  # noqa: BLE001
        print(f"최종 수정 실패: {ex}")
        final, reply = {k: best[k] for k in PLAN_KEYS}, ""
    final, lg = lang_check(final, f"{what} 기획안")  # 언어 담당자가 오타·철자·발음·뜻 확인
    pick = {**final, "by": best.get("by"), "review": best["review"], "log": log_of(best, notes, reply) + lg}
    alts = [{**{k: d[k] for k in PLAN_KEYS}, "by": d.get("by"), "review": d["review"]} for d in ranked[1:3]]
    print(f"기획안 선정: {pick['by']} 「{pick['title']}」 {best['review']['total']}점 · 대안 " +
          ", ".join(f"{a['by']} {a['review']['total']}점" for a in alts))
    return {"pick": pick, "alts": alts}


def plan_hint(p: dict) -> str:
    sl = "\n".join(f"  {s['no']}장: {s['text']} (그림: {s['visual']})" for s in p.get("slides", []))
    return (f"기획팀이 확정한 기획안대로 만들어 주세요 (표현·훅·장 구성을 그대로 따르고, 정확성은 꼭 다시 확인):\n"
            f"- 제목: {p['title']}\n- 한 줄: {p['one_line']}\n- 다룰 것: {p['topic']}\n- 첫 화면: {p['hook']}\n"
            f"- 배울 거리: {p['lesson']}\n- 캐릭터: {p['cast']}\n- 장 구성:\n{sl}")
