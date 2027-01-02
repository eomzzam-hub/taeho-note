/**
 * 태호의 생각노트 — Google Sheets + Apps Script 백엔드 (엄마·아빠·태호 3명 실시간 공유)
 *
 *  · 이 스크립트가 붙은 스프레드시트에 「entries」「topics」「config」 탭을 자동으로 만들고 채웁니다.
 *      entries : id, week_no, year_label, topic_title, topic_hints, body, image_data_or_url,
 *                char_count, sent_at, status(draft|submitted|replied), draft_reply, final_reply,
 *                replied_by, replied_at, kid_read
 *      topics  : week_no, title, subtitle, hints_json, active
 *      config  : key, value  (pin, app_title, avatar_url, current_week, year_label, semester_label)
 *  · 사진은 드라이브 폴더 「태호의 생각노트 사진」에 올리고 '링크가 있는 사용자 보기'로 공유한 뒤
 *    주소를 entries.image_data_or_url 에 적습니다(아이가 보낸 data:image base64 는 여기서 자동 업로드).
 *  · 탱(또는 엄빠)이 시트의 draft_reply 칸에 초안을 직접 적어 두면, 앱은 그 초안을 1순위로 보여 줍니다.
 *
 * ── 설치 (1분) ────────────────────────────────────────────────
 *   1. 구글 드라이브에서 새 스프레드시트를 만들고 이름을 「태호의 생각노트」로 정합니다.
 *   2. 메뉴 확장 프로그램 → Apps Script 를 엽니다.
 *   3. 기본 Code.gs 내용을 모두 지우고 이 파일 전체를 붙여넣은 뒤 저장(💾)합니다.
 *   4. 배포 → 새 배포 → 유형 '웹 앱' / 실행 '나' / 액세스 '모든 사용자' → 배포 → 웹앱 URL 복사.
 *   5. 태호의 생각노트 앱 → 엄빠의 우체통(PIN) → ⚙️ 설정 → 연결 설정에 그 URL을 붙여넣고 [연결 저장].
 *   ※ 코드를 고쳐 다시 배포할 때는 '새 배포'가 아니라 '배포 관리 → 수정 → 새 버전'을 쓰면 같은 URL이 유지됩니다.
 *
 * ── API ───────────────────────────────────────────────────────
 *   GET  ?action=sync      → { ok:true, serverTime, state:{ entries, topics, config } }
 *   GET  ?action=ping      → { ok:true, app:'태호의 생각노트', serverTime }
 *   GET  ?action=ai_status → { ok:true, hasKey:boolean }   (GEMINI_API_KEY 등록 여부만 알려 줌 · 키 값은 절대 안 보냄)
 *   POST (Content-Type: text/plain, JSON 본문 — CORS 안전)
 *     { action:'submit',       entry:{ id, week_no, year_label, topic_title, topic_hints[], body, image_data_or_url, char_count, sent_at } }
 *     { action:'saveDraft',    entry:{ id, week_no, year_label, topic_title, topic_hints[], body, char_count } }  ※ 이미 보낸 글은 덮어쓰지 않음
 *     { action:'sendReply',    id, final_reply, replied_by:'엄빠 함께'|'엄마'|'아빠' }
 *     { action:'setTopic',     topic:{ week_no, title, subtitle, hints_json[], active } }  또는 { topics:[ ... ] } (주차 맞바꿈)
 *     { action:'addTopic',     topic:{ title, subtitle, hints_json[] } }  → 새 week_no 자동 부여
 *     { action:'markRead',     id }
 *     { action:'updatePin',    pin }            (숫자 4자리)
 *     { action:'updateConfig', key, value }     (current_week|year_label|semester_label|app_title|avatar_url|gift20_msg|gift52_msg|gift150_msg|gate_pin)
 *     { action:'ai_chat', message, history:[{role,text}], topic?, patterns?, scenario_id?, scenario_label?, partner_name?, partner_role?, speaker? }
 *        → { ok:true, reply, reply_ko, better, better_ko, tip, patterns_used }   (Google Gemini · 초4~6 영어 프리토킹 '레오')
 *          · better = 사용자가 한 말을 더 자연스럽게 고친 한 문장(이미 자연스러우면 ""), better_ko = 그 한국어
 *          · scenario_label/partner_role 로 상황별 프리토킹 인물(공항 직원·햄버거 점원 등)을 유지하고, speaker(태호|엄마|아빠)에 맞춰 말투를 바꿉니다
 *          · 키는 스크립트 속성 GEMINI_API_KEY 에만 있음 (코드·GitHub에 안 보임)
 *          · 스크립트 속성(프로젝트 설정 → 스크립트 속성): GEMINI_API_KEY(필수), GEMINI_MODEL(선택 · 기본 gemini-3.5-flash-lite)
 *          · 대화 기록은 시트 탭 「영어_프리토킹」에 자동으로 쌓입니다 (기록 실패가 답장을 막지 않음)
 *     { action:'better_expr', question, answer }
 *        → { ok:true, better, better_ko, tip }   (자유 질문 3개 · 대화 답장 없이 '더 나은 표현'만)
 *     { action:'chat_review', history:[{role,text}], scenario_label?, partner_role?, speaker? }
 *        → { ok:true, good[], improve[], recommended:[{en,ko}], summary }   (📊 대화 피드백 리포트 · 한국어)
 *   모든 쓰기 응답: { ok:true, state } / 오류: { ok:false, error, message }
 */

var SH_ENTRIES = 'entries';
var SH_TOPICS = 'topics';
var SH_CONFIG = 'config';
var PHOTO_FOLDER_NAME = '태호의 생각노트 사진';
var MAX_IMAGE_BYTES = 4 * 1024 * 1024;

var HEAD = {};
HEAD[SH_ENTRIES] = ['id', 'week_no', 'year_label', 'topic_title', 'topic_hints', 'body', 'image_data_or_url', 'char_count', 'sent_at', 'status', 'draft_reply', 'final_reply', 'replied_by', 'replied_at', 'kid_read'];
HEAD[SH_TOPICS] = ['week_no', 'title', 'subtitle', 'hints_json', 'active'];
HEAD[SH_CONFIG] = ['key', 'value'];

var COL_WIDTH = { id: 90, week_no: 70, year_label: 80, topic_title: 240, topic_hints: 220, body: 420, image_data_or_url: 300, char_count: 70, sent_at: 170, status: 95, draft_reply: 380, final_reply: 380, replied_by: 95, replied_at: 170, kid_read: 70, title: 260, subtitle: 260, hints_json: 300, active: 60, key: 140, value: 300 };

var DEFAULT_CONFIG = { pin: '1728', app_title: '태호의 생각노트', avatar_url: '', current_week: '1', year_label: '2027', semester_label: '5학년 1학기', gift20_msg: '', gift52_msg: '', gift150_msg: '', gate_pin: '0128' };
/* v8: 선물 문구 3종 · 가족 접속 비밀번호(기본 0128)도 3명 폰이 함께 쓰도록 config 시트에 저장한다 */
var CONFIG_EDITABLE = ['current_week', 'year_label', 'semester_label', 'app_title', 'avatar_url', 'gift20_msg', 'gift52_msg', 'gift150_msg', 'gate_pin'];
var SENDER_ALLOWED = ['엄빠 함께', '엄마', '아빠'];

