"""잘된 게시물의 실제 화면(fetch_visuals.py가 받은 이미지·릴스 프레임)을 Claude가 직접 보고,
형식별 '제목·구성 규칙'을 research/design_playbook.json 으로 정리한다. 생성(generate.py)이 이걸 읽어 쓴다.

화면 자체(이미지)는 저장소에 올리지 않고, 규칙 요약만 남긴다.
"""
import base64
import io
import json
from datetime import date
from pathlib import Path

import anthropic
from PIL import Image

HERE = Path(__file__).parent
VIS = HERE / "visuals"
OUT = HERE / "design_playbook.json"
MODEL = "claude-opus-5-5"
MAX_IMAGES = 40

RULES = {"type": "object", "additionalProperties": False,
         "required": ["format", "layout", "title_rules", "structure", "avoid"],
         "properties": {"format": {"type": "string", "enum": ["reel", "carousel", "image"]},
                        "layout": {"type": "string", "description": "화면 배치 요약 (2~3문장)"},
                        "title_rules": {"type": "array", "items": {"type": "string"}, "description": "제목·훅 글쓰기 규칙 3~6개"},
                        "structure": {"type": "array", "items": {"type": "string"}, "description": "장(또는 장면) 순서 규칙 3~6개"},
                        "avoid": {"type": "array", "items": {"type": "string"}}}}
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["summary", "formats"],
          "properties": {"summary": {"type": "array", "items": {"type": "string"}},
                         "formats": {"type": "array", "items": RULES}}}


def _img(p: Path) -> dict:
    im = Image.open(p).convert("RGB")
    im.thumbnail((1000, 1000))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=80)
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                        "data": base64.b64encode(buf.getvalue()).decode()}}


def main():
    index = json.loads((VIS / "index.json").read_text(encoding="utf-8"))
    # 국내 계정(캡션에 한글) 먼저 — 우리와 같은 시장의 화면이 더 쓸모 있다
    index.sort(key=lambda x: (not any("가" <= ch <= "힣" for ch in x["caption"][:80]), -x["like_count"]))
    content, used = [], 0
    for x in index:
        d = VIS / x["dir"]
        files = ["cover.jpg", "frames.jpg"] if x["format"].startswith("릴스") else x["files"][:2]
        imgs = [d / f for f in files if (d / f).exists()]
        if not imgs or used + len(imgs) > MAX_IMAGES:
            continue
        content.append({"type": "text", "text": f"[{x['format']} · {x['group']} · @{x['username']} · 좋아요 {x['like_count']:,} · "
                                                f"계정 평균 대비 {x['x_median']}배] 캡션: {x['caption'][:120]}"})
        content += [_img(p) for p in imgs]
        used += len(imgs)
    content.append({"type": "text", "text":
        "위는 외국어·뉴스 분야에서 실제로 잘된 인스타그램 게시물의 화면입니다(릴스는 커버 + 시간순 프레임 모음). "
        "스티디365(카톡으로 매일 외국어 표현을 보내 주는 구독 서비스)가 자동으로 만드는 릴스·캐러셀·단일 이미지에 쓸 "
        "'제목·구성 규칙'을 형식별로 정리해 주세요. 화면에서 실제로 보이는 것만 근거로, 문구를 베끼지 말고 구조를 일반화하세요. "
        "제목 줄 수와 글자 수, 첫 장/첫 장면에서 보이는 것, 장면·장 순서, 자막 방식, 마지막 장의 행동 유도를 구체적으로 쓰세요."})
    client = anthropic.Anthropic()
    with client.beta.messages.stream(
        model=MODEL, max_tokens=32000,
        betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        thinking={"type": "adaptive"},
        output_config={"effort": "high", "format": {"type": "json_schema", "schema": SCHEMA}},
        system="당신은 인스타그램 교육 콘텐츠의 아트 디렉터입니다. 보이는 것만 근거로 간결하게 씁니다.",
        messages=[{"role": "user", "content": content}],
    ) as stream:
        resp = stream.get_final_message()
    if resp.stop_reason in ("refusal", "max_tokens"):
        raise RuntimeError(f"디자인 분석 실패: {resp.stop_reason}")
    pb = json.loads(next(b.text for b in resp.content if b.type == "text"))
    pb["updated"] = date.today().isoformat()
    pb["images_seen"] = used
    OUT.write_text(json.dumps(pb, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"디자인 분석: 이미지 {used}장 → {OUT.name}")


if __name__ == "__main__":
    main()
