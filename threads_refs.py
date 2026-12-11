"""쓰레드 레퍼런스: 잘 터진 실제 쓰레드 글을 모으고(좋아요 기준), 그 글 모양을 닮은 우리 초안을 나란히.

  python threads_refs.py [YYYY-MM-DD]
1) Claude 웹 검색으로 우리 분야(영어·일본어·중국어·경제/AI) 한국어 쓰레드 공개 글 주소를 찾음
2) 공개 임베드 페이지(threads.com/.../embed, 로그인 없음)에서 본문·좋아요·답글·리포스트를 읽음
3) 모은 글은 posts/threads/pool.json 에 계속 쌓임 (날마다 늘어남)
4) 분야별로 좋아요 높은 순 3개씩 = 12개 레퍼 → 레퍼마다 우리 초안 1개
결과: posts/threads/refs/YYYY-MM-DD.json
"""
import html
import json
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import anthropic
import requests


def _final(client, **kw):
    """스트리밍 호출 — 연결이 끊기면 3번까지 다시."""
    for n in range(3):
        try:
            with client.messages.stream(**kw) as s:
                return s.get_final_message()
        except (anthropic.APIConnectionError, anthropic.InternalServerError) as ex:
            print(f"연결 끊김, 다시 시도 {n + 1}/3: {ex}")
            if n == 2:
                raise

ROOT = Path(__file__).parent
DIR = ROOT / "posts" / "threads"
POOL = DIR / "pool.json"
MODEL = "claude-opus-5-5"
KST = timezone(timedelta(hours=9))
GROUPS = ["영어", "일본어", "중국어", "뉴스"]
FIND_GROUPS = GROUPS + ["일반"]  # 일반 = 분야는 달라도 1만+ 터진 글 (모양만 빌려 옴)
TOP_LIKES = int(os.environ.get("TOP_LIKES", 1000))  # 쓰레드는 좋아요가 작아서 1천 이상만 (2026-12-09 결정)
MIN_LIKES = int(os.environ.get("MIN_LIKES", 1000))   # 모자라면 여기까지 채움, 이보다 적으면 뺌
TOTAL = 12
PER_GROUP = 3
ABOUT = ("스티디365는 한국인 대상 외국어(영어·일본어·중국어) 학습 + 오늘의 경제·AI 뉴스 계정. "
         "캐릭터는 거북이(꾸준함)와 토끼(호기심). 쓰레드 글은 500자 이하.")
HEART, REPLY, REPOST = "M12.375 1.5", "M9 0.75", "M1.14875"


def _num(t: str) -> int:
    t = (t or "").strip().replace(",", "")
    m = re.match(r"([\d.]+)\s*([KkMm만천]?)", t)
    if not m:
        return 0
    v = float(m.group(1))
    return int(v * {"K": 1e3, "k": 1e3, "M": 1e6, "m": 1e6, "만": 1e4, "천": 1e3}.get(m.group(2), 1))


def read_post(url: str) -> dict | None:
    """공개 임베드에서 글 하나 읽기 (로그인 없음)."""
    m = re.search(r"threads\.(?:com|net)/@([\w.]+)/post/([\w-]+)", url)
    if not m:
        return None
    user, code = m.groups()
    try:
        h = requests.get(f"https://www.threads.com/@{user}/post/{code}/embed", headers={"User-Agent": "Mozilla/5.0"}, timeout=20).text
    except requests.RequestException:
        return None
    end = h.find("PostDateContainer", h.find("PostDateContainer") + 1)
    first = h if end < 0 else h[:end]  # 이어지는 두 번째 글(스레드 답글) 앞까지만
    counts = {"likes": 0, "replies": 0, "reposts": 0}
    for c in re.finditer(r'<span class="ActionBarCount">([^<]*)<', first):
        pre = first[max(0, c.start() - 2500):c.start()]
        svg = pre[pre.rfind("<svg"):]
        k = "likes" if HEART in svg else "replies" if REPLY in svg else "reposts" if REPOST in svg else None
        if k and not counts[k]:
            counts[k] = _num(c.group(1))
    b = re.search(r'class="BodyTextContainer"[^>]*>(.*?)</span>\s*</span>\s*</span>', first, re.S)
    text = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>", "\n", b.group(1)))).strip() if b else ""
    if not text:
        return None
    ts = re.search(r'class="Timestamp">([^<]+)<', first)
    imgs = [html.unescape(x) for x in re.findall(r'<img[^>]+src="([^"]+)"', first)
            if "cdninstagram" in x and "-19/" not in x and "s150x150" not in x]
    return {"id": code, "username": user, "url": f"https://www.threads.com/@{user}/post/{code}", "text": text[:1200],
            "when": ts.group(1) if ts else "", "images": imgs[:4], **counts}


