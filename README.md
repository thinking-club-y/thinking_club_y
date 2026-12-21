# Thinking Note · 처음 시작하기

한 단계 아래의 **확인**을 통과한 뒤 다음으로 이동하세요. 가입과 권한 승인은 계정 소유자가 진행합니다. 비밀번호·토큰·키는 채팅으로 보내지 마세요.

## 1. 가입 없이 첫 카드 만들기

Studio.html을 Chrome 또는 Safari에서 엽니다. 예술·문화 질문을 한 줄 바꾸고 JPEG 저장을 누르세요. 날짜를 바꾸면 분야와 색도 바뀝니다. 다른 날짜를 추가하거나 example.json을 불러오세요. ‘전체 JSON 저장’은 나중에 다시 편집할 원고, ‘전체 JPEG 묶음 저장’은 날짜별 완성 이미지입니다. 브라우저 자동 저장은 브라우저와 파일 위치에 따라 달라지므로 JSON을 보관하세요.

**확인** 다운로드한 그림의 크기가 1080×1350이고 한글, 영어, 하단 두 줄 로고가 모두 보입니다. 브라우저와 클라우드의 글꼴 차이로 줄이 갈리는 위치는 다를 수 있습니다. 발행용 최종본은 아래 preview의 JPEG입니다.

## 2. GitHub 무료 저장소 만들기

github.com에서 Sign up → 이메일 인증. desktop.github.com에서 GitHub Desktop을 설치하고 로그인하세요. File → New repository에서 이름을 thinking-note로 정하고 Create repository를 누르세요. Repository → Show in Finder로 새 폴더를 여세요. 배포 ZIP을 푼 ThinkingNote 폴더의 **내용물**을 여기에 복사합니다. Mac에서는 Command+Shift+. 로 숨김 파일을 표시해 .github 폴더와 .gitignore도 복사하세요. Desktop에서 변경 목록을 확인하고 Summary에 Initial setup 입력 → Commit → Publish repository. **Keep this code private를 해제**해야 무료 공개 표준 실행기를 사용하는 이 프로젝트가 작동합니다. 원고·초안 이미지·게시 이력·컨테이너 ID는 공개됩니다. 이 공개 범위를 원할 때만 진행하세요.

**확인** 웹 저장소 첫 화면에 Studio.html, daily.py, .github/workflows/daily.yml이 있습니다. Settings → Actions → General에서 Actions 실행과 Workflow permissions의 Read and write permissions를 허용하세요. 기본 브랜치에 자동 이력 커밋을 허용해야 합니다. GitHub 개인 Settings → Notifications → Actions에서 메일 및 실패 알림을 켜세요.

## 3. Gemini Free Tier 연결 및 첫 클라우드 테스트

aistudio.google.com에서 Google 계정으로 로그인 → API Keys → 새 전용 프로젝트와 키를 만드세요. 사용 등급이 Free이며 Cloud Billing 계정이 연결되지 않았는지 확인하세요. 가격표에서 텍스트 입력과 출력이 모두 무료인 모델을 선택하세요. 예시는 gemini-3.7-flash입니다. 해당 프로젝트의 모델 목록과 가격표가 일치할 때만 사용하세요. 유료 전환, 결제 계정 연결, 유료 도구 활성화는 필요 없습니다.

GitHub 저장소 Settings → Secrets and variables → Actions로 이동합니다. Secrets 탭의 New repository secret에 GEMINI_KEY를 등록합니다. Variables 탭의 New repository variable에 GEMINI_MODEL을 선택한 모델명으로 등록합니다. 무료 Gemini 프로젝트와 공개 표준 실행기를 확인한 뒤 FREE_CONFIRMED를 YES로 설정합니다. AUTO_ENABLED는 비워 두세요.

Actions → Thinking Note → Run workflow → preview를 선택해 실행하세요. 초록 체크 후 Code 탭의 editions/오늘날짜/card.jpg와 card.json을 여세요. **확인** 오슬로 오늘의 분야, 한영 질문, 댓글 초대, 해시태그가 맞고 글자가 잘리지 않습니다. 같은 날 다시 preview해도 같은 원고를 씁니다. 에디터에서 card.json을 열어 편집할 수 있습니다. 에디터 저장은 로컬 사본에 적용됩니다.

## 4. Cloudinary 무료 계정