/* ── AI 프리토킹 (Gemini) ── */
var SH_AI = '영어_프리토킹';
var AI_HEAD = ['시간', '태호', '레오', '팁', '사용한 패턴', '더 나은 표현', '상황', '사용자'];
var SH_AI_FEEDBACK = '영어_피드백';
var AI_FEEDBACK_HEAD = ['시간', '사용자', '상황', '좋았던 점', '아쉬웠던 점', '추천 표현', '총평'];
var GEMINI_MODEL_DEFAULT = 'gemini-3.5-flash-lite';
var AI_TOPIC_DEFAULT = 'Exploring the New Village! — a cozy village and the woods';
var AI_PATTERNS_DEFAULT = ['Do you want to ...?', "Let's ...!", 'What should we ...?', 'We should ... before ...'];
var AI_HISTORY_MAX = 8;

/* 초등 5학년 생각글쓰기 주제 24주치 — app.js의 DEFAULT_TOPICS와 글자 하나까지 같아야 합니다. */
var DEFAULT_TOPICS = [
    {"week_no": 1, "title": "5학년이 되면 가장 해 보고 싶은 일과 조금 걱정되는 일", "subtitle": "두 가지 모두 솔직하게 이유랑 같이 적어 보자!", "hints_json": ["💭 왜 기대돼?", "🤔 왜 걱정돼?", "✨ 해 보고 싶은 방법"], "active": true},
    {"week_no": 2, "title": "우리 가족 사용 설명서", "subtitle": "우리 집 식구들만의 '사용 설명서'를 재미있게 만들어 보자!", "hints_json": ["😆 우리 가족의 숨은 버튼", "🧯 이럴 땐 이렇게 해 주세요", "🎁 내가 가족에게 바라는 한 가지"], "active": true},
    {"week_no": 3, "title": "하루만 시간이 멈춘다면?", "subtitle": "세상 모두가 딱 하루 멈춘 날, 나는 뭘 하며 보낼까?", "hints_json": ["⏰ 멈춘 하루, 제일 먼저 할 일", "😜 아무도 모를 때 해 보고 싶은 것", "🌙 다시 움직이는 순간"], "active": true},
    {"week_no": 4, "title": "내가 초등학교 교장 선생님이 된다면?", "subtitle": "교칙·급식·놀이터·숙제까지 내 마음대로 바꿔 보자!", "hints_json": ["📢 제일 먼저 바꿀 규칙", "🍱 급식에 꼭 넣을 메뉴", "🏫 내가 만드는 '오늘의 학교'"], "active": true},
    {"week_no": 5, "title": "스마트폰 없이 주말 하루 보내기", "subtitle": "게임도 영상도 없이 하루를 산다면 뭘 하며 보낼까?", "hints_json": ["🎮 스마트폰 대신 고를 놀이", "😩 제일 힘들 것 같은 순간", "😄 오히려 좋아진 점"], "active": true},
    {"week_no": 6, "title": "미래의 나에게 보내는 타임캡슐 편지", "subtitle": "스무 살의 나에게 지금 내 이야기를 편지로 남겨 보자!", "hints_json": ["💌 지금의 나 소개하기", "🌟 꼭 기억해 줬으면 하는 것", "❓ 스무 살의 나에게 묻고 싶은 것"], "active": true},
    {"week_no": 7, "title": "용돈 10만 원이 갑자기 생긴다면?", "subtitle": "한 번에 10만 원! 어디에 쓸지 계획을 세워 보자.", "hints_json": ["🛒 갖고 싶은 것 1순위", "🐷 모아 둘 돈과 그 이유", "🎁 가족·친구에게 써 보고 싶은 것"], "active": true},
    {"week_no": 8, "title": "아무도 모르는 나만의 비밀 한 가지", "subtitle": "이름 빼고, 친구에게도 말 못 한 나만의 비밀을 살짝!", "hints_json": ["🤫 아무도 모르는 내 습관", "😳 나만 알고 있는 재미있는 사실", "🕵️ 그걸 알게 된 이야기"], "active": true},
    {"week_no": 9, "title": "내가 만든 나라의 첫 번째 법", "subtitle": "내가 왕도 법도 정하는 상상의 나라, 1번 법은 뭘까?", "hints_json": ["📜 나라의 1번 법", "🎉 국경일에는 이걸 해요", "🚫 우리 나라에서만큼은 금지!"], "active": true},
    {"week_no": 10, "title": "동물 말을 하루만 알아들을 수 있다면?", "subtitle": "우리 집 반려동물, 길고양이, 참새는 무슨 말을 할까?", "hints_json": ["🐶 제일 먼저 물어볼 말", "😂 동물들이 나를 평가하는 말", "🤝 동물과의 새 약속"], "active": true},
    {"week_no": 11, "title": "우리 반 '최고의 하루'를 만든다면?", "subtitle": "체험학습·놀이·간식까지, 완벽한 반 하루를 짜 보자!", "hints_json": ["🚌 어디로 갈까?", "🎈 꼭 넣을 활동", "🤣 친구들이 제일 좋아할 순간"], "active": true},
    {"week_no": 12, "title": "세상에 하나뿐인 내 장점 3가지", "subtitle": "친구가 부러워할 만한, 나만의 장점을 찾아보자!", "hints_json": ["🏅 내가 제일 잘하는 것", "😊 친구들이 좋아하는 내 모습", "🔍 아직 발견 못 한 장점"], "active": true},
    {"week_no": 13, "title": "취향이 정반대인 친구와 여행 간다면?", "subtitle": "좋아하는 것도 싫어하는 것도 다른 친구와 좌충우돌 여행!", "hints_json": ["🗺️ 꼭 갈 첫 번째 장소", "🍜 메뉴가 갈릴 때 해결법", "😆 둘 다 만족할 마지막 코스"], "active": true},
    {"week_no": 14, "title": "계획대로 안 되는 날, 나는 어떻게 할까?", "subtitle": "소풍 날 비 오고 숙제도 깜빡! 속상할 때 나만의 해결법.", "hints_json": ["🌧️ 속상할 때 제일 먼저 하는 말", "🔄 생각을 바꾸는 나만의 방법", "🙌 다음엔 이렇게 해 볼게"], "active": true},
    {"week_no": 15, "title": "인터넷에 '이것만은 꼭 지켜!'라고 쓴다면?", "subtitle": "욕설·거짓말·개인정보… 온라인에서 꼭 필요한 약속은?", "hints_json": ["📵 인터넷에서 꼭 없앨 것", "🛡️ 친구를 지키는 약속", "😎 나의 '착한 댓글' 규칙"], "active": true},
    {"week_no": 16, "title": "10년 후, 내 방에서 발견된 신기한 물건", "subtitle": "미래의 내 방에 있을 법한, 지금은 없는 물건을 상상해 보자!", "hints_json": ["🚀 어떤 물건인지 설명", "🛠️ 무슨 기능이 있나요?", "💭 왜 그게 내 방에 있을까?"], "active": true},
    {"week_no": 17, "title": "내가 아끼는 물건이 말을 한다면?", "subtitle": "스위치2? 인형? 자전거? 그 물건의 눈으로 나를 본다면!", "hints_json": ["🎁 물건의 이름과 소개", "😂 물건이 본 내 모습", "💗 물건에게 고마운 점"], "active": true},
    {"week_no": 18, "title": "최고로 민망했던 그날의 나", "subtitle": "웃음 나는 내 실수 이야기를 솔직하게 써 보자!", "hints_json": ["😅 무슨 일이 있었나요?", "🙈 그때 내 얼굴과 심장", "😆 지금 생각하면 재미있는 이유"], "active": true},
    {"week_no": 19, "title": "규칙은 왜 있을까? 없앤다면 어떻게 될까?", "subtitle": "학교 규칙·게임 규칙·교통 규칙, 꼭 필요한 건 뭘까?", "hints_json": ["👍 꼭 있어야 할 규칙", "🤔 없애고 싶은 규칙", "✨ 더 나은 규칙으로 바꾸기"], "active": true},
    {"week_no": 20, "title": "가족에게 대접하고 싶은 나만의 신메뉴", "subtitle": "내가 만든 음식을 소개해 보자. 이름부터 정해야 해!", "hints_json": ["🍳 재료와 만드는 방법", "😋 맛있게 먹는 꿀팁", "📣 가족에게 추천하는 이유"], "active": true},
    {"week_no": 21, "title": "하루 동안 부모님이 된다면?", "subtitle": "아침 준비부터 숙제 검사까지, 부모님의 하루를 살아 본다면!", "hints_json": ["☀️ 아침에 제일 먼저 할 일", "😤 소리치고 싶은 순간", "💗 해 보고 나서 부모님께 하고 싶은 말"], "active": true},
    {"week_no": 22, "title": "우리 동네에 이런 가게가 생긴다면?", "subtitle": "친구들이 줄 서는 신기한 가게를 상상해 보자!", "hints_json": ["🏪 가게 이름과 파는 것", "🎉 친구들이 꼭 오게 할 비법", "💰 가격은 얼마?"], "active": true},
    {"week_no": 23, "title": "내가 제일 잘 아는 걸 1학년에게 가르친다면?", "subtitle": "초등학교 1학년도 웃으면서 이해할 수 있게 설명해 보자!", "hints_json": ["🎓 가르칠 주제", "🧩 제일 쉽게 설명하는 방법", "😄 1학년이 재미없어하면?"], "active": true},
    {"week_no": 24, "title": "5학년 마지막 날, 나에게 주는 '올해의 상'", "subtitle": "1년을 보내고 나를 칭찬해 주는 상 이름과 이유를 써 보자!", "hints_json": ["🏆 나에게 줄 상 이름", "🌱 1년 동안 가장 많이 자란 것", "💌 마지막으로 나에게 하고 싶은 말"], "active": true}
];