FIND_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["posts"], "properties": {"posts": {
    "type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["url", "group"],
                               "properties": {"url": {"type": "string"}, "group": {"type": "string", "enum": FIND_GROUPS}}}}}}


def find_urls(day: date, known: set[str]) -> list[dict]:
    """웹 검색으로 한국어 쓰레드 공개 글 주소 찾기."""
    client = anthropic.Anthropic()
    msgs = [{"role": "user", "content": (
        f"오늘은 {day}. 한국어 쓰레드(threads.com)에서 반응이 좋은(좋아요·답글이 많은) 공개 글 주소를 최대한 많이 찾아 주세요. "
        "목표는 좋아요 1만 개 이상 크게 터진 글이에요. 두 갈래로 찾으세요.\n"
        "(1) 우리 분야: 영어 공부·영어 표현 / 일본어 공부 / 중국어 공부 / 경제·재테크·AI 뉴스 해설 (group은 영어·일본어·중국어·뉴스). 분야마다 15개 이상.\n"
        "(2) 분야 상관없이 한국 쓰레드에서 크게 터진 글 (group은 '일반'): 기사 '스레드에서 화제', '스레드 좋아요 만 개', '쓰레드 난리 난 글', "
        "뉴스레터·블로그의 '인기 쓰레드 모음', '스레드 최고 조회수 TOP', 커뮤니티에 퍼진 '쓰레드 캡처' 글 속 원글 링크. 30개 이상.\n"
        "web_search로 'site:threads.com 영어표현', 'site:threads.com 영어공부 꿀팁', 'site:threads.com 일본어 표현', "
        "'site:threads.com 중국어 공부', 'site:threads.com 경제뉴스 요약', 'site:threads.com 재테크', 'site:threads.com AI 뉴스' "
        "처럼 여러 번 검색하고, 쓰레드 인기 글을 모은 기사·블로그도 찾아 그 안의 쓰레드 링크를 쓰세요. "
        "주소는 https://www.threads.com/@아이디/post/코드 모양만, 실제로 검색 결과에서 본 것만 적으세요(지어내지 말 것). "
        f"이미 아는 글은 빼세요: {', '.join(sorted(known)[:150]) or '(없음)'}")}]
    tools = [{"type": "web_search_20260209", "name": "web_search", "max_uses": 40}]
    for _ in range(6):
        resp = _final(client, model=MODEL, max_tokens=24000, thinking={"type": "adaptive"},
                                    output_config={"effort": "medium"}, tools=tools, messages=msgs)
        if resp.stop_reason != "pause_turn":
            break
        msgs = msgs[:1] + [{"role": "assistant", "content": resp.content}]
    notes = "\n".join(b.text for b in resp.content if b.type == "text")
    seen = set(re.findall(r"https?://(?:www\.)?threads\.(?:com|net)/@[\w.]+/post/[\w-]+", json.dumps([b.model_dump() for b in resp.content], ensure_ascii=False)))
    r2 = _final(client, model=MODEL, max_tokens=8000, output_config={"effort": "low", "format": {"type": "json_schema", "schema": FIND_SCHEMA}},
        messages=[{"role": "user", "content": f"아래 메모와 주소 목록에서 쓰레드 글 주소와 분야를 정리해 주세요. 목록에 없는 주소는 만들지 마세요.\n\n[메모]\n{notes}\n\n[검색에서 본 주소]\n" + "\n".join(sorted(seen))}],)
    out = json.loads(next(b.text for b in r2.content if b.type == "text"))["posts"]
    got = {o["url"].split("?")[0].rstrip("/") for o in out}
    out += [{"url": u, "group": ""} for u in sorted(seen) if u.rstrip("/") not in got]  # 정리에서 빠진 주소도 직접 읽어 봄
    print(f"웹 검색으로 찾은 쓰레드 글 주소 {len(out)}개 (검색 결과 속 주소 {len(seen)}개)")
    return out