cloudinary.com에서 Free로 가입하고 이메일 인증 → Console에서 Product Environment의 Cloud name을 확인합니다. Settings → API Keys에서 전용 키를 만들어 Cloud name, API Key, API Secret을 각각 GitHub Secrets의 CLOUD_NAME, CLOUD_KEY, CLOUD_SECRET에 저장하세요. Settings → Billing의 Free 표시와 유료 애드온이 없는지 확인하세요. 결제수단 등록이나 업그레이드가 필요한 화면에서는 멈추세요.

**확인** Free 플랜이 보이고 세 이름이 Secrets 목록에 있습니다. preflight에서 플랜과 크레딧을 실제 조회합니다. 무료 여부나 사용량을 판독할 수 없거나 90%에 도달하면 중단합니다. 이미지는 날짜별로 저장되어 누적되므로 가끔 오래된 발행 완료 이미지를 Media Library에서 정리하세요. 사용량에는 최근 30일 대역폭도 들어갑니다.

## 5. Instagram 계정과 Meta 앱 연결

1. Thinking Note 인스타그램 프로필 → ☰ → 계정 유형 및 도구 → 프로페셔널 계정으로 전환. 비즈니스 또는 크리에이터를 선택하세요. **확인** 프로페셔널 대시보드가 보입니다.
2. developers.facebook.com에서 개발자 등록 → My Apps → Create App. Instagram 콘텐츠 관리 용도를 선택하고 **Instagram API with Instagram Login** 설정 화면을 여세요. 이 경로는 Facebook 페이지 연결이 필요 없습니다.
3. 앱 역할에서 본인 Instagram 계정을 테스터로 추가하고 Instagram 설정의 앱 및 웹사이트 → 테스터 초대를 수락하세요. 앱의 Instagram 설정 → Generate access tokens에서 계정을 연결합니다. 로그인 동의 화면에서 대상 계정 이름을 확인하세요. 본인이 관리하는 앱 역할 계정으로 먼저 테스트하세요. 다른 고객 계정에 서비스할 때는 앱 심사와 Advanced Access가 필요할 수 있습니다.
4. instagram_business_basic 및 instagram_business_content_publish 권한이 있는 Instagram 사용자 토큰과 해당 Instagram 전문 계정의 숫자 ID를 GitHub Secrets의 IG_TOKEN, IG_ID로 저장하세요. 앱 대시보드에 표시된 지원 Graph API 버전(v숫자.숫자)을 GitHub Variables의 IG_VERSION에 넣으세요. 토큰의 만료일을 기록하고 만료 전에 같은 계정에서 갱신·재발급한 토큰으로 Secret을 교체하세요.
5. Actions에서 preflight 실행. 승인 입력란은 비워 둡니다. **확인** 초록 체크와 history.json의 오늘 항목에 container가 생기고 state는 draft입니다. 이 검사는 Cloudinary 공개 JPEG를 Meta가 읽어 FINISHED 상태까지 처리하는지 확인합니다. 피드 발행 호출은 없습니다.

## 6. 첫 발행 승인 및 예약

오늘의 card.jpg와 card.json을 보고 실제 계정에 올리는 데 동의할 때만 Actions에서 publish를 선택하고 승인 칸에 PUBLISH를 입력하세요. **확인** 피드에 두 장짜리 게시물이 보이고 history.json에 published와 media_id가 있습니다. 이후 매일의 자동 발행까지 승인할 때만 AUTO_ENABLED 변수를 YES로 만드세요. 이 설정은 이후 카드의 개별 승인 절차를 생략합니다. 지우면 예약 발행이 정지합니다. 매일 검토하려면 비워 두고 preview → preflight → publish를 반복하세요.

예약 기준은 Europe/Oslo 오전 8시이며 서머타임을 따릅니다. GitHub 실행 대기 및 이미지 처리로 실제 피드 도착은 늦어질 수 있습니다. 기본 브랜치에서만 실행됩니다. 해당 날짜의 성공 이력은 다시 게시하지 않습니다.

## 운영 중 확인할 곳

