# Apps Script 1분 배포 가이드 (3명 실시간 동기화)

앱과 구글 시트를 이어 주는 백엔드(`Code.gs`)를 붙이는 방법입니다. **딱 한 번만 하면 돼요.**

## 1단계 — 시트 만들고 스크립트 열기
1. 구글 드라이브에서 **새 스프레드시트**를 만들고 이름을 `태호의 생각노트`로 정해요.
2. 그 시트 상단 메뉴에서 **확장 프로그램 → Apps Script**를 눌러요.

## 2단계 — Code.gs 붙여넣기
1. 편집기 왼쪽에 있는 기본 코드(`function myFunction() {}`)를 **전부 지워요.**
2. 이 폴더의 **`Code.gs` 파일 내용을 통째로 복사해서 붙여넣고** 저장(💾)해요.
3. 시트 탭은 앱에서 **처음 연결(동기화)할 때 자동으로** 만들어져요. 아래 3~4단계를 마치고 앱에서 한 번 열면
   `entries` · `topics` · `config` 탭이 생기고, `topics` 탭에는 5학년 주제 24주치가 채워집니다.

## 3단계 — 웹앱으로 배포하고 주소 복사
1. Apps Script 오른쪽 위 **배포 → 새 배포**를 눌러요.
2. 왼쪽 톱니바퀴(⚙) → **웹 앱**을 고르고 아래처럼 설정해요.
   - 설명: `태호의 생각노트 v1` (아무거나)
   - **실행**: `나`
   - **액세스 권한 있는 사용자**: **모든 사용자** ← 꼭 이걸로! (그래야 태호·엄마·아빠 폰에서 열려요)
3. **배포** → 권한 검토가 나오면 허용해요.
4. 나오는 **웹앱 URL**(`https://script.google.com/macros/s/.../exec`)을 복사해요.

## 4단계 — 앱에 연결
1. `태호의 생각노트` 앱 → 아래 **🔒 엄빠** → PIN 입력 → 열림 → 오른쪽 위 **⚙️**
2. **연결 설정** 칸에 복사한 URL을 붙여넣고 **[연결 저장]** → `🟢 연결됨 · 실시간 동기화`가 뜨면 끝!

> 📌 나중에 `Code.gs`를 고쳤을 때는 **새 배포**를 만들지 말고  
> **배포 → 배포 관리 → ✏️(수정) → 버전: 새 버전 → 배포**를 하면 주소가 그대로 유지돼요.

## 5단계 — 🤖 AI 프리토킹(Gemini) 키 넣기 *(선택 · 영어 퀘스트 AI 프리토킹을 쓸 때만)*
1. Google AI Studio([aistudio.google.com/apikey](https://aistudio.google.com/apikey))에서 무료 Gemini API 키를 만들어요. (**키는 채팅·GitHub에 올리지 않아요!**)
2. Apps Script 왼쪽 **⚙ 프로젝트 설정 → 스크립트 속성 → 속성 추가**:
   - `GEMINI_API_KEY` = 만든 키
   - `GEMINI_MODEL` = (선택) 안 쓰면 `gemini-3.5-flash-lite`
3. **배포 → 배포 관리 → ✏️(수정) → 버전: 새 버전 → 배포** (새 Code.gs를 붙여넣은 뒤에!)
4. 영어 퀘스트(`/english/`) → `💬 대화 주고받기` → `🤖 AI 프리토킹` → 주소 넣고 **연결 확인**
   - 생각노트에서 이미 연결했다면 같은 주소(`taeho_gas_url`)를 영어 앱이 그대로 써요.
   - 대화 기록은 시트 탭 **`영어_프리토킹`** 에 자동으로 쌓여요.

---

## 연결되면 이렇게 동작해요
- 태호가 글을 보내면 → 시트 `entries`에 `submitted`로 저장 → 엄마·아빠 폰 우체통에 15초 안에 자동으로 떠요(앱을 다시 열면 바로).
- 엄마·아빠가 답장을 보내면 → `replied` + `final_reply` 저장 → 태호의 **엄빠 답장** 탭에 떠요.
- 사진은 드라이브 폴더 **`태호의 생각노트 사진`**에 자동 저장되고 `entries.image_data_or_url`에 주소가 적혀요.
- 주제를 바꾸거나 추가하면 → `topics` 탭에 바로 저장돼요.

## 탱이 감상평 초안을 미리 적어 두고 싶을 때
시트 `entries` 탭에서 그 글의 **`draft_reply`** 칸에 초안을 적어 두면,  
앱 우체통의 **`탱의 감상평 초안`** 칸에 **그 초안이 1순위로** 자동으로 떠요. (비어 있으면 앱이 스마트 초안을 즉석에서 만들어요.)

## API 요약 (테스트·자동화용)
| 방법 | 요청 | 설명 |
|---|---|---|
| GET | `?action=sync` | `{ ok, serverTime, state:{entries, topics, config} }` 전체 상태 |
| GET | `?action=ping` | 연결 확인 |
| GET | `?action=ai_status` | `{ ok, hasKey }` — Gemini 키 등록 여부만(키 값은 절대 안 보냄) |
| POST | `{ action:'ai_chat', message, history:[{role,text}], topic?, patterns?, scenario_id?, scenario_label?, partner_name?, partner_role?, custom_scenario?, speaker? }` | 레오/상황별 파트너 AI 답장 `{ ok, reply, reply_ko, better, better_ko, tip, patterns_used[] }` (키 없으면 `missing_api_key`) · `speaker`: `태호`\|`엄마`\|`아빠` |
| POST | `{ action:'better_expr', question, answer }` | 자유 질문 3개용 `{ ok, better, better_ko, tip }` — 이미 자연스러우면 `better`가 `""` |
| POST | `{ action:'chat_review', history:[{role,text}], scenario_label?, partner_role?, speaker? }` | 📊 대화 피드백 리포트 `{ ok, good[], improve[], recommended:[{en,ko}], summary }` (한국어) |
| POST | `{ action:'submit', entry:{ id, week_no, year_label, topic_title, topic_hints[], body, image_data_or_url, char_count, sent_at } }` | 태호 글 보내기 |
| POST | `{ action:'saveDraft', entry:{ id, week_no, body, topic_title, topic_hints[], char_count } }` | 임시 저장(이미 보낸 글은 덮어쓰지 않음) |
| POST | `{ action:'sendReply', id, final_reply, replied_by }` | 엄빠 답장 (`replied_by`: `엄빠 함께` / `엄마` / `아빠`) |
| POST | `{ action:'setTopic', topic:{ week_no, title, subtitle, hints_json[], active } }` 또는 `{ topics:[…] }` | 주제 바꾸기·맞바꾸기 |
| POST | `{ action:'addTopic', topic:{ title, subtitle, hints_json[] } }` | 새 주제 추가(맨 뒤 주차 자동 부여) |
| POST | `{ action:'markRead', id }` | 태호가 답장 읽음 |
| POST | `{ action:'updatePin', pin }` | PIN 변경(숫자 4자리) |
| POST | `{ action:'updateConfig', key, value }` | `current_week` · `year_label` · `semester_label` · `app_title` · `avatar_url` |

- 모든 POST는 **`Content-Type: text/plain`**에 JSON 본문으로 보냅니다(CORS 안전).
- 모든 쓰기 응답은 `{ ok:true, state }`, 오류는 `{ ok:false, error, message }`.