def guess_group(text: str) -> str | None:
    if re.search(r"[぀-ヿ]", text) or "일본어" in text:
        return "일본어"
    if "중국어" in text or re.search(r"[一-鿿]{2,}.*[āáǎàēéěèīíǐìōóǒòūúǔù]", text):
        return "중국어"
    if re.search(r"영어|English|[A-Za-z]{4,} [A-Za-z]{3,}", text):
        return "영어"
    if re.search(r"경제|금리|주식|재테크|AI|인공지능|환율|부동산|뉴스", text):
        return "뉴스"
    return None


def load_pool() -> dict:
    return json.loads(POOL.read_text(encoding="utf-8")) if POOL.exists() else {}


def grow_pool(day: date) -> dict:
    pool = load_pool()
    found = find_urls(day, set(pool))
    for f in found:
        m = re.search(r"/post/([\w-]+)", f["url"])
        if not m or m.group(1) in pool:
            continue
        p = read_post(f["url"])
        if p:
            p["group"] = f["group"] if f["group"] in FIND_GROUPS else (guess_group(p["text"]) or "일반")
            p["found"] = day.isoformat()
            pool[p["id"]] = p
    # 오래된 글은 좋아요 다시 읽기 (하루 30개)
    for p in sorted(pool.values(), key=lambda x: x.get("checked", ""))[:30]:
        q = read_post(p["url"])
        if q:
            p.update({k: q[k] for k in ("likes", "replies", "reposts", "text", "images")})
        p["checked"] = day.isoformat()
    DIR.mkdir(parents=True, exist_ok=True)
    POOL.write_text(json.dumps(pool, ensure_ascii=False, indent=1), encoding="utf-8")
    lk = sorted((p["likes"] for p in pool.values()), reverse=True)
    print(f"쓰레드 레퍼 창고 {len(pool)}개 · 좋아요 1만+ {sum(x >= 10000 for x in lk)} · 1천+ {sum(x >= 1000 for x in lk)} · "
          f"300+ {sum(x >= 300 for x in lk)} · 100+ {sum(x >= 100 for x in lk)} · 상위 {lk[:10]}")
    return pool


def pick(pool: dict, day: date) -> list[dict]:
    used = set()
    for f in sorted((DIR / "refs").glob("20*.json"))[-14:]:  # 최근 2주에 쓴 글은 다시 안 고름
        if f.stem != day.isoformat():
            used |= {r["id"] for r in json.loads(f.read_text(encoding="utf-8"))["refs"]}
    cand = [p for p in pool.values() if p["id"] not in used and p["likes"] >= MIN_LIKES]
    # 1만+ 먼저 → 같은 줄에선 우리 분야 먼저 → 반응 큰 순
    cand.sort(key=lambda p: (p["likes"] < TOP_LIKES, p["group"] == "일반", -(p["likes"] + 3 * p["replies"] + 5 * p["reposts"])))
    out, n = [], {}
    for p in cand:
        cap = 6 if p["group"] == "일반" else PER_GROUP
        if n.get(p["group"], 0) < cap and len(out) < TOTAL:
            out.append(p); n[p["group"]] = n.get(p["group"], 0) + 1
    return out