/* ───────────────────────── 진입점 ───────────────────────── */
function doGet(e) {
  try {
    var action = (e && e.parameter && e.parameter.action) || 'sync';
    if (action === 'ping') {
      return jsonOut_({ ok: true, app: '태호의 생각노트', serverTime: new Date().toISOString() });
    }
    if (action === 'sync') {
      return jsonOut_({ ok: true, serverTime: new Date().toISOString(), state: readState_() });
    }
    if (action === 'ai_status') {
      var aiProps = PropertiesService.getScriptProperties();
      return jsonOut_({ ok: true, hasKey: Boolean(str_(aiProps.getProperty('GEMINI_API_KEY')).trim()) });
    }
    return jsonOut_({ ok: false, error: 'UNKNOWN_ACTION', message: 'action=sync, ping, ai_status 중 하나를 써 주세요.' });
  } catch (err) {
    return jsonOut_({ ok: false, error: 'SERVER_ERROR', message: String(err && err.message || err) });
  }
}

function doPost(e) {
  var lock = LockService.getScriptLock();
  try {
    var payload = {};
    try { payload = JSON.parse((e && e.postData && e.postData.contents) || '{}'); }
    catch (parseErr) { return jsonOut_({ ok: false, error: 'BAD_JSON', message: 'JSON 본문을 읽지 못했습니다.' }); }
    var action = String(payload.action || '');
    if (!action) return jsonOut_({ ok: false, error: 'ACTION_REQUIRED', message: 'action 이 없습니다.' });

    // AI 프리토킹은 바깥(Gemini) 응답을 기다리느라 시트 잠금을 오래 잡지 않도록 잠금 밖에서 처리한다.
    if (action === 'ai_chat') return jsonOut_(handleAiChat_(payload));
    if (action === 'better_expr') return jsonOut_(handleBetterExpr_(payload));
    if (action === 'chat_review') return jsonOut_(handleChatReview_(payload));

    lock.waitLock(20000);
    try {
      var result;
      if (action === 'submit') result = handleSubmit_(payload);
      else if (action === 'saveDraft') result = handleSaveDraft_(payload);
      else if (action === 'sendReply') result = handleSendReply_(payload);
      else if (action === 'setTopic') result = handleSetTopic_(payload);
      else if (action === 'addTopic') result = handleAddTopic_(payload);
      else if (action === 'markRead') result = handleMarkRead_(payload);
      else if (action === 'updatePin') result = handleUpdatePin_(payload);
      else if (action === 'updateConfig') result = handleUpdateConfig_(payload);
      else return jsonOut_({ ok: false, error: 'UNKNOWN_ACTION', message: '알 수 없는 action: ' + action });
      return jsonOut_(result);
    } finally {
      lock.releaseLock();
    }
  } catch (err) {
    return jsonOut_({ ok: false, error: 'SERVER_ERROR', message: String(err && err.message || err) });
  }
}

function jsonOut_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}

/* ───────────────────────── AI 프리토킹 (Gemini) ───────────────────────── */
function geminiApiKey_() {
  return str_(PropertiesService.getScriptProperties().getProperty('GEMINI_API_KEY')).trim();
}

function geminiModel_() {
  return str_(PropertiesService.getScriptProperties().getProperty('GEMINI_MODEL')).trim() || GEMINI_MODEL_DEFAULT;
}

// ai_chat · better_expr 가 함께 쓰는 Gemini JSON 호출 도우미
function geminiGenerateJson_(apiKey, model, systemText, contents, maxTokens) {
  var genCfg = {
    responseMimeType: 'application/json',
    temperature: 0.85,
    maxOutputTokens: maxTokens || 500
  };
  // 2.5 Flash 는 생각(thinking) 토큰을 끄면 아이가 기다리는 시간이 짧아진다.
  if (model.indexOf('2.5') >= 0) genCfg.thinkingConfig = { thinkingBudget: 0 };

  var body = {
    systemInstruction: { parts: [{ text: systemText }] },
    contents: contents,
    generationConfig: genCfg
  };
  var url = 'https://generativelanguage.googleapis.com/v1beta/models/' + encodeURIComponent(model) + ':generateContent?key=' + encodeURIComponent(apiKey);
  var res = UrlFetchApp.fetch(url, {
    method: 'post',
    contentType: 'application/json',
    muteHttpExceptions: true,
    payload: JSON.stringify(body)
  });
  var code = res.getResponseCode();
  var text = res.getContentText();
  if (code !== 200) return { ok: false, status: code, out: null };
  var data = {};
  try { data = JSON.parse(text); } catch (parseErr) { data = {}; }
  var raw = '';
  try {
    var cands = data.candidates || [];
    for (var i = 0; i < cands.length; i++) {
      var parts = (cands[i].content && cands[i].content.parts) || [];
      for (var j = 0; j < parts.length; j++) if (parts[j] && parts[j].text) raw += parts[j].text;
      if (raw) break;
    }
  } catch (candErr) {}
  return { ok: true, status: code, out: parseAiJson_(raw) };
}

