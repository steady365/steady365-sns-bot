# 스티디365 인스타·쓰레드 자동 게시 봇

매일 12:30(KST)에 GitHub Actions가 실행돼서:

1. Claude(claude-opus-5-5)가 오늘의 외국어 표현 콘텐츠를 만들고 (요일별 영어/일본어/중국어 로테이션, 최근 표현 중복 방지)
2. 브랜드 카드 이미지(1080×1350)를 그린 뒤
3. 인스타그램 피드 + 쓰레드에 같은 이미지로 각각 맞춤 문구를 올립니다.

| 파일 | 역할 |
|---|---|
| `config.py` | 브랜드 톤, 요일별 언어, 주제, 해시태그, 색상 — **콘텐츠 방향은 여기만 고치면 됨** |
| `generate.py` | Claude 호출 (구조화된 JSON 출력) |
| `render.py` | 카드 이미지 생성 (광고 소재와 같은 스타일: 배경 사진 + Gmarket Sans 제목 + 카톡 알림톡 폰) |
| `setup_secrets.py` | 발급받은 토큰을 붙여넣으면 장기 토큰 교환 + GitHub Secrets 등록을 한 번에 |
| `assets/` | 폰트(Gmarket Sans·Pretendard), 주제별 배경 사진, 마스코트 |
| `publish.py` | Meta 공식 API (Instagram Graph API, Threads API) |
| `bot.py` | 실행 진입점 |
| `posts/YYYY-MM-DD/` | 날짜별 카드·문구·게시 결과 기록 |

---

## 지금 운영 방식 (검수 후 게시)

- **매일 07:00 KST**: 영어·일본어·중국어·오늘의 뉴스 4개 슬롯에 시안이 3개씩 생성돼요. 이때는 **게시하지 않아요**.
  - 요일별로 **릴스 / 캐러셀 / 카드**가 섞여요(주당 릴스 13 · 정적 15). 편성표와 검수 기준은 [제작 가이드](docs/production-guide.md), 근거는 [형식 분석](docs/format-strategy.md)
  - 릴스: 원어민 음성이 들어간 세로 영상 자동 렌더 + 사람이 직접 찍을 수 있는 장면별 대본
  - 뉴스: 웹 검색으로 고른 뉴스를 롱블랙·뉴닉 톤으로 (캐러셀 또는 릴스)
- **검수 화면**: https://steady365.github.io/steady365-sns-bot/
- **게시**: Claude에게 "2026-12-08 영어 시안 2번 게시해줘"라고 말하거나, Actions → *검수 완료 시안 게시* → 날짜·슬롯·번호·확인란 "게시" 입력.
- **경쟁사 레퍼런스 분석** (`research/`): 매주 월요일 경쟁 계정 게시물을 수집 → `criteria.json` 기준(S 10만+, A 1만+, B 계정 중간값 3배+)으로 레퍼런스 선별 → Claude가 `playbook.json`·`report.md` 작성 → 시안 생성 때 자동 반영. 계정 목록은 `research/competitors.json`.
  - 인스타 토큰에 `instagram_manage_insights` 권한이 있어야 다른 계정 게시물을 읽을 수 있어요.

## 설정 (처음 한 번, 약 30~40분)

> Meta 개발자 화면은 자주 바뀌어서 메뉴 이름이 조금 다를 수 있어요.

### 1. GitHub 저장소 만들기
- **공개(Public) 저장소**로 만들고 이 폴더 내용을 올립니다.
  인스타·쓰레드 서버가 이미지를 URL로 가져가야 해서 이미지가 공개 주소에 있어야 해요.
  (토큰 같은 비밀값은 코드가 아니라 GitHub Secrets에 저장되므로 공개돼도 안전합니다.)
- 저장소 → Settings → Actions → General → Workflow permissions를 **Read and write**로 설정.

### 2. Claude API 키
- https://console.anthropic.com → API Keys에서 키 발급
- 예상 비용: 하루 1회 호출, **월 약 2~3달러**

### 3. 인스타그램 토큰 (`IG_USER_ID`, `IG_ACCESS_TOKEN`)
1. https://developers.facebook.com → 앱 만들기 → 유형 **비즈니스**
2. 앱에 **Instagram** 제품 추가 (Facebook 로그인 방식)
3. [그래프 API 탐색기](https://developers.facebook.com/tools/explorer)에서 앱을 선택하고 권한
   `instagram_basic`, `instagram_content_publish`, `pages_show_list`, `pages_read_engagement`, `business_management`
   을 체크한 뒤 **사용자 토큰 생성**
4. 장기 토큰으로 교환 (브라우저 주소창이나 탐색기에서):
   `GET https://graph.facebook.com/v23.0/oauth/access_token?grant_type=fb_exchange_token&client_id={앱ID}&client_secret={앱시크릿}&fb_exchange_token={3번토큰}`
5. 장기 토큰으로 `GET /me/accounts` → 스티디365 페이지의 `access_token`이 **만료되지 않는 페이지 토큰** → 이게 `IG_ACCESS_TOKEN`
6. `GET /{페이지ID}?fields=instagram_business_account` → 나온 id가 `IG_USER_ID`

### 4. 쓰레드 토큰 (`THREADS_USER_ID`, `THREADS_ACCESS_TOKEN`)
1. 같은 앱(또는 새 앱)에 **Threads API 액세스** 사용 사례 추가, 권한 `threads_basic`, `threads_content_publish`
2. 앱 역할 → **Threads 테스터**에 스티디365 쓰레드 계정 추가 →
   쓰레드 앱/웹 → 설정 → 계정 → 웹사이트 권한 → 초대 수락
3. 앱 대시보드의 **User Token Generator**에서 토큰 생성
4. 장기 토큰(60일)으로 교환:
   `GET https://graph.threads.net/access_token?grant_type=th_exchange_token&client_secret={앱시크릿}&access_token={3번토큰}`
5. `GET https://graph.threads.net/v1.0/me?fields=id,username&access_token={장기토큰}` → `id`가 `THREADS_USER_ID`

쓰레드 토큰은 60일마다 만료되는데, `refresh-threads-token.yml`이 매월 1일·15일에 자동 연장합니다.
이를 위해 아래 `GH_PAT`가 필요해요.

### 5. GitHub 개인 토큰 (`GH_PAT`)
- GitHub → Settings → Developer settings → Fine-grained tokens → 이 저장소만 선택,
  권한 **Secrets: Read and write** → 발급

### 6. Secrets 등록
저장소 → Settings → Secrets and variables → Actions → New repository secret:

| 이름 | 값 |
|---|---|
| `ANTHROPIC_API_KEY` | 2번 |
| `IG_USER_ID` / `IG_ACCESS_TOKEN` | 3번 |
| `THREADS_USER_ID` / `THREADS_ACCESS_TOKEN` | 4번 |
| `GH_PAT` | 5번 |

### 7. 첫 실행
Actions 탭 → **매일 인스타·쓰레드 게시** → Run workflow. 성공하면 다음 날부터 매일 자동으로 올라갑니다.
실패하면 GitHub가 이메일로 알려줘요. 다시 실행하면 이미 올라간 플랫폼은 건너뛰고 실패한 쪽만 다시 올립니다.

---

## 자주 바꿀 것
- **게시 시간**: `.github/workflows/daily-post.yml`의 `cron` (UTC 기준, KST −9시간)
- **요일별 언어·주제·말투·해시태그**: `config.py`
- **카드 디자인**: `render.py`
- **한쪽만 끄기**: workflow env에 `SKIP_THREADS: "1"` 또는 `SKIP_INSTAGRAM: "1"`

## 로컬에서 카드 미리보기
```
pip install -r requirements.txt
python -m playwright install chromium
python bot.py generate --sample      # API 없이 예시 카드 → sample/card.jpg
```