DRAFT_ITEM = {"type": "object", "additionalProperties": False,
              "required": ["ref_id", "slot", "shape", "why", "text", "borrowed"],
              "properties": {
                  "ref_id": {"type": "string"},
                  "slot": {"type": "string", "enum": GROUPS, "description": "우리 초안 분야. 원본이 우리 분야면 같게, '일반'이면 가장 어울리는 분야"},
                  "shape": {"type": "string", "description": "원본 글 모양 한 줄 (예: '공감 첫 줄 → 번호 3개 → 질문으로 끝')"},
                  "why": {"type": "string", "description": "원본이 잘 터진 이유 한 줄"},
                  "text": {"type": "string", "description": "우리 쓰레드 글 (500자 이하, 원본과 같은 모양·길이·줄바꿈 리듬, 내용은 새로)"},
                  "borrowed": {"type": "string", "description": "원본에서 가져온 것 (모양) / 바꾼 것 (내용)"}}}
POLISH = {"type": "object", "additionalProperties": False, "required": ["drafts"], "properties": {"drafts": {"type": "array", "items": {
    "type": "object", "additionalProperties": False, "required": ["ref_id", "text", "reply"],
    "properties": {"ref_id": {"type": "string"}, "text": {"type": "string", "description": "고친 최종 글 (500자 이하)"},
                   "reply": {"type": "string", "description": "작성 기획자가 검수자·동료에게: 무엇을 받아들여 어떻게 고쳤는지 (1문장)"}}}}}}