function handleAiChat_(p) {
  var apiKey = geminiApiKey_();
  if (!apiKey) {
    return { ok: false, error: 'missing_api_key', message: 'Apps Script 스크립트 속성에 GEMINI_API_KEY를 먼저 등록해 주세요.' };
  }
  var model = geminiModel_();
  var message = str_(p.message).trim();
  if (!message) {
    return { ok: false, error: 'message_required', message: '레오에게 하고 싶은 말을 먼저 적어 주세요.' };
  }
  if (message.length > 600) message = message.slice(0, 600);
  var topic = str_(p.topic).trim() || AI_TOPIC_DEFAULT;
  if (topic.length > 300) topic = topic.slice(0, 300);
  var patterns = arr_(p.patterns).filter(function (x) { return str_(x).trim(); });
  if (!patterns.length) patterns = AI_PATTERNS_DEFAULT.slice();
  var scenarioLabel = str_(p.scenario_label).trim();
  if (scenarioLabel.length > 80) scenarioLabel = scenarioLabel.slice(0, 80);
  var partnerName = str_(p.partner_name).trim();
  if (partnerName.length > 60) partnerName = partnerName.slice(0, 60);
  var partnerRole = str_(p.partner_role).trim();
  if (partnerRole.length > 200) partnerRole = partnerRole.slice(0, 200);
  var speaker = str_(p.speaker).trim();
  if (speaker !== '엄마' && speaker !== '아빠') speaker = '태호';
  var custom = (p.custom_scenario === true || str_(p.custom_scenario) === 'true');
  var sc = { label: scenarioLabel, partnerName: partnerName, partnerRole: partnerRole, custom: custom };

  var gen = geminiGenerateJson_(apiKey, model, aiSystemPrompt_(topic, patterns, sc, speaker), aiBuildContents_(p.history, message), 500);
  if (!gen.ok) {
    return { ok: false, error: 'gemini_http_error', status: gen.status, message: 'AI 답장을 받지 못했어요 (HTTP ' + gen.status + '). 잠시 뒤 다시 말해 볼까요?' };
  }
  var out = gen.out || {};
  var reply = str_(out.reply).trim();
  if (!reply) reply = "Let's talk! What do you want to do first?";
  if (reply.length > 500) reply = reply.slice(0, 500);
  var replyKo = str_(out.reply_ko).trim();
  var better = str_(out.better).trim();
  if (better.length > 300) better = better.slice(0, 300);
  var betterKo = better ? str_(out.better_ko).trim() : '';
  if (betterKo.length > 300) betterKo = betterKo.slice(0, 300);
  var tip = str_(out.tip).trim();
  if (tip.length > 300) tip = tip.slice(0, 300);
  var used = [];
  if (Array.isArray(out.patterns_used)) {
    for (var k = 0; k < out.patterns_used.length; k++) {
      var s = str_(out.patterns_used[k]).trim();
      if (s) used.push(s);
    }
  }
  try { logAiChat_(message, reply, tip, used, better, scenarioLabel, speaker); } catch (logErr) {}
  return { ok: true, reply: reply, reply_ko: replyKo, better: better, better_ko: betterKo, tip: tip, patterns_used: used };
}

function aiSystemPrompt_(topic, patterns, sc, speaker) {
  sc = sc || {};
  var pats = '';
  for (var i = 0; i < patterns.length; i++) pats += (i + 1) + '. ' + patterns[i] + '\n';
  var partner = sc.partnerName || 'Leo';
  var role = sc.partnerRole || '';
  var persona = (role && role !== partner) ? (partner + ', ' + role) : (role || partner);
  var who = str_(speaker).trim() || '태호';
  var isKid = (who === '태호');
  var learner = isKid ? 'Taeho' : who;
  var lines = [];
  if (isKid) {
    lines.push('You are ' + persona + ' for a Korean elementary school student in grade 4-6 (about 11 years old) named Taeho (태호).');
  } else {
    lines.push('You are ' + persona + ' helping ' + who + ' (a Korean adult, ' + (who === '엄마' ? "Taeho's mom" : "Taeho's dad") + ') practice practical everyday and travel English.');
    lines.push('Never call the learner Taeho. Start warmly with "Hi!" or "Hello!".');
  }
  if (sc.label) lines.push('Right now you and ' + learner + ' are role-playing this real-life situation: ' + sc.label + '. Stay in character as ' + partner + ' the whole time.');
  if (sc.custom) lines.push('This is a custom role-play scenario the learner made. Jump straight into character as ' + partner + ' in that exact situation from your first reply.');
  lines.push("This week's topic: " + topic + '.');
  lines.push('Useful phrases ' + learner + ' may try:');
  lines.push(pats);
  lines.push('Gently encourage ' + learner + ' to use these phrases, but do not force it.');
  lines.push('Rules:');
  if (isKid) {
    lines.push('- Reply with 1-2 VERY short, easy English sentences using grade 4-6 words. Always finish with ONE easy question.');
  } else {
    lines.push('- Reply with 1-2 short, natural, polite English sentences at a beginner-intermediate everyday and travel level. Always finish with ONE easy question to keep the conversation going.');
  }
  lines.push('- Be kind, cheerful and encouraging. Never talk about scary or inappropriate things. Never ask for personal information (home address, school name, phone number, photos).');
  lines.push('- If ' + learner + ' writes in Korean, answer warmly and help them say it in easy English.');
  lines.push('- "reply" is the English reply only.');
  lines.push('- "reply_ko" is a natural Korean translation of reply.');
  lines.push('- "better" is ONE short, super natural upgraded version of what ' + learner + ' just said, using easy grade 4-6 words. Keep the meaning. Example: if the learner said "I want go park", better is "I want to go to the park!" If the sentence is already completely natural and correct, use an empty string "".');
  lines.push('- "better_ko" is a natural Korean translation of better, or "" when better is "".');
  lines.push('- "tip" is ONE very short Korean reason or encouragement about better (for example "want 뒤에는 to를 붙여 주면 훨씬 자연스러워요!"). If the English is already natural, use "".');
  lines.push('- "patterns_used" lists the phrases from the list above that ' + learner + ' actually used in the message, written exactly like the phrase text above. If none, use [].');
  lines.push('- Return ONLY JSON: {"reply":"...","reply_ko":"...","better":"...","better_ko":"...","tip":"...","patterns_used":["..."]}');
  return lines.join('\n');
}

function handleBetterExpr_(p) {
  var apiKey = geminiApiKey_();
  if (!apiKey) {
    return { ok: false, error: 'missing_api_key', message: 'Apps Script 스크립트 속성에 GEMINI_API_KEY를 먼저 등록해 주세요.' };
  }
  var question = str_(p.question).trim();
  if (question.length > 300) question = question.slice(0, 300);
  var answer = str_(p.answer).trim();
  if (!answer) {
    return { ok: false, error: 'answer_required', message: '대답을 먼저 말해 주세요.' };
  }
  if (answer.length > 600) answer = answer.slice(0, 600);
  var model = geminiModel_();
  var contents = [{ role: 'user', parts: [{ text: 'Question: ' + (question || 'Free talk') + '\nTaeho\'s answer: ' + answer }] }];
  var gen = geminiGenerateJson_(apiKey, model, betterExprSystemPrompt_(question || 'Free talk'), contents, 300);
  if (!gen.ok) {
    return { ok: false, error: 'gemini_http_error', status: gen.status, message: '더 나은 표현을 받지 못했어요 (HTTP ' + gen.status + '). 잠시 뒤 다시 해 볼까요?' };
  }
  var out = gen.out || {};
  var better = str_(out.better).trim();
  if (better.length > 300) better = better.slice(0, 300);
  var betterKo = better ? str_(out.better_ko).trim() : '';
  if (betterKo.length > 300) betterKo = betterKo.slice(0, 300);
  var tip = better ? str_(out.tip).trim() : '';
  if (tip.length > 300) tip = tip.slice(0, 300);
  return { ok: true, better: better, better_ko: betterKo, tip: tip };
}

function betterExprSystemPrompt_(question) {
  return [
    'You are a warm English coach for a Korean elementary school student in grade 4-6 (about 11 years old) named Taeho (태호).',
    'Taeho answered this English question: ' + question,
    'Help him say his own idea in a more natural way.',
    'Rules:',
    '- "better" is ONE short, super natural English sentence that keeps Taeho\'s meaning, uses easy grade 4-6 words and is grammatically correct. Keep it close to what he said (max 14 words).',
    '- Example: if Taeho said "I want go park", better is "I want to go to the park!".',
    '- If Taeho\'s answer is already natural and correct, use "" for better, better_ko and tip.',
    '- "better_ko" is a natural Korean translation of better, or "" when better is "".',
    '- "tip" is ONE very short Korean reason or encouragement (for example "want 뒤에는 to를 붙여 주면 훨씬 자연스러워요!").',
    '- Be kind and encouraging. Never ask for personal information (home address, school name, phone number, photos).',
    '- Return ONLY JSON: {"better":"...","better_ko":"...","tip":"..."}'
  ].join('\n');
}

function aiBuildContents_(history, message) {
  var list = Array.isArray(history) ? history : [];
  if (list.length > AI_HISTORY_MAX) list = list.slice(list.length - AI_HISTORY_MAX);
  var turns = [];
  for (var i = 0; i < list.length; i++) {
    var h = list[i] || {};
    var role = str_(h.role).toLowerCase();
    var gr = (role === 'leo' || role === 'model' || role === 'assistant') ? 'model' : 'user';
    var txt = str_(h.text).trim();
    if (!txt) continue;
    if (txt.length > 600) txt = txt.slice(0, 600);
    if (!turns.length && gr !== 'user') continue; // 첫 턴은 user 여야 함
    if (turns.length && turns[turns.length - 1].role === gr) {
      turns[turns.length - 1].parts[0].text += '\n' + txt;
    } else {
      turns.push({ role: gr, parts: [{ text: txt }] });
    }
  }
  var last = turns.length ? turns[turns.length - 1] : null;
  if (last && last.role === 'user') last.parts[0].text += '\n' + message;
  else turns.push({ role: 'user', parts: [{ text: message }] });
  return turns;
}

function parseAiJson_(raw) {
  var s = str_(raw).trim();
  if (!s) return {};
  var fenced = /```(?:json)?\s*([\s\S]*?)```/i.exec(s);
  if (fenced) s = fenced[1].trim();
  try {
    var direct = JSON.parse(s);
    if (direct && typeof direct === 'object') return direct;
  } catch (e) {}
  var a = s.indexOf('{'), b = s.lastIndexOf('}');
  if (a >= 0 && b > a) {
    try {
      var sliced = JSON.parse(s.slice(a, b + 1));
      if (sliced && typeof sliced === 'object') return sliced;
    } catch (e2) {}
  }
  return { reply: s, reply_ko: '', tip: '', patterns_used: [] };
}

function logAiChat_(message, reply, tip, used, better, scenarioLabel, speaker) {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var sh = ss.getSheetByName(SH_AI);
  if (!sh) sh = ss.insertSheet(SH_AI);
  if (sh.getLastRow() === 0) {
    sh.getRange(1, 1, 1, AI_HEAD.length).setValues([AI_HEAD]).setFontWeight('bold').setBackground('#E9F3EC');
    sh.setFrozenRows(1);
    sh.setColumnWidth(1, 150);
    sh.setColumnWidth(2, 300);
    sh.setColumnWidth(3, 300);
    sh.setColumnWidth(4, 240);
    sh.setColumnWidth(5, 240);
    sh.setColumnWidth(6, 300);
    sh.setColumnWidth(7, 130);
    sh.setColumnWidth(8, 80);
  } else if (!str_(sh.getRange(1, AI_HEAD.length).getValue()).trim()) {
    // 예전 시트에도 새 머리글('더 나은 표현' · '상황' · '사용자')만 붙인다 (기존 기록은 그대로).
    sh.getRange(1, 1, 1, AI_HEAD.length).setValues([AI_HEAD]).setFontWeight('bold').setBackground('#E9F3EC');
    sh.setColumnWidth(6, 300);
    sh.setColumnWidth(7, 130);
    sh.setColumnWidth(8, 80);
  }
  var stamp = Utilities.formatDate(new Date(), 'Asia/Seoul', 'yyyy-MM-dd HH:mm:ss');
  sh.appendRow([stamp, str_(message).slice(0, 500), str_(reply).slice(0, 500), str_(tip).slice(0, 300), arr_(used).join(', '), str_(better).slice(0, 300), str_(scenarioLabel).slice(0, 80), str_(speaker).slice(0, 20)]);
}

/* 📊 대화 피드백 리포트 (chat_review) */
function handleChatReview_(p) {
  var apiKey = geminiApiKey_();
  if (!apiKey) {
    return { ok: false, error: 'missing_api_key', message: 'Apps Script 스크립트 속성에 GEMINI_API_KEY를 먼저 등록해 주세요.' };
  }
  var hist = Array.isArray(p.history) ? p.history : [];
  var lines = [];
  for (var i = 0; i < hist.length; i++) {
    var h = hist[i] || {};
    var role = str_(h.role).toLowerCase();
    var who = (role === 'leo' || role === 'model' || role === 'assistant') ? 'Partner' : 'Learner';
    var txt = str_(h.text).trim();
    if (!txt) continue;
    if (txt.length > 400) txt = txt.slice(0, 400);
    lines.push(who + ': ' + txt);
  }
  if (lines.length > 24) lines = lines.slice(lines.length - 24);
  if (!lines.length) {
    return { ok: false, error: 'history_required', message: '아직 나눈 대화가 없어요. 먼저 한마디 해 볼까요?' };
  }
  var scenarioLabel = str_(p.scenario_label).trim();
  if (scenarioLabel.length > 80) scenarioLabel = scenarioLabel.slice(0, 80);
  var partnerRole = str_(p.partner_role).trim();
  if (partnerRole.length > 200) partnerRole = partnerRole.slice(0, 200);
  var speaker = str_(p.speaker).trim();
  if (speaker !== '엄마' && speaker !== '아빠') speaker = '태호';
  var model = geminiModel_();
  var contents = [{ role: 'user', parts: [{ text: 'Conversation:\n' + lines.join('\n') }] }];
  var gen = geminiGenerateJson_(apiKey, model, chatReviewSystemPrompt_(scenarioLabel, partnerRole, speaker), contents, 800);
  if (!gen.ok) {
    return { ok: false, error: 'gemini_http_error', status: gen.status, message: '피드백을 받지 못했어요 (HTTP ' + gen.status + '). 잠시 뒤 다시 해 볼까요?' };
  }
  var out = gen.out || {};
  var good = [];
  if (Array.isArray(out.good)) {
    for (var g = 0; g < out.good.length && good.length < 5; g++) {
      var gs = str_(out.good[g]).trim();
      if (gs) good.push(gs.slice(0, 200));
    }
  }
  var improve = [];
  if (Array.isArray(out.improve)) {
    for (var m = 0; m < out.improve.length && improve.length < 5; m++) {
      var ms = str_(out.improve[m]).trim();
      if (ms) improve.push(ms.slice(0, 220));
    }
  }
  var recommended = [];
  if (Array.isArray(out.recommended)) {
    for (var r = 0; r < out.recommended.length && recommended.length < 5; r++) {
      var it = out.recommended[r] || {};
      var en = str_(it.en).trim();
      if (!en) continue;
      recommended.push({ en: en.slice(0, 160), ko: str_(it.ko).trim().slice(0, 160) });
    }
  }
  var summary = str_(out.summary).trim();
  if (summary.length > 300) summary = summary.slice(0, 300);
  if (!good.length && !improve.length && !recommended.length && !summary) {
    return { ok: false, error: 'review_empty', message: '피드백을 정리하지 못했어요. 다시 한 번 눌러 볼까요?' };
  }
  try { logChatReview_(scenarioLabel, speaker, good, improve, recommended, summary); } catch (logErr) {}
  return { ok: true, good: good, improve: improve, recommended: recommended, summary: summary };
}

function chatReviewSystemPrompt_(scenarioLabel, partnerRole, speaker) {
  var isKid = (speaker === '태호');
  var learnerDesc = isKid ? 'a Korean elementary school student in grade 4-6 named Taeho (태호)' : speaker + ' (a Korean adult, ' + (speaker === '엄마' ? "Taeho's mom" : "Taeho's dad") + ') learning practical everyday and travel English';
  var levelDesc = isKid ? '쉽고 짧은 초등 4~6학년 눈높이의 영어' : '친근하고 자연스러운 실생활·여행 영어 (초급~중급)';
  var lines = [];
  lines.push('You are a warm, encouraging English coach for ' + learnerDesc + '.');
  lines.push('Review the whole English conversation between the learner and their role-play partner' + (scenarioLabel ? ' (situation: ' + scenarioLabel + (partnerRole ? ', partner role: ' + partnerRole : '') + ')' : '') + '.');
  lines.push('Write everything in Korean (한국어), except the English example sentences in "recommended".');
  lines.push('Match the level to: ' + levelDesc + '.');
  lines.push('Rules:');
  lines.push('- "good": 2-4 short Korean bullet points about what the learner did well (using a pattern, answering clearly, trying new words). Be specific and warm.');
  lines.push('- "improve": 2-4 short Korean bullet points about what to improve (grammar, word choice, fuller answers). Be gentle and give a tiny hint, never harsh.');
  lines.push('- "recommended": 3-4 useful English sentences for THIS situation that the learner can use next time. Each item is {"en":"...","ko":"자연스러운 한국어 뜻"}. Keep the English short and natural.');
  lines.push('- "summary": ONE warm Korean sentence cheering the learner.');
  lines.push('- Never ask for personal information (home address, school name, phone number, photos). Never be negative or scary.');
  lines.push('- Return ONLY JSON: {"good":["..."],"improve":["..."],"recommended":[{"en":"...","ko":"..."}],"summary":"..."}');
  return lines.join('\n');
}

function logChatReview_(scenarioLabel, speaker, good, improve, recommended, summary) {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var sh = ss.getSheetByName(SH_AI_FEEDBACK);
  if (!sh) sh = ss.insertSheet(SH_AI_FEEDBACK);
  if (sh.getLastRow() === 0) {
    sh.getRange(1, 1, 1, AI_FEEDBACK_HEAD.length).setValues([AI_FEEDBACK_HEAD]).setFontWeight('bold').setBackground('#E9F3EC');
    sh.setFrozenRows(1);
  }
  var recs = [];
  for (var i = 0; i < recommended.length; i++) recs.push(recommended[i].en + ' — ' + recommended[i].ko);
  var stamp = Utilities.formatDate(new Date(), 'Asia/Seoul', 'yyyy-MM-dd HH:mm:ss');
  sh.appendRow([stamp, str_(speaker), str_(scenarioLabel).slice(0, 80), good.join(' / ').slice(0, 500), improve.join(' / ').slice(0, 500), recs.join(' | ').slice(0, 600), str_(summary).slice(0, 300)]);
}

/* ───────────────────────── 읽기 ───────────────────────── */
function readState_() {
  return { entries: readEntries_(), topics: readTopics_(), config: readConfig_() };
}

function readEntries_() {
  var rows = readRows_(SH_ENTRIES);
  var out = [];
  for (var i = 0; i < rows.length; i++) {
    var r = rows[i];
    if (!str_(r.id)) continue;
    out.push({
      id: str_(r.id),
      week_no: Number(r.week_no) || 0,
      year_label: str_(r.year_label),
      topic_title: str_(r.topic_title),
      topic_hints: parseHints_(r.topic_hints),
      body: str_(r.body),
      image_data_or_url: str_(r.image_data_or_url),
      char_count: Number(r.char_count) || 0,
      sent_at: iso_(r.sent_at),
      status: str_(r.status) || 'submitted',
      draft_reply: str_(r.draft_reply),
      final_reply: str_(r.final_reply),
      replied_by: str_(r.replied_by),
      replied_at: iso_(r.replied_at),
      kid_read: bool_(r.kid_read)
    });
  }
  return out;
}

function readTopics_() {
  var rows = readRows_(SH_TOPICS);
  var out = [];
  for (var i = 0; i < rows.length; i++) {
    var r = rows[i];
    var w = Number(r.week_no);
    if (!w || !str_(r.title)) continue;
    out.push({
      week_no: w,
      title: str_(r.title),
      subtitle: str_(r.subtitle),
      hints_json: parseHints_(r.hints_json),
      active: r.active === '' || r.active === null || r.active === undefined ? true : bool_(r.active)
    });
  }
  out.sort(function (a, b) { return a.week_no - b.week_no; });
  return out;
}

function readConfig_() {
  var rows = readRows_(SH_CONFIG);
  var cfg = {};
  for (var k in DEFAULT_CONFIG) if (DEFAULT_CONFIG.hasOwnProperty(k)) cfg[k] = DEFAULT_CONFIG[k];
  for (var i = 0; i < rows.length; i++) {
    var key = str_(rows[i].key);
    if (!key) continue;
    cfg[key] = str_(rows[i].value);
  }
  return cfg;
}

