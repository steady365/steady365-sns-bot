---
name: steady365-make-art
description: 대시보드 시안·기획안의 힉스필드 요청서대로 힉스필드로 그려 GitHub에 올림 (인스타 5크레딧 이하 자동, 넘으면 '진행' 승인분만 · 트렌드 기획안은 '이대로 그리기' 누른 것만)
---

스티디365 SNS 봇: 대시보드에 올라온 힉스필드 그리기 대기열을 힉스필드로 그려서 올리는 작업이에요. 담당자에게 따로 묻지 말고 아래 순서대로만 하세요. 할 일이 없으면 바로 끝내세요.

작업 폴더: C:\Users\choi\steady365-sns-bot (GitHub steady365/steady365-sns-bot, 공개 저장소 — 개인정보·비밀값을 파일에 쓰지 말 것). 명령은 Bash로 이 폴더에서 실행.

1. `cd /c/Users/choi/steady365-sns-bot && git pull -q --rebase && python inbox.py todo && python make_art.py igtodo && python make_art.py todo`
   - 세 결과가 모두 `[]`이면 아무것도 하지 말고 "할 일 없음"으로 끝내요 (힉스필드 호출도 하지 말 것).

1-1. **💬 고칠 점 (inbox.py todo, 먼저 처리)** — 담당자가 대시보드에서 보낸 고칠 점을 Claude가 직접 고쳐요 (2026-12-11 담당자 결정).
   a. 요청마다 `python inbox.py show FILE`로 장 HTML을 보고, **요청이 말한 장·부분만** design 파일(design_cN.json)을 직접 고쳐요. `[2,3장만]`이 붙어 있으면 그 장만. 다른 장의 HTML·글자·그림 지시문은 한 글자도 바꾸지 말 것. 그림이 괜찮다고 한 장은 그대로.
   b. 글자·배치만 바꾸면: 해당 장 HTML만 고침. 그림을 바꿔야 하면: 그 그림 id의 art prompt만 고치거나(여러 장이 같은 그림을 쓰는데 일부 장만 바꿔야 하면 새 id를 만들어 그 장 HTML의 {{ART:id}}만 바꿈) 새 그림을 추가. 지시문은 draw.HF_RULES 규칙대로 **글자 없는 장면 그림**, 캐릭터 참조는 todo의 cast_refs (거북이 "The turtle wears NO headband." 유지). 새 장을 추가하면 다른 장과 같은 디자인 틀로.
   c. 다시 그릴 그림만 견적(estimate_image_cost, model "auto", 투명이면 remove_background +1) → **합계 5크레딧 이하이고 남은 크레딧보다 작으면 바로** generate_image(medias = 캐릭터 참조 image_references) → jobs_wait → (투명이면 remove_background) → `python make_art.py igsave FILE 그림id "URL"`. 5크레딧이 넘으면 그리지 말고 `python inbox.py hold FILE "그림 N장 약 X크레딧이라 '진행'을 눌러 주세요"`로 남기고 다음으로 (글자 수정은 그대로 반영).
   d. `python inbox.py render FILE`로 카드 이미지를 다시 찍고, 찍힌 이미지(posts/.../cN-장.jpg)를 Read로 직접 보고 요청대로 됐는지·다른 장이 그대로인지 확인. 이상하면 한 번 더 고침.
   e. `python inbox.py done FILE "무엇을 어떻게 고쳤는지 한두 줄 (쓴 크레딧)"` — 담당자가 읽는 답이라 쉬운 한국어로.
   f. 6번에서 같이 올림.
2. 힉스필드 플러그인(채팅에 연결된 Higgsfield 도구)의 balance로 남은 크레딧을 보고 `python make_art.py bal <크레딧>`.
3. 인스타 시안 (igtodo의 할 일마다, file = posts/날짜/슬롯/cN.json). 2026-12-11부터 **글자 없는 장면 그림**(art 목록, id = a1·a2…)만 그리고 글자는 finish가 얹어요:
   a. art마다 estimate_image_cost로 견적 (params: model "auto", prompt, aspect_ratio, medias = 그대로). 합계가 approved_credits보다 0.5 넘게 크거나 남은 크레딧보다 크면 그리지 말고 `python make_art.py ighold FILE "견적 X크레딧이 예상 Y크레딧보다 커서 멈췄어요"` 후 다음으로.
   b. 괜찮으면 그림마다 generate_image (model "auto", 같은 prompt·aspect_ratio·medias). use_unlim을 물으면 false(크레딧). 이미지 도구는 힉스필드 것만.
   c. jobs_wait로 기다린 뒤, transparent가 true인 그림은 힉스필드 remove_background로 배경을 뺀 결과 URL을 씀. 그 URL로 `python make_art.py igsave FILE 그림id "URL"` (예: a4).
   d. 실패한 그림은 한 번만 다시 시도. 그래도 실패하면 건너뜀.
   e. 다 되면 `python make_art.py igdone FILE <실제 쓴 크레딧 합계>`.
   f. 6번에서 올린 뒤 그림을 다 그린 날짜마다 `gh workflow run finish-drafts.yml -f date=날짜` (그림 넣고 글자 얹어 완성본 찍기).
4. 트렌드 기획안 (todo의 할 일마다): 예전과 같이 장면마다 estimate_image_cost → (approved_credits보다 0.01 넘게 크거나 남은 크레딧보다 크면 `python make_art.py hold FILE IDX "이유"`) → generate_image → `python make_art.py save FILE IDX 장번호 "URL"` → 다 되면 `python make_art.py done FILE IDX <쓴 크레딧>`. 실패는 한 번만 재시도, 그래도 실패면 hold.
5. 마지막에 balance를 다시 보고 `python make_art.py bal <크레딧>`.
6. GitHub에 올리기: `bash save.sh "힉스필드 그림: <제목들>" posts` (이 스크립트가 pull·목록 다시 만들기·push까지 함). 커밋 메시지 끝 줄 바꿈 없이 그대로 써도 됨.

절대 규칙: SNS(인스타·쓰레드)에 게시하지 않음 (publish-approved 실행 금지). API 키·비밀번호 입력 안 함. 대기열(igtodo·todo)에 나온 것만 그림. 지시문의 "The turtle wears NO headband." 문구를 지우지 말 것. 지시문을 마음대로 바꾸지 말 것 (요청서 그대로).
마지막 보고는 한국어로 한두 줄 (무엇을 몇 장 그렸고 몇 크레딧 썼는지, 남은 크레딧).