# Meta 해시태그 검색 승인 신청 가이드

**목표:** 앱 `Steady365 Auto Post`에 **Instagram Public Content Access** 기능을 승인받아 #영어공부, #일본어공부 같은 해시태그의 인기 게시물을 매주 무료로 자동 수집하기.

**지금 상태 (2026-12-08)**
- 앱에 Instagram Public Content Access 추가 완료 → "테스트 준비 완료"
- 수집 코드(`research/hashtags.py`), 테스트 실행(`해시태그 검색 테스트` 워크플로), 대시보드 표시 완료
- 개인정보처리방침 페이지: https://steady365.github.io/steady365-sns-bot/privacy.html

---

## 직접 하셔야 하는 일 (순서대로)

### 1. 비즈니스 인증 (가장 오래 걸려요: 보통 1~5영업일)
1. [비즈니스 설정 → 보안 센터](https://business.facebook.com/settings/security)에 들어가서 **인증 시작**을 누릅니다.
2. 사업자등록증의 **상호·주소·전화번호를 똑같이** 입력합니다. 띄어쓰기와 (주) 표기까지 맞춰야 통과가 빨라요.
3. 서류로 **사업자등록증**(PDF나 사진)을 올립니다.
4. 인증 방법은 이메일·전화·문자 중 편한 것을 고르세요. 이메일은 회사 도메인 메일일수록 잘 통과돼요.

### 2. 앱 기본 설정 채우기
[앱 설정 → 기본 설정](https://developers.facebook.com/apps/1704096311103715/settings/basic/)에서:

| 항목 | 넣을 값 |
|---|---|
| 개인정보처리방침 URL | `https://steady365.github.io/steady365-sns-bot/privacy.html` |
| 사용자 데이터 삭제 | "데이터 삭제 안내 URL" 선택 → `https://steady365.github.io/steady365-sns-bot/privacy.html#ko` |
| 앱 아이콘 | 1024×1024 스티디365 로고 |
| 카테고리 | 교육 (Education) |
| 연락처 이메일 | 회사 이메일 |

### 3. 테스트 호출 남기기 (제가 할 수 있어요)
심사 신청 전 30일 안에 **성공한 API 호출이 1번 이상** 있어야 신청 버튼이 켜져요. GitHub의 `해시태그 검색 테스트` 워크플로를 실행하면 됩니다. Claude에게 "해시태그 테스트 돌려줘"라고 말해도 돼요.

### 4. 화면 녹화 (아래 대본대로, 1~2분)

### 5. 심사 제출
[앱 검수 → 권한 및 기능](https://developers.facebook.com/apps/1704096311103715/app-review/permissions/)에서 **Instagram Public Content Access → 고급 액세스 요청**을 누르고, 아래 영어 문구와 녹화 영상을 넣어 제출합니다. 결과는 보통 1~2주 안에 나와요.

### 6. 승인 후
앱을 **라이브(게시됨)** 로 바꿉니다. 기존 인스타·쓰레드 자동화는 그대로 동작해요. 다음 주 월요일 정기 분석부터 해시태그 데이터가 자동으로 들어갑니다.

---

## 심사 제출 문구 (영어 그대로 복사)

### "How will your app use this feature?"
```
Steady365 is a Korean language-learning subscription service (daily lessons delivered via KakaoTalk). This app is an internal tool used only by our own team to run our Instagram Business account @steady365.co. It has no public users and no login for third parties.

We use Instagram Public Content Access (Hashtag Search) once a week to look up a fixed list of fewer than 20 education hashtags (e.g. #영어공부 "English study", #일본어공부 "Japanese study", #중국어공부 "Chinese study", #경제뉴스 "economy news"). For each hashtag we call ig_hashtag_search and then /{hashtag-id}/top_media with the fields id, caption, like_count, comments_count, media_type, permalink and timestamp.

The results are used only to understand which topics and formats (carousel, reel, image) perform well in language-learning content, so that our team can plan better educational posts for our own account. The data is shown in an internal dashboard and summarised into aggregate statistics. We do not collect usernames or profile information, we do not contact, track or profile individual users, and we do not share or sell the data. Raw media data is deleted after 90 days.
```

### "Step-by-step instructions for the reviewer"
```
1. Open our internal dashboard: https://steady365.github.io/steady365-sns-bot/ and scroll to the section "해시태그 인기 게시물" (Hashtag top posts).
2. Each tab is one hashtag (e.g. #영어공부). The list shows the current top media for that hashtag, with media type, like count, comment count and a link to the original public post. No usernames are shown or stored.
3. The data is refreshed weekly by a scheduled job (GitHub Actions) that calls ig_hashtag_search and top_media with our Instagram Business account's user_id.
4. Our team reads this together with our competitor analysis report and uses it to plan our own daily educational posts.
The screencast shows the scheduled job running, the API responses, and the dashboard.
```

### 데이터 처리 질문 (Data handling) 답변 가이드
| 질문 | 답 |
|---|---|
| 데이터 처리자/서비스 제공자가 있나요? | Yes — GitHub (storage, scheduled jobs), Anthropic (drafting our own posts) |
| 데이터를 받는 국가 | United States (GitHub, Anthropic) |
| 국가 기관의 데이터 요청을 받은 적 있나요? | No |
| 그런 요청을 처리하는 정책 | "We review any such request for legality, challenge it where appropriate, and disclose only the minimum required." |

---

## 화면 녹화 대본 (1~2분, 소리 없이 자막만 있어도 돼요)

녹화 도구: Windows는 **Win + Alt + R**(Xbox Game Bar)이나 **캡처 도구**의 녹화 기능을 쓰세요. 화면은 영어 자막이 있으면 좋아요(PowerPoint나 영상 편집기로 간단히 넣거나, 아래 문장을 메모장에 크게 띄워 두고 함께 찍어도 됩니다).

| 시간 | 화면 | 자막(영어) |
|---|---|---|
| 0:00~0:10 | 인스타 @steady365.co 프로필 | "This is our Instagram Business account. The app is an internal tool for this account only." |
| 0:10~0:30 | GitHub → Actions → `해시태그 검색 테스트` → Run workflow (tag: 영어공부) → 실행 로그 열기 | "Our weekly job calls ig_hashtag_search and top_media for a fixed list of education hashtags." |
| 0:30~0:45 | 로그에서 `hashtag id …`와 게시물 목록(좋아요·댓글·링크) 확대 | "The API returns public top media: type, like count, comment count, permalink. No usernames." |
| 0:45~1:15 | 대시보드 → "해시태그 인기 게시물" 섹션 → 탭 2~3개 눌러 보기 → 게시물 하나 클릭해서 원본 열기 | "Our team reviews top posts per hashtag to learn which formats work in language education." |
| 1:15~1:30 | 대시보드 위쪽 "경쟁사 레퍼런스 분석"과 오늘 시안 화면 | "We use these insights to plan our own daily educational posts, which are reviewed before publishing." |
| 1:30~1:40 | 개인정보처리방침 페이지 | "Data is used only in aggregate and deleted after 90 days. Privacy policy: steady365.github.io/steady365-sns-bot/privacy.html" |

---

## 반려되면 자주 나오는 이유와 대응
- **"영상에서 기능 사용이 안 보임"** → 대시보드에서 해시태그 탭을 실제로 누르고, API 호출 로그를 확대해서 다시 찍기
- **"개인정보처리방침 URL 접속 불가"** → 위 URL이 열리는지 시크릿 창에서 확인
- **"비즈니스 인증 미완료"** → 1번부터 마무리 후 재신청
- **"사용 목적이 불명확"** → 위 문구에 "fixed list of fewer than 20 hashtags", "no usernames", "aggregate only"가 꼭 들어가 있는지 확인