function readRows_(name) {
  var sh = ensureSheet_(name);
  var head = HEAD[name];
  var last = sh.getLastRow();
  if (last < 2) return [];
  var values = sh.getRange(2, 1, last - 1, head.length).getValues();
  var out = [];
  for (var i = 0; i < values.length; i++) {
    var row = values[i], obj = {}, empty = true;
    for (var j = 0; j < head.length; j++) {
      var v = row[j];
      if (v !== '' && v !== null && v !== undefined) empty = false;
      obj[head[j]] = (v instanceof Date) ? v.toISOString() : v;
    }
    if (!empty) out.push(obj);
  }
  return out;
}

/* ───────────────────────── 시트 준비 ───────────────────────── */
function ensureSheet_(name) {
  var ss = SpreadsheetApp.getActiveSpreadsheet();
  var sh = ss.getSheetByName(name);
  if (!sh) sh = ss.insertSheet(name);
  var head = HEAD[name];
  if (sh.getLastRow() === 0) {
    sh.getRange(1, 1, 1, head.length).setValues([head]).setFontWeight('bold').setBackground('#FFF0DC');
    sh.setFrozenRows(1);
    for (var c = 0; c < head.length; c++) {
      var w = COL_WIDTH[head[c]] || 120;
      sh.setColumnWidth(c + 1, w);
    }
  }
  if (name === SH_CONFIG) seedConfig_(sh);
  if (name === SH_TOPICS) seedTopics_(sh);
  return sh;
}

function seedConfig_(sh) {
  var last = sh.getLastRow();
  var have = {};
  if (last >= 2) {
    var vals = sh.getRange(2, 1, last - 1, 1).getValues();
    for (var i = 0; i < vals.length; i++) have[str_(vals[i][0])] = true;
  }
  for (var k in DEFAULT_CONFIG) {
    if (!DEFAULT_CONFIG.hasOwnProperty(k) || have[k]) continue;
    sh.appendRow([k, DEFAULT_CONFIG[k]]);
    have[k] = true;
  }
}

function seedTopics_(sh) {
  var last = sh.getLastRow();
  var haveData = false;
  if (last >= 2) {
    var vals = sh.getRange(2, 1, last - 1, 1).getValues();
    for (var i = 0; i < vals.length; i++) if (Number(vals[i][0]) > 0) { haveData = true; break; }
  }
  if (haveData) return;
  var rows = [];
  for (var j = 0; j < DEFAULT_TOPICS.length; j++) {
    var t = DEFAULT_TOPICS[j];
    rows.push([t.week_no, t.title, t.subtitle, JSON.stringify(t.hints_json), true]);
  }
  sh.getRange(sh.getLastRow() + 1, 1, rows.length, HEAD[SH_TOPICS].length).setValues(rows);
}

/* ───────────────────────── 쓰기 동작 ───────────────────────── */
function handleSubmit_(p) {
  var e = p.entry || {};
  var id = str_(e.id).trim();
  if (!id) throw new Error('ENTRY_ID_REQUIRED');
  var body = str_(e.body);
  if (!body.trim()) throw new Error('BODY_REQUIRED');
  var cfg = readConfig_();
  var sh = ensureSheet_(SH_ENTRIES);
  var existing = findEntry_(sh, id);
  var image = str_(e.image_data_or_url);
  if (image.indexOf('data:image') === 0) image = saveImage_(image);
  var entry = {
    id: id,
    week_no: Number(e.week_no) || 0,
    year_label: str_(e.year_label) || str_(cfg.year_label),
    topic_title: str_(e.topic_title),
    topic_hints: arr_(e.topic_hints),
    body: body,
    image_data_or_url: image,
    char_count: Number(e.char_count) || body.replace(/\s+/g, '').length,
    sent_at: iso_(e.sent_at) || new Date().toISOString(),
    status: 'submitted',
    draft_reply: '',
    final_reply: '',
    replied_by: '',
    replied_at: '',
    kid_read: false
  };
  writeEntry_(sh, entry, existing ? existing.__row : -1);
  return { ok: true, entry: entry, state: readState_() };
}

function handleSaveDraft_(p) {
  var e = p.entry || {};
  var id = str_(e.id).trim();
  if (!id) throw new Error('ENTRY_ID_REQUIRED');
  var body = str_(e.body);
  if (!body.trim()) return { ok: true, skipped: true, state: readState_() };
  var sh = ensureSheet_(SH_ENTRIES);
  var existing = findEntry_(sh, id);
  // 이미 보냈거나 답장한 글은 임시 저장이 덮어쓰지 않는다.
  if (existing && str_(existing.status) && str_(existing.status) !== 'draft') {
    return { ok: true, skipped: true, state: readState_() };
  }
  var entry = {
    id: id,
    week_no: Number(e.week_no) || 0,
    year_label: str_(e.year_label),
    topic_title: str_(e.topic_title),
    topic_hints: arr_(e.topic_hints),
    body: body,
    image_data_or_url: existing ? str_(existing.image_data_or_url) : '',
    char_count: Number(e.char_count) || body.replace(/\s+/g, '').length,
    sent_at: new Date().toISOString(),
    status: 'draft',
    draft_reply: existing ? str_(existing.draft_reply) : '',
    final_reply: '',
    replied_by: '',
    replied_at: '',
    kid_read: false
  };
  writeEntry_(sh, entry, existing ? existing.__row : -1);
  return { ok: true, state: readState_() };
}

function handleSendReply_(p) {
  var id = str_(p.id).trim();
  var reply = str_(p.final_reply);
  if (!id) throw new Error('ID_REQUIRED');
  if (!reply.trim()) throw new Error('REPLY_REQUIRED');
  var sh = ensureSheet_(SH_ENTRIES);
  var ex = findEntry_(sh, id);
  if (!ex) throw new Error('ENTRY_NOT_FOUND');
  var by = str_(p.replied_by);
  if (SENDER_ALLOWED.indexOf(by) < 0) by = '엄빠 함께';
  var entry = {
    id: ex.id, week_no: Number(ex.week_no) || 0, year_label: str_(ex.year_label),
    topic_title: str_(ex.topic_title), topic_hints: parseHints_(ex.topic_hints), body: str_(ex.body),
    image_data_or_url: str_(ex.image_data_or_url), char_count: Number(ex.char_count) || 0,
    sent_at: iso_(ex.sent_at), status: 'replied',
    draft_reply: p.draft_reply !== undefined ? str_(p.draft_reply) : str_(ex.draft_reply),
    final_reply: reply, replied_by: by,
    replied_at: iso_(p.replied_at) || new Date().toISOString(), kid_read: false
  };
  writeEntry_(sh, entry, ex.__row);
  return { ok: true, state: readState_() };
}

function handleSetTopic_(p) {
  var list = Array.isArray(p.topics) ? p.topics : (p.topic ? [p.topic] : []);
  if (!list.length) throw new Error('TOPIC_REQUIRED');
  var sh = ensureSheet_(SH_TOPICS);
  for (var i = 0; i < list.length; i++) upsertTopic_(sh, list[i]);
  return { ok: true, state: readState_() };
}