- 빨간 체크 또는 실패 메일을 받으면 Actions에서 실패한 단계를 여세요. HTTP 401/403은 계정 ID, 버전, 토큰 만료, 권한을 먼저 확인합니다. 토큰을 로그에 출력하지 마세요.
- 게시 서비스의 한도 응답(402/420/429) 또는 Cloudinary 여유 부족 시 history.json에 _paused가 저장됩니다. 다음 실행은 외부 API 호출 전에 끝납니다. Actions의 Disable workflow로 예약 자체도 정지할 수 있습니다. 무료 등급과 여유가 복구된 뒤 _paused 항목만 삭제해 커밋하고 수동 테스트하세요. 결제 등급 변경 코드는 없습니다. Gemini 키만으로 연결된 결제 계정 유무를 조회할 수 없어 3단계의 설정이 비용 차단 전제입니다.
- publishing에 머물면 게시 요청 후 결과 기록이 끊겼을 수 있습니다. 재실행해도 발행을 건너뜁니다. 피드와 Meta 컨테이너 상태를 확인해 실제 발행된 경우 해당 날짜의 state를 published로, media_id를 실제 값으로 기록하세요. 결과를 확정하기 전에는 이력을 삭제하지 마세요.
- 저장된 전체 이력과 한국어 또는 영어 문장이 비슷한 후보는 제외합니다. 표현이 완전히 다른 같은 주제는 사람이 preview에서 확인하세요.
- GitHub 알림은 개인 설정에 따릅니다. 설치 때 FREE_CONFIRMED를 비운 상태에서 preview를 한 번 실행해 실패 메일 도착을 확인한 뒤 YES로 복구하세요.

## Python으로 여러 장 다시 만들기

GitHub의 자동 실행 환경은 필요한 글꼴을 설치합니다. 로컬은 macOS의 Apple SD Gothic Neo 또는 Ubuntu의 fonts-noto-cjk가 필요합니다. Python 3.10 이상 환경에서 프로젝트 폴더를 열어 아래 두 줄을 실행하세요.

```sh
python3 -m pip install -r requirements.txt
python3 cards.py example.json rendered
```

**확인** rendered 폴더에 JSON 날짜마다 JPEG가 한 장씩 생깁니다. 에디터에서 저장한 cards.json도 같은 방식으로 사용할 수 있습니다.

## 공식 자료

[Google 무료 모델 가격표](https://ai.google.dev/gemini-api/docs/pricing) · [Cloudinary 무료 크레딧](https://cloudinary.com/documentation/developer_onboarding_faq_credits) · [GitHub 표준 실행기 요금](https://docs.github.com/en/actions/concepts/billing-and-usage) · [GitHub 예약 문법](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax) · [Meta 공식 Instagram API 예제와 권한](https://www.postman.com/meta/instagram/documentation/6yqw8pt/instagram-api)

## 질문 생성 장애에 대비한 예비 질문

- 매일 오슬로 날짜로 하나의 초안만 저장합니다. 같은 날짜의 재시도에서는 이 초안을 다시 쓰며, 게시 단계에서 문제가 생겨도 질문을 다시 고르지 않습니다.
- 기본 모델을 최대 두 번, 이어서 무료 등급 지원 모델 gemini-3.5-flash-lite를 한 번 시도합니다. 인증·한도 응답(401/402/403/420/429)이 오면 그 실행에서는 Gemini에 더 요청하지 않습니다. 두 모델에서 사용 가능한 질문을 얻지 못하면 요일별 예비분을 사용합니다.
- GitHub Actions의 TN_RESERVE_V1 비밀 값은 요일 번호(월요일 0부터 일요일 6까지의 문자열)를 키로 하는 JSON입니다. 요일마다 id, question_ko, question_en, hashtags를 갖는 객체 10개를 저장합니다. ID는 v1-1-01(월요일 첫 항목) 형식이며 교체할 때는 사용하지 않은 새 번호를 부여합니다. 미사용 원문을 저장소에 올리지 마세요.
- 초안에 reserve_id가 기록된 항목이나 과거 질문과 너무 비슷한 문장은 건너뜁니다. 해당 요일의 문항이 소진되면 재사용하지 않고 중단합니다. 기존 마지막 예약 실행의 실패 알림도 유지합니다.
- ‘Run workflow → check_reserve’는 70개의 형식과 카드 렌더링을 임시 폴더에서 점검합니다. 실제 게시, 외부 생성 API 호출, 저장소 이력 변경은 없습니다. 로컬 회귀 검사는 저장소 루트에서 python3 -m unittest test_fallback 으로 실행합니다.