def drafts(refs: list[dict], trend: dict | None) -> dict:
    """원본마다 기획자 3명이 초안을 하나씩 → 검수자가 원본별로 점수 → 동료 의견 → 1등 초안을 작성자가 다듬음. 2·3등은 대안으로."""
    import team
    tr = "\n".join(f"- {i['title']}: {i['what']}" for i in (trend or {}).get("items", [])[:10])
    src = "\n\n".join(f"[ref_id {r['id']}] 분야 {r['group']} · @{r['username']} · 좋아요 {r['likes']:,} 답글 {r['replies']:,} 리포스트 {r['reposts']:,}\n{r['text']}" for r in refs)
    items = team.propose((
        "아래는 한국 쓰레드에서 잘 터진 실제 글들이에요. 글마다 우리 계정 초안을 하나씩 써 주세요.\n"
        f"{team.REF_RULE}\n"
        "- 쓰레드에서 잘된 이유 = 첫 줄 훅 종류, 다루는 주제·각도, 길이, 줄바꿈 리듬, 목록·번호 여부, 이모지 쓰는 정도, 끝맺음(질문·저장 유도 등), 말투(반말/존댓말). 이건 그대로.\n"
        "- 분야가 '일반'인 원본(다른 주제로 크게 터진 글)은 모양만 빌리고, 영어·일본어·중국어·뉴스 중 가장 잘 어울리는 분야를 골라 slot에 적고 그 분야로 쓰세요.\n"
        "- 원본이 우리 분야면 같은 주제·각도로, 예시·표현만 원본과 겹치지 않는 우리 것으로 바꾸세요(뉴스면 오늘 경제·AI 소식). 원본 문장을 베끼지 마세요.\n"
        "- 오늘 트렌드를 자연스럽게 쓸 수 있으면 활용하세요. 뉴스는 확실한 사실만, 숫자는 지어내지 마세요(모르면 숫자 빼기).\n"
        f"- 500자 이하.\n\n[오늘 트렌드]\n{tr or '(없음)'}\n\n[잘 터진 원본]\n{src}"),
        DRAFT_ITEM, f"원본마다 1개씩, 모두 {len(refs)}개 (ref_id로 구분)")
    ids = {r["id"] for r in refs}
    items = [x for x in items if x["ref_id"] in ids]
    if not items:
        return {}
    team.review(items, ("ref_id", "slot", "shape", "text"), ref=True, extra=(
        "쓰레드 글 초안이에요. **같은 원본(ref_id)에 기획자 3명이 쓴 초안끼리 비교**해서 점수를 매겨 주세요. "
        "'이해(clear)'는 첫 줄만 보고도 끝까지 읽고 싶은가, '재미'는 답글·저장이 나올 글인가로 보세요."))
    win, alts = {}, {}
    for rid in ids:
        ranked = team.rank([x for x in items if x["ref_id"] == rid])
        if ranked:
            win[rid], alts[rid] = ranked[0], ranked[1:3]
    notes = team.peers(list(win.values()), ("ref_id", "slot", "shape", "text"))
    pol = {}
    try:
        pol = {x["ref_id"]: x for x in team.ask(POLISH, (
            "쓰레드 초안 회의 마지막 단계예요. 초안마다 **그 글을 쓴 기획자**가 되어, 검수자 수정 요청과 동료 의견 중 좋은 것만 반영해 최종 글로 다듬으세요. "
            "원본 모양(길이·줄바꿈 리듬)은 유지, 500자 이하, 사실은 바꾸지 말 것.\n\n" + json.dumps([
                {"ref_id": d["ref_id"], "작성": d["by"], "text": d["text"], "검수": {k: d["review"][k] for k in ("comment", "fix")},
                 "동료 의견": notes.get(d["id"], [])} for d in win.values()], ensure_ascii=False)), effort="medium")["drafts"]}
    except Exception as ex:  # noqa: BLE001
        print(f"다듬기 실패 (검수 1등 그대로): {ex}")
    try:  # 언어 담당자들이 오타·철자·발음·뜻 확인
        texts = {rid: (pol.get(rid) or {}).get("text") or d["text"] for rid, d in win.items()}
        fixed, lang_log = team.lang_check(texts, "쓰레드 초안들")
        for rid in texts:
            pol.setdefault(rid, {})["text"] = fixed.get(rid, texts[rid])
    except Exception as ex:  # noqa: BLE001
        print(f"언어 검수 실패: {ex}")
        lang_log = []
    out = {}
    for rid, d in win.items():
        p = pol.get(rid) or {}
        out[rid] = {**{k: d[k] for k in ("ref_id", "slot", "shape", "why", "borrowed", "by", "review")},
                    "text": (p.get("text") or d["text"])[:500],
                    "log": team.log_of({**d, "one_line": d["text"][:60] + ("…" if len(d["text"]) > 60 else "")}, notes.get(d["id"], []), p.get("reply", "")) + lang_log,
                    "alts": [{k: a[k] for k in ("by", "text", "shape", "review")} for a in alts[rid]]}
    print(f"쓰레드 초안: 원본 {len(out)}개 × 기획자 3명 → 검수 1등 선정 (" +
          ", ".join(f"{k} {sum(v['by'] == k for v in out.values())}" for k in ("기획자 A", "기획자 B", "기획자 C")) + ")")
    return out