function handleAddTopic_(p) {
  var t = p.topic || {};
  var title = str_(t.title).trim();
  if (!title) throw new Error('TOPIC_TITLE_REQUIRED');
  var sh = ensureSheet_(SH_TOPICS);
  var rows = readRows_(SH_TOPICS);
  var max = 24;
  for (var i = 0; i < rows.length; i++) {
    var n = Number(rows[i].week_no);
    if (n > max) max = n;
  }
  var w = max + 1;
  var hints = t.hints_json !== undefined ? t.hints_json : t.hints;
  upsertTopic_(sh, { week_no: w, title: title, subtitle: t.subtitle, hints_json: hints, active: true });
  return { ok: true, week_no: w, state: readState_() };
}

function handleMarkRead_(p) {
  var id = str_(p.id).trim();
  if (!id) throw new Error('ID_REQUIRED');
  var sh = ensureSheet_(SH_ENTRIES);
  var ex = findEntry_(sh, id);
  if (!ex) throw new Error('ENTRY_NOT_FOUND');
  sh.getRange(ex.__row, HEAD[SH_ENTRIES].indexOf('kid_read') + 1).setValue(true);
  return { ok: true, state: readState_() };
}

function handleUpdatePin_(p) {
  var pin = str_(p.pin).replace(/\s/g, '');
  if (!/^[0-9]{4}$/.test(pin)) throw new Error('PIN_MUST_BE_4_DIGITS');
  setConfig_(SH_CONFIG, 'pin', pin);
  return { ok: true, state: readState_() };
}

function handleUpdateConfig_(p) {
  var key = str_(p.key);
  if (CONFIG_EDITABLE.indexOf(key) < 0) throw new Error('CONFIG_KEY_NOT_ALLOWED');
  var value = str_(p.value);
  if (key === 'avatar_url' && value.indexOf('data:image') === 0) value = saveImage_(value);
  if (key === 'current_week') {
    var n = Number(value);
    if (!(n >= 1)) throw new Error('BAD_WEEK');
    value = String(Math.floor(n));
  }
  if (key === 'gate_pin') {
    value = value.replace(/\D/g, '');
    if (!/^[0-9]{4}$/.test(value)) throw new Error('GATE_PIN_MUST_BE_4_DIGITS');
  }
  if (key === 'gift20_msg' || key === 'gift52_msg' || key === 'gift150_msg') value = value.slice(0, 40);
  setConfig_(SH_CONFIG, key, value);
  return { ok: true, state: readState_() };
}

/* ───────────────────────── 시트 쓰기 도우미 ───────────────────────── */
function findEntry_(sh, id) {
  var last = sh.getLastRow();
  if (last < 2) return null;
  var ids = sh.getRange(2, 1, last - 1, 1).getValues();
  for (var i = 0; i < ids.length; i++) {
    if (str_(ids[i][0]) === id) {
      var vals = sh.getRange(i + 2, 1, 1, HEAD[SH_ENTRIES].length).getValues()[0];
      var obj = { __row: i + 2 };
      for (var j = 0; j < HEAD[SH_ENTRIES].length; j++) obj[HEAD[SH_ENTRIES][j]] = (vals[j] instanceof Date) ? vals[j].toISOString() : vals[j];
      return obj;
    }
  }
  return null;
}

function writeEntry_(sh, e, rowIndex) {
  var row = [
    str_(e.id), Number(e.week_no) || 0, str_(e.year_label), str_(e.topic_title), JSON.stringify(arr_(e.topic_hints)),
    str_(e.body), str_(e.image_data_or_url), Number(e.char_count) || 0, str_(e.sent_at), str_(e.status) || 'submitted',
    str_(e.draft_reply), str_(e.final_reply), str_(e.replied_by), str_(e.replied_at), bool_(e.kid_read)
  ];
  if (rowIndex && rowIndex > 1) sh.getRange(rowIndex, 1, 1, row.length).setValues([row]);
  else sh.appendRow(row);
}

function upsertTopic_(sh, t) {
  var w = Number(t.week_no);
  if (!(w >= 1)) throw new Error('WEEK_NO_REQUIRED');
  var title = str_(t.title).trim();
  if (!title) throw new Error('TOPIC_TITLE_REQUIRED');
  var hints = arr_(t.hints_json !== undefined ? t.hints_json : t.hints);
  var row = [w, title, str_(t.subtitle), JSON.stringify(hints), t.active === undefined ? true : bool_(t.active)];
  var last = sh.getLastRow();
  var idx = -1;
  if (last >= 2) {
    var ws = sh.getRange(2, 1, last - 1, 1).getValues();
    for (var i = 0; i < ws.length; i++) if (Number(ws[i][0]) === w) { idx = i + 2; break; }
  }
  if (idx > 1) sh.getRange(idx, 1, 1, row.length).setValues([row]);
  else sh.appendRow(row);
}

function setConfig_(shName, key, value) {
  var sh = ensureSheet_(shName);
  var last = sh.getLastRow();
  if (last >= 2) {
    var keys = sh.getRange(2, 1, last - 1, 1).getValues();
    for (var i = 0; i < keys.length; i++) {
      if (str_(keys[i][0]) === key) { sh.getRange(i + 2, 2).setValue(value); return; }
    }
  }
  sh.appendRow([key, value]);
}

function saveImage_(dataUrl) {
  var m = /^data:(image\/[a-zA-Z0-9.+-]+);base64,([\s\S]+)$/.exec(dataUrl);
  if (!m) throw new Error('BAD_IMAGE');
  var type = m[1];
  var bytes = Utilities.base64Decode(m[2]);
  if (bytes.length > MAX_IMAGE_BYTES) throw new Error('IMAGE_TOO_LARGE');
  var ext = type.indexOf('png') >= 0 ? 'png' : 'jpg';
  var stamp = Utilities.formatDate(new Date(), 'Asia/Seoul', 'yyyyMMdd_HHmmss');
  var name = 'taeho_' + stamp + '_' + Math.floor(Math.random() * 1000) + '.' + ext;
  var blob = Utilities.newBlob(bytes, type, name);
  var it = DriveApp.getFoldersByName(PHOTO_FOLDER_NAME);
  var folder = it.hasNext() ? it.next() : DriveApp.createFolder(PHOTO_FOLDER_NAME);
  var file = folder.createFile(blob);
  try { file.setSharing(DriveApp.Access.ANYONE_WITH_LINK, DriveApp.Permission.VIEW); } catch (err) {}
  return 'https://drive.google.com/thumbnail?id=' + file.getId() + '&sz=1200';
}

/* ───────────────────────── 값 정리 도우미 ───────────────────────── */
function str_(v) { return (v === null || v === undefined) ? '' : String(v); }
function iso_(v) {
  if (v instanceof Date) return v.toISOString();
  return str_(v);
}
function bool_(v) {
  if (v === true) return true;
  var s = str_(v).toUpperCase();
  return s === 'TRUE' || s === '1' || s === 'Y' || s === 'YES';
}
function arr_(v) {
  if (Array.isArray(v)) return v.map(String);
  if (v === null || v === undefined || v === '') return [];
  var s = str_(v).trim();
  if (s.charAt(0) === '[') {
    try { var a = JSON.parse(s); if (Array.isArray(a)) return a.map(String); } catch (err) {}
  }
  if (s.indexOf('|') >= 0) {
    var parts = s.split('|'), out = [];
    for (var i = 0; i < parts.length; i++) if (parts[i].trim()) out.push(parts[i].trim());
    return out;
  }
  return [s];
}
function parseHints_(v) {
  if (Array.isArray(v)) return v.map(String);
  return arr_(v);
}
