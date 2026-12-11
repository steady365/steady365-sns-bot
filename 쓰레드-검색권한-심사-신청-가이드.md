# 쓰레드 검색 권한(threads_keyword_search) 심사 신청 가이드

목표: 메타 앱 **"Steady365 Auto Post"**에 쓰레드 키워드 검색 권한을 받아서, 남의 공개 쓰레드 글(인기순)을 분석에 쓰는 것.
지금은 권한이 없어서 검색하면 **우리 글만** 나와요.

---

## 0. 미리 준비된 것 (제가 해 둔 것)

| 준비물 | 상태 | 주소 |
|---|---|---|
| 개인정보처리방침 | ✅ 쓰레드 검색 항목까지 추가함 | https://steady365.github.io/steady365-sns-bot/privacy.html |
| 정보 삭제 요청 안내 | ✅ 위 페이지 6번 항목 | https://steady365.github.io/steady365-sns-bot/privacy.html#ko |
| 검색 결과를 쓰는 화면 | ✅ 대시보드 🧵 쓰레드 메뉴 | https://steady365.github.io/steady365-sns-bot/ |
| 검색하는 코드 | ✅ 승인되면 바로 동작 | (봇 안에 이미 있음) |

## 1. 권한 추가하기 (직접)

1. https://developers.facebook.com/apps 접속 → **Steady365 Auto Post** 앱 선택
2. 왼쪽 **사용 사례(Use cases)** → **Threads API 액세스** → **사용자 지정(Customize)**
3. 권한 목록에서 **threads_keyword_search** 옆 **추가(Add)**
4. 왼쪽 **앱 설정 → 기본 설정**에서 아래가 채워져 있는지 확인
   - 개인정보처리방침 URL: 위 privacy.html 주소
   - 데이터 삭제 지침 URL: 위 privacy.html#ko 주소
   - 앱 아이콘: 512×512~1024×1024 PNG (스티디365 로고)
   - 카테고리: 교육(Education) 또는 비즈니스

## 2. 테스트 호출 한 번 하기 (제가 합니다)

메타는 심사 전에 **그 권한으로 실제 호출을 한 기록**이 있어야 "심사 요청" 버튼이 켜지는 경우가 많아요.
1번을 하시고 알려 주시면, 제가 쓰레드 분석을 한 번 돌려서 호출 기록을 남길게요.
(이때 열쇠를 새로 받아야 하면, 대시보드 연결 화면에서 직접 다시 로그인하시면 돼요. 열쇠는 제가 만지지 않아요.)

## 3. 심사 요청하기 (직접)

왼쪽 **앱 검수(App Review) → 요청(Requests)** → threads_keyword_search **심사 요청**.
설명 칸은 영어로 써야 해서, 아래를 그대로 붙여 넣으세요.

### ✍️ "이 권한을 어떻게 쓰나요?" 칸에 붙여 넣을 글

```
Steady365 is a Korean language-learning brand (English, Japanese, Chinese) that also shares a daily economy/AI news summary on Instagram and Threads (@steady365.co).

We use threads_keyword_search only inside our internal content-planning dashboard, which is used by our own administrators. It is not a public app and no outside users log in.

How we use it:
1. Once a day, our dashboard searches a fixed list of about 10 topic keywords related to our niche (for example "영어공부" (English study), "일본어" (Japanese), "중국어" (Chinese), "재테크" (personal finance), "AI") with search_type=TOP.
2. From the public posts returned, we read the text, permalink, media type and timestamp, and analyze which post formats (e.g. a short tip followed by a question, numbered lists) get strong engagement in our niche.
3. The dashboard shows our team a summary of these patterns and links to a few example posts, so we can write better original posts for our own Threads account.

What we do NOT do: we never republish, copy or repost other people's posts, never contact or message the authors, never build profiles of individual users, and never sell or share the data. Post data is kept for at most 90 days and then deleted, keeping only aggregate statistics, as described in our privacy policy.

Volume: about 10 searches per day, well below the rate limit.
```

### 🎥 화면 녹화 (1~2분, 영어 자막이나 말 없이도 OK)

메타 심사자는 "이 권한이 실제로 어디에 쓰이는지"를 화면으로 보고 싶어 해요. 이 순서로 녹화하세요.

1. 대시보드 접속 (https://steady365.github.io/steady365-sns-bot/) → 위쪽 **🧵 쓰레드** 메뉴 클릭
2. **새로 분석하기** 버튼 클릭 → 작업이 돌아가는 모습 (기다리는 부분은 잘라도 돼요)
3. 결과 화면 천천히 스크롤
   - "근거: 쓰레드 공식 검색 인기 글 N개" 문구
   - **잘 터지는 글 유형** 카드
   - **참고한 실제 인기 글** 링크 목록 (하나 눌러서 threads.com 원글로 이동)
   - **오늘 바로 올릴 쓰레드 초안** (우리가 직접 쓴 글이라는 점)
4. 개인정보처리방침 페이지를 잠깐 보여 주기

녹화 도구: 윈도우 `Win + Alt + R` (Xbox Game Bar) 또는 `Win + Shift + S` → 녹화.

> 참고: 승인 전에는 검색 결과가 우리 글뿐이라 "N개"가 0으로 나와요. 메타도 이 상태를 알고 있어서 괜찮아요. 화면에서는 **어디에 보여 주는지**가 핵심이에요.

## 4. 그 밖에 요구받을 수 있는 것

- **사업자 인증(Business Verification)**: 요구되면 사업자등록증 등 서류 제출. 이 경우 며칠 더 걸려요.
- **앱 게시(Live 모드)**: 일부 권한은 앱이 "게시됨" 상태여야 해요. 왼쪽 **게시(Publish)** 메뉴에서 켜면 돼요 (위 1-4 준비물이 있어야 켜져요).
- **반려되면**: 반려 사유를 캡처해서 보여 주세요. 설명 글·녹화를 고쳐 드릴게요.

## 5. 승인 후

- 할 일 없음. 다음 쓰레드 분석부터 자동으로 남의 인기 글 수백 개가 들어가요.
- 혹시 결과가 여전히 우리 글만 나오면, 대시보드 연결에서 쓰레드 로그인을 한 번 다시 해서 새 열쇠를 받으면 돼요.