def main():
    day = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1] else datetime.now(KST).date()
    pool = grow_pool(day)
    refs = pick(pool, day)
    fs = sorted((ROOT / "posts" / "trends").glob("20*.json"))
    trend = json.loads(fs[-1].read_text(encoding="utf-8")) if fs else None
    ds = drafts(refs, trend) if refs else {}
    for r in refs:
        d = ds.get(r["id"]) or {}
        r["draft"] = {**d, "text": (d.get("text") or "")[:500]}  # 기획자 3명 중 1등 + 대안 2개(draft.alts)
        r["tier"] = "1만+" if r["likes"] >= 10000 else "1천+" if r["likes"] >= 1000 else f"{MIN_LIKES:,}+"
    (DIR / "refs").mkdir(parents=True, exist_ok=True)
    out = {"date": day.isoformat(), "at": datetime.now(KST).strftime("%m-%d %H:%M"), "rule": {"top": TOP_LIKES, "min": MIN_LIKES},
           "pool": len(pool), "refs": refs}
    (DIR / "refs" / f"{day}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    idx = sorted({f.stem for f in (DIR / "refs").glob("20*.json")}, reverse=True)
    (DIR / "refs" / "index.json").write_text(json.dumps(idx), encoding="utf-8")
    print(f"쓰레드 레퍼 {len(refs)}개: " + ", ".join(f"{r['group']}@{r['username']}({r['likes']:,})" for r in refs))


def _refs_file(day: str) -> Path:
    return DIR / "refs" / f"{day}.json"


def save_draft(day: str, rid: str, text: str):
    """대시보드에서 고친 초안 저장."""
    f = _refs_file(day)
    d = json.loads(f.read_text(encoding="utf-8"))
    r = next(x for x in d["refs"] if x["id"] == rid)
    dr = r.setdefault("draft", {})
    dr.setdefault("original", dr.get("text", ""))
    dr.update(text=text.strip()[:500], edited=datetime.now(KST).strftime("%m-%d %H:%M"))
    f.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"초안 저장: {day} {rid} ({len(dr['text'])}자)")


def _alt(p: dict) -> dict:
    return {k: p.get(k) for k in ("id", "url", "username", "group", "likes", "replies", "reposts", "when", "text", "images")}


def swap(day: str, rid: str, to: str = ""):
    """레퍼 하나를 창고의 다른 글로 바꾸고 새 초안. 다음 후보 2개도 같이 남겨 담당자가 고를 수 있게.
    to = 보여 준 후보 중 고른 글 id (지금 글은 후보로 내려감)."""
    f = _refs_file(day)
    d = json.loads(f.read_text(encoding="utf-8"))
    i = next(k for k, x in enumerate(d["refs"]) if x["id"] == rid)
    old = d["refs"][i]
    pool = load_pool()
    if to:
        alts = old.get("alts") or []
        new = dict(pool.get(to) or next((a for a in alts if a["id"] == to), {}))
        if not new:
            print(f"고른 후보({to})를 찾지 못했어요"); return
        rest = [a for a in alts if a["id"] != to] + [_alt(old)]
    else:
        skip = {x["id"] for x in d["refs"]} | set(d.get("swapped", []))
        for g in sorted((DIR / "refs").glob("20*.json"))[-14:]:
            skip |= {x["id"] for x in json.loads(g.read_text(encoding="utf-8"))["refs"]}
        cand = [p for p in pool.values() if p["id"] not in skip and p["likes"] >= MIN_LIKES]
        cand.sort(key=lambda p: (p["group"] != old["group"], -p["likes"]))  # 같은 분야 먼저
        if not cand:
            print("바꿀 글이 없어요 (기준에 맞는 새 글이 모자람)"); return
        new, rest = dict(cand[0]), [_alt(p) for p in cand[1:3]]
        d.setdefault("swapped", []).extend([rid] + [p["id"] for p in cand[:3]])
    fs = sorted((ROOT / "posts" / "trends").glob("20*.json"))
    dr = drafts([new], json.loads(fs[-1].read_text(encoding="utf-8")) if fs else None).get(new["id"]) or {}
    new["draft"] = {**dr, "text": (dr.get("text") or "")[:500]}
    new["tier"] = "1만+" if new["likes"] >= 10000 else "1천+"
    new["alts"] = rest
    d["refs"][i] = new
    f.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"레퍼 바꿈: @{old['username']} → @{new['username']} ({new['likes']:,}) · 다른 후보 " + ", ".join(f"@{a['username']}" for a in rest))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "save":
        save_draft(sys.argv[2], sys.argv[3], os.environ.get("TEXT", ""))
    elif len(sys.argv) > 1 and sys.argv[1] == "swap":
        swap(sys.argv[2], sys.argv[3], os.environ.get("TO", ""))
    else:
        main()
