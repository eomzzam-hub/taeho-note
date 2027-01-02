/* ══════════════════════════════════════════════════════════════
   태호의 생각노트 — app.js
   · 3명(태호 · 엄마 · 아빠)이 각자 폰에서 함께 쓰는 생각글쓰기 PWA
   · 연결 설정에 Apps Script 웹앱 URL을 넣으면 실시간 동기화(폴링 15초 + 즉시)
   · 연결 전에는 이 폰(localStorage)만으로도 완벽한 로컬 데모 모드로 동작
   ══════════════════════════════════════════════════════════════ */
(function () {
  'use strict';

  /* ────────────────────────── 1. 상수 ────────────────────────── */
  var LS = {
    state: 'taeho_state_v2',   // 로컬 데모 모드의 전체 상태
    cache: 'taeho_cache_v2',   // 연결 모드에서 마지막으로 받아 둔 서버 상태
    gas: 'taeho_gas_url',      // Apps Script 웹앱 URL
    queue: 'taeho_queue_v2',   // 연결이 끊겼을 때 보낼 POST 대기열
    draft: 'taeho_draft_v2',   // 주차별 임시 저장 { "1": {body, image, updated_at} }
    hearts: 'taeho_hearts_v2', // 답장 하트 스티커 { entryId: true }
    mission: 'taeho_mission_v1', // 선물 문구 { gift20, gift52, gift150 } (이 기기 저장 · 서버 스키마 무변경)
    gate: 'taeho_gate_v1',     // 가족 최초 접속 잠금 { pin, authed } (엄빠 모드 PIN과 별개)
    raffle: 'taeho_raffle_v1'  // v9: 주간 랜덤 뽑기판 { version, weeks:{주차:{seed,order,opened,chances,granted}}, rewards:[] }
  };
  var GATE_PIN_DEFAULT = '0128';
  var AVATAR_DEFAULT = 'assets/taeho-avatar.svg';
  var GOAL_CHARS = 150;
  var GOAL_SENTENCES = 5;
  var LINE_CHARS_PER_LINE = 30;                // 줄 수 판정: 1줄 ≈ 30자
  var LINE_HINT_TARGET = 8;                    // 히든 ① 힌트 해금: 8줄 이상 (약 240자 / 8문장)
  var LINE_START_TARGET = 10;                  // 히든 ① 시작 목표: 10줄 (약 300자 / 10문장)
  var LINE_MAX_TARGET = 15;                    // 히든 ① 최종 목표: 15줄 (마스터)
  var LINE_LEVEL_STREAK = 3;                   // 같은 목표 줄 수 3주 연속 → 그 주 +2점 후 레벨업
  var HIDDEN_LINE_CHARS = LINE_START_TARGET * LINE_CHARS_PER_LINE;      // 10줄 = 약 300자 (v6 판정식 그대로)
  var HIDDEN_LINE_SENTENCES = LINE_START_TARGET;                        // 10줄 = 10문장
  var POINTS_PER_WEEK = 2;                     // 제출 1주 = 2점 (기본 50주 = 100점)
  var HIDDEN_BONUS_POINTS = 1;                 // 히든 미션 주차당 +1점
  var MAX_POINTS = 100;                        // 기본 점수 만점 (uniqueWeeks * 2)
  var GIFT150_TARGET = 150;                    // 150점 돌파 특급 선물 (기본 + 히든 보너스 총점 기준)
  var MAX_TOTAL_POINTS = 150;                  // 점수 게이지 목표
  var PAGE_SIZE_MAX = 1080;

  var DEFAULT_CONFIG = {
    pin: '1728',
    app_title: '생각 우체통',
    avatar_url: '',
    current_week: '1',
    year_label: '2027',
    semester_label: '5학년 1학기'
  };

  /* 초등 5학년 눈높이 생각글쓰기 주제 24주치 (1년 · 두 학기)
     — 4학년 프린트(방학/선생님 사용설명서/소원/비/스트레스/소중한 것/집 꾸미기/지우개/여행지 등)와
       겹치지 않게 기발한 상상 + 자기 이야기 + 가족·친구·학교를 섞어 새로 구성.
     — Code.gs의 DEFAULT_TOPICS와 글자 하나까지 같아야 한다(tests/e2e.py가 대조 검증). */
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

  /* 로컬 데모 모드에서만 보이는 체험판 샘플 2편 (4학년 때 쓴 글 느낌) */
  var SEED_ENTRIES = [
    {
      id: 'trial-0', week_no: 0, year_label: '체험판', topic_title: '방학이 일주일 더 주어진다면?',
      topic_hints: ['⏰ 일주일을 어떻게 쓸까?', '😆 제일 먼저 할 일', '💭 왜 그렇게 하고 싶어?'],
      body: '하루는 종일 레고랑 포코피아를 하고, 하루는 아빠랑 치킨 시켜서 야구 영상을 봤다. 그리고 마지막 날은 가족이랑 같이 놀이터에 갔다. 방학이 일주일 더 있으면 좋겠다고 진짜 생각했다. 왜냐하면 아빠랑 노는 시간이 항상 부족하기 때문이다.',
      image_data_or_url: '', char_count: 120, sent_at: '2026-12-27T10:00:00+09:00', status: 'replied',
      draft_reply: '', final_reply: '놀 시간만 쓴 게 아니라 아빠랑 같이 노는 날도 넣어 줘서 감동이었어! 다음엔 가족이랑 같이 가고 싶은 곳도 알려 줄래?', replied_by: '아빠', replied_at: '2026-12-27T21:10:00+09:00', kid_read: true
    },
    {
      id: 'trial--1', week_no: -1, year_label: '체험판', topic_title: '나에게 가장 소중한 것 세 가지',
      topic_hints: ['💎 내가 제일 아끼는 것', '💭 왜 소중해?', '🙏 잃어버린다면?'],
      body: '첫째는 가족이고, 둘째는 내가 아끼는 스위치2, 셋째는 친한 친구들이다. 가족은 항상 내 편이어서 소중하고, 스위치2는 같이 게임할 때 제일 즐거워서 소중하다. 친구들은 힘들 때 같이 놀아 줘서 정말 고맙다.',
      image_data_or_url: '', char_count: 104, sent_at: '2026-12-20T10:00:00+09:00', status: 'replied',
      draft_reply: '', final_reply: '왜 소중한지 하나씩 이유를 적어 줘서 네 마음이 쏙 느껴졌어.', replied_by: '아빠', replied_at: '2026-12-20T21:00:00+09:00', kid_read: true
    }
  ];

  /* ────────────────────────── 2. 유틸 ────────────────────────── */
  function $(sel, root) { return (root || document).querySelector(sel); }
  function $$(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function clone(o) { return JSON.parse(JSON.stringify(o)); }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function pad2(n) { return (n < 10 ? '0' : '') + n; }
  function parseDate(v) { var d = new Date(v); return isNaN(d.getTime()) ? null : d; }
  function fmtDate(v) {
    var d = parseDate(v); if (!d) return '';
    return d.getFullYear() + '.' + pad2(d.getMonth() + 1) + '.' + pad2(d.getDate());
  }
  function fmtShortDate(v) {
    var d = parseDate(v); if (!d) return '';
    return (d.getMonth() + 1) + '/' + d.getDate();
  }
  function truncate(s, n) {
    s = String(s || '').replace(/\s+/g, ' ').trim();
    return s.length > n ? s.slice(0, n).trim() + '…' : s;
  }
  function parseArray(v) {
    if (Array.isArray(v)) return v.map(String);
    if (v == null || v === '') return [];
    var s = String(v).trim();
    if (s.charAt(0) === '[') { try { var a = JSON.parse(s); if (Array.isArray(a)) return a.map(String); } catch (e) {} }
    if (s.indexOf('|') >= 0) return s.split('|').map(function (x) { return x.trim(); }).filter(Boolean);
    return [s];
  }
  function toBool(v) { return v === true || v === 'TRUE' || v === 'true' || v === 1 || v === '1' || v === 'Y' || v === 'y'; }
  function hintsOf(t) {
    var h = t ? parseArray(t.hints_json != null ? t.hints_json : t.hints) : [];
    return h.slice(0, 3);
  }
  function countChars(s) { return String(s || '').replace(/\s+/g, '').length; }
  function splitSentences(body) {
    var text = String(body || '').replace(/\r/g, '');
    var out = [], buf = '';
    for (var i = 0; i < text.length; i++) {
      var ch = text[i];
      if (ch === '\n') { if (buf.trim()) out.push(buf.trim()); buf = ''; continue; }
      buf += ch;
      if (ch === '.' || ch === '!' || ch === '?' || ch === '~') {
        var nx = text[i + 1];
        if (nx === undefined || /\s/.test(nx)) { if (buf.trim()) out.push(buf.trim()); buf = ''; }
      }
    }
    if (buf.trim()) out.push(buf.trim());
    return out;
  }
  function countSentences(body) {
    return splitSentences(body).filter(function (s) { return s.replace(/[\s.!?~…]/g, '').length > 0; }).length;
  }
  function paragraphCount(body) {
    return String(body || '').split(/\n\s*\n|\n/).map(function (x) { return x.trim(); }).filter(Boolean).length;
  }

  /* ────────────────────────── 3. 상태 · 저장 · 동기화 ────────────────────────── */
  var state = null;          // { entries, topics, config }
  var mode = 'local';        // 'local' | 'sync'
  var gasUrl = '';
  var online = true;
  var queue = [];
  var syncBusy = false;
  var hearts = {};
  var deferredInstall = null;
  var toastTimer = null;
  var cloudDraftTimer = null;
  var serverSettingsSync = false;   // Code.gs v4+: sync 응답 config에 gift*_msg · gate_pin 이 있으면 true
  var speechRec = null;             // 🎤 말로 쓰기 (Web Speech API)
  var speechListening = false;
  var speechBase = '';
  var raffleToastTimer = null;      // v9: 제출 직후 뽑기 기회 안내 토스트 예약

  var ui = {
    tab: 'week',
    unlocked: false,
    selectedEntryId: null,
    draftEntryId: null,
    draftText: '',
    draftDirty: false,
    draftSource: 'local',    // 'local' | 'external'
    draftVariant: 0,
    draftSender: '엄빠 함께',
    sheet: null,
    pendingAttachment: null,
    avatarDraft: null,
    pinAutoTried: false,
    kidExpanded: false,
    missionHalf: 'first',      // 미션 도장판 상반기(1~26) / 하반기(27~52)
    raffleJustOpened: -1       // v9: 방금 열린 뽑기 칸 (뒤집힘 애니메이션용)
  };

  function defaultConfig() { return clone(DEFAULT_CONFIG); }
  function defaultTopics() { return clone(DEFAULT_TOPICS); }

  function localSeedState() {
    var st = { entries: clone(SEED_ENTRIES), topics: defaultTopics(), config: defaultConfig() };
    return normalizeState(st);
  }
  function emptyState() {
    return normalizeState({ entries: [], topics: defaultTopics(), config: defaultConfig() });
  }
  function normTopic(t) {
    if (!t) return null;
    var w = Number(t.week_no);
    if (!isFinite(w) || w === 0) return null;
    return {
      week_no: w,
      title: String(t.title || '').trim(),
      subtitle: String(t.subtitle || '').trim(),
      hints_json: hintsOf(t),
      active: t.active === undefined ? true : toBool(t.active)
    };
  }
  function normEntry(e) {
    if (!e) return null;
    var out = {};
    for (var k in e) if (Object.prototype.hasOwnProperty.call(e, k)) out[k] = e[k];
    out.id = String(e.id || '').trim();
    out.week_no = Number(e.week_no == null ? 0 : e.week_no) || 0;
    out.year_label = String(e.year_label == null ? '' : e.year_label);
    out.topic_title = String(e.topic_title || '');
    out.topic_hints = parseArray(e.topic_hints);
    out.body = String(e.body || '');
    out.image_data_or_url = String(e.image_data_or_url || '');
    out.char_count = Number(e.char_count || countChars(out.body));
    out.sent_at = e.sent_at || '';
    out.status = String(e.status || 'submitted');
    out.draft_reply = String(e.draft_reply || '');
    out.final_reply = String(e.final_reply || '');
    out.replied_by = String(e.replied_by || '');
    out.replied_at = e.replied_at || '';
    out.kid_read = toBool(e.kid_read);
    return out;
  }
  function normalizeState(st) {
    st = st || {};
    var entries = [];
    if (Array.isArray(st.entries)) {
      st.entries.forEach(function (e) { var n = normEntry(e); if (n && n.id) entries.push(n); });
    }
    var topics = [];
    if (Array.isArray(st.topics)) {
      st.topics.forEach(function (t) { var n = normTopic(t); if (n && n.title) topics.push(n); });
    }
    if (!topics.length) topics = defaultTopics();
    topics.sort(function (a, b) { return a.week_no - b.week_no; });
    var cfg = defaultConfig();
    if (st.config && typeof st.config === 'object') {
      Object.keys(st.config).forEach(function (k) {
        var v = st.config[k];
        if (v !== undefined && v !== null) cfg[k] = String(v);
      });
    }
    /* 이 기기에 저장된 미션 선물 문구·가족 접속 비밀번호를 config에 반영 (서버 sync가 덮어쓰지 않게) */
    var mg = loadJSON(LS.mission, null);
    if (mg && typeof mg === 'object') {
      if (typeof mg.gift20 === 'string') cfg.gift20_msg = mg.gift20;
      if (typeof mg.gift52 === 'string') cfg.gift52_msg = mg.gift52;
      if (typeof mg.gift150 === 'string') cfg.gift150_msg = mg.gift150;
    }
    if (!cfg.gift20_msg) cfg.gift20_msg = '';
    if (!cfg.gift52_msg) cfg.gift52_msg = '';
    if (!cfg.gift150_msg) cfg.gift150_msg = '';
    var gs = loadJSON(LS.gate, null);
    cfg.gate_pin = (gs && typeof gs === 'object' && /^\d{4}$/.test(String(gs.pin || ''))) ? String(gs.pin) : GATE_PIN_DEFAULT;
    return { entries: entries, topics: topics, config: cfg };
  }

  function isSync() { return mode === 'sync' && !!gasUrl; }
  function saveLocal() {
    try {
      localStorage.setItem(isSync() ? LS.cache : LS.state, JSON.stringify(state));
    } catch (e) { /* 저장 공간 부족 등은 조용히 넘어감 */ }
  }
  function loadJSON(key, fallback) {
    try { var s = localStorage.getItem(key); return s ? JSON.parse(s) : fallback; } catch (e) { return fallback; }
  }

  function curWeek() {
    var n = parseInt(state.config.current_week, 10);
    if (!isFinite(n) || n < 1) n = 1;
    return n;
  }
  function maxWeekNo() {
    var m = 0;
    state.topics.forEach(function (t) { if (t.week_no > m) m = t.week_no; });
    return Math.max(m, 24);
  }
  function getTopic(w) {
    for (var i = 0; i < state.topics.length; i++) if (state.topics[i].week_no === w) return state.topics[i];
    return null;
  }
  function getEntry(id) {
    for (var i = 0; i < state.entries.length; i++) if (state.entries[i].id === id) return state.entries[i];
    return null;
  }
  function isTrial(e) { return e.year_label === '체험판' || e.week_no <= 0; }
  function weekLabel(e) { return isTrial(e) ? '체험판' : (e.week_no + '주차'); }
  function statusText(e) { return e.status === 'replied' ? '답장 완료' : (e.status === 'submitted' ? '엄빠의 우체통 도착' : e.status); }
  function archiveEntries() {
    return state.entries.filter(function (e) { return e.status === 'submitted' || e.status === 'replied'; });
  }
  function pendingEntries() {
    return state.entries.filter(function (e) { return e.status === 'submitted'; })
      .sort(function (a, b) { return (parseDate(b.sent_at) || 0) - (parseDate(a.sent_at) || 0); });
  }
  function repliedEntries() {
    return state.entries.filter(function (e) { return e.status === 'replied' && e.final_reply; })
      .sort(function (a, b) { return (parseDate(b.replied_at) || 0) - (parseDate(a.replied_at) || 0); });
  }
  function computeStreak() {
    var set = {};
    archiveEntries().forEach(function (e) { if (e.week_no > 0 || e.year_label === '체험판') set[e.week_no] = true; });
    var keys = Object.keys(set).map(Number).filter(function (n) { return isFinite(n); });
    if (!keys.length) return 0;
    var cur = curWeek();
    var start;
    if (set[cur]) start = cur;
    else {
      start = -Infinity;
      keys.forEach(function (k) { if (k > start) start = k; });
    }
    var count = 0, w = start;
    while (set[w]) { count++; w--; }
    return count;
  }

  /* ── 가족 최초 접속 잠금 (기본 0128 · 엄빠 모드 PIN과 별개) ── */
  function gateState() { var g = loadJSON(LS.gate, null); return (g && typeof g === 'object') ? g : {}; }
  function saveGateState(g) { try { localStorage.setItem(LS.gate, JSON.stringify(g || {})); } catch (e) {} }
  function gatePin() {
    var p = String(gateState().pin || '').replace(/\D/g, '');
    return /^\d{4}$/.test(p) ? p : GATE_PIN_DEFAULT;
  }
  function isGateAuthed() { return gateState().authed === true; }
  function isGateLocked() { return document.documentElement.classList.contains('gate-locked'); }
  function setGateLocked(locked) {
    document.documentElement.classList.toggle('gate-locked', !!locked);
    if (locked) {
      var gi = $('#gateInput'); if (gi) gi.value = '';
      var ge = $('#gateError'); if (ge) ge.classList.add('hidden');
    }
  }
  function tryGate() {
    var input = $('#gateInput'), err = $('#gateError'), form = $('#gateForm');
    if (!input) return;
    var val = String(input.value || '').replace(/\D/g, '');
    if (val.length < 4) return;
    if (val === gatePin()) {
      var g = gateState(); g.authed = true; saveGateState(g);
      input.value = '';
      if (err) err.classList.add('hidden');
      setGateLocked(false);
      renderAll();
      window.scrollTo(0, 0);
    } else {
      if (err) err.classList.remove('hidden');
      input.value = '';
      if (form) { form.classList.remove('shake'); void form.offsetWidth; form.classList.add('shake'); }
      try { input.focus(); } catch (e) {}
    }
  }
  function changeGatePin() {
    var inp = $('#gatePinNew'), err = $('#gatePinError');
    var v = String(inp ? inp.value : '').replace(/\D/g, '');
    if (err) err.classList.add('hidden');
    if (v && !/^\d{4}$/.test(v)) {
      if (err) { err.textContent = '접속 비밀번호는 숫자 4자리로 정해 주세요. (비우면 기본 0128)'; err.classList.remove('hidden'); }
      return;
    }
    var g = gateState();
    if (v) g.pin = v; else delete g.pin;
    saveGateState(g);
    if (state && state.config) state.config.gate_pin = v || GATE_PIN_DEFAULT;
    if (inp) inp.value = '';
    var chip = $('#gatePinChip'); if (chip) chip.textContent = '현재 ' + gatePin() + (gatePin() === GATE_PIN_DEFAULT ? ' (기본)' : '');
    toast(v ? '가족 접속 비밀번호를 바꿨어요' : '가족 접속 비밀번호를 기본 0128로 되돌렸어요');
    if (isSync()) pushServerConfig('gate_pin', v || GATE_PIN_DEFAULT);
  }

  /* ── 미션 (2027 52주 도장판 · 20주/50주/150점 선물 · 기본 100점 + 히든 미션 3종 보너스) ──
     히든 ① 줄 수 돌파 레벨업: 10→11→12→13→14→15줄 (같은 목표 3주 연속 = 그 주 +2점 후 다음 줄로)
     히든 ② 얼리버드 작가: 월·화요일(Asia/Seoul) 제출 주차당 +1점
     히든 ③ 꼬마 화가: 그림·사진 첨부 제출 주차당 +1점 */
  var MISSION_GIFT_DEFAULT = { gift20: '20주 연속 선물', gift52: '50주 연속 선물', gift150: '150점 돌파 특급 선물' };
  var HIDDEN_LOCKED_TEXT = '어떤 조건일까요? 열심히 쓰다 보면 열려요';
  var HIDDEN_LINE_HINT = '조금만 더 길~게 써 보면?';
  var HIDDEN_EARLY_HINT = '일찍 찾아온 새가 보너스를 잡는대!';
  var HIDDEN_ART_HINT = '글 말고 다른 것도 같이 담아 보자!';
  function lineMeetsValues(chars, sents, target) {
    return chars >= target * LINE_CHARS_PER_LINE || sents >= target;
  }
  function lineMeetsBody(body, target) {
    return lineMeetsValues(countChars(body), countSentences(body), target);
  }
  function isHiddenBody(body) {
    return lineMeetsBody(body, LINE_START_TARGET);
  }
  function entrySubmitDate(e) {
    if (!e) return null;
    var keys = ['created_at', 'submitted_at', 'updated_at', 'sent_at'];
    for (var i = 0; i < keys.length; i++) {
      var d = parseDate(e[keys[i]]);
      if (d) return d;
    }
    return null;
  }
  function seoulWeekday(d) {   // 1=월 … 7=일 (Asia/Seoul)
    var k = new Date(d.getTime() + 9 * 3600 * 1000);
    var g = k.getUTCDay();
    return g === 0 ? 7 : g;
  }
  function isEarlyBirdDate(d) {
    if (!d) return false;
    var dow = seoulWeekday(d);
    return dow === 1 || dow === 2;
  }
  function entryHasImage(e) {
    if (!e) return false;
    if (String(e.image_data_or_url || '').trim()) return true;
    if (String(e.image_url || '').trim()) return true;
    if (String(e.attachment || '').trim()) return true;
    if (String(e.photo_data || '').trim()) return true;
    if (toBool(e.has_image)) return true;
    return false;
  }
  function missionWeeks() {
    var map = {};
    archiveEntries().forEach(function (e) {
      if (isTrial(e)) return;
      var w = Number(e.week_no);
      if (!(w >= 1 && w <= 52)) return;
      var m = map[w];
      if (!m) m = map[w] = { week: w, replied: false, entry: null, repliedEntry: null, hidden: false,
        chars: 0, sents: 0, hasImage: false, hasMidweekHint: false, firstSentMs: null };
      /* 같은 주차 중복 제출은 가장 조건을 잘 만족한 값으로 병합 (최대 글자/문장 · 사진 유무 · 가장 이른 제출 시각) */
      var c = countChars(e.body), s = countSentences(e.body);
      if (c > m.chars) m.chars = c;
      if (s > m.sents) m.sents = s;
      if (lineMeetsValues(m.chars, m.sents, LINE_START_TARGET)) m.hidden = true;
      if (entryHasImage(e)) m.hasImage = true;
      var sd = entrySubmitDate(e);
      if (sd) {
        var ms = sd.getTime();
        if (m.firstSentMs === null || ms < m.firstSentMs) m.firstSentMs = ms;
        var sw = seoulWeekday(sd);
        if (sw === 3 || sw === 4) m.hasMidweekHint = true;   // 히든 ② 힌트: 수·목 제출이 한 번이라도 있으면
      }
      if (!m.entry || (parseDate(e.sent_at) || 0) >= (parseDate(m.entry.sent_at) || 0)) m.entry = e;
      if (e.status === 'replied') {
        m.replied = true;
        if (!m.repliedEntry || (parseDate(e.replied_at) || 0) >= (parseDate(m.repliedEntry.replied_at) || 0)) m.repliedEntry = e;
      }
    });
    Object.keys(map).forEach(function (k) {
      var m = map[k];
      m.openEntry = m.replied ? m.repliedEntry : m.entry;
    });
    return map;
  }
  function missionStats() {
    var map = missionWeeks();
    var weeks = Object.keys(map).map(Number).sort(function (a, b) { return a - b; });
    var best = 0, run = 0, prev = 0;
    weeks.forEach(function (w) {
      if (w === prev + 1) run += 1; else run = 1;
      if (run > best) best = run;
      prev = w;
    });
    var basePoints = Math.min(MAX_POINTS, weeks.length * POINTS_PER_WEEK);

    /* 히든 ① 줄 수 돌파 — 주차(1..52) 오름차순으로 계산 */
    var target = LINE_START_TARGET, lineStreak = 0, masterCleared = false, masterWeek = null, lastW = 0;
    var lineBonus = 0, lineWeeks = [], lineWeekPts = {}, bestChars = 0, bestSents = 0;
    weeks.forEach(function (w) {
      var m = map[w];
      if (m.chars > bestChars) bestChars = m.chars;
      if (m.sents > bestSents) bestSents = m.sents;
      if (w !== lastW + 1) lineStreak = 0;   // 주차가 끊기면 연속만 리셋 (목표 줄 수·마스터는 유지)
      lastW = w;
      if (!masterCleared) {
        if (lineMeetsValues(m.chars, m.sents, target)) {
          var pts = 1;
          lineStreak += 1;
          if (lineStreak >= LINE_LEVEL_STREAK) {
            pts += 1;                          // 3주 연속 달성: 그 주 추가 보너스 +1점 (총 +2점)
            if (target < LINE_MAX_TARGET) { target += 1; lineStreak = 0; }   // 다음 줄로 자동 레벨업
            else { masterCleared = true; masterWeek = w; lineStreak = 0; }    // 15줄 3주 연속 = 최종 마스터!
          }
          lineBonus += pts; lineWeekPts[w] = pts; lineWeeks.push(w);
        } else {
          lineStreak = 0;
        }
      } else if (lineMeetsValues(m.chars, m.sents, LINE_MAX_TARGET)) {
        lineBonus += 1; lineWeekPts[w] = 1; lineWeeks.push(w);   // 마스터 후: 15줄 이상이면 매주 계속 +1점
      }
    });
    var hintUnlocked = lineMeetsValues(bestChars, bestSents, LINE_HINT_TARGET);

    /* 히든 ② 얼리버드 작가 — 제출 주차당 +1점 */
    var earlyWeeks = weeks.filter(function (w) {
      return map[w].firstSentMs !== null && isEarlyBirdDate(new Date(map[w].firstSentMs));
    });
    /* 히든 ③ 꼬마 화가 — 그림·사진 첨부 주차당 +1점 */
    var artWeeks = weeks.filter(function (w) { return map[w].hasImage; });
    var earlyBonus = earlyWeeks.length;
    var artBonus = artWeeks.length;
    var earlyHintUnlocked = weeks.some(function (w) { return map[w].hasMidweekHint; });   // 히든 ② 힌트: 수·목 제출 존재
    var artHintUnlocked = weeks.length >= 3;                                               // 히든 ③ 힌트: 누적 3편 이상 제출

    var hiddenSet = {};
    lineWeeks.forEach(function (w) { hiddenSet[w] = true; });
    earlyWeeks.forEach(function (w) { hiddenSet[w] = true; });
    artWeeks.forEach(function (w) { hiddenSet[w] = true; });
    var hiddenWeeks = Object.keys(hiddenSet).map(Number).sort(function (a, b) { return a - b; });
    var bonusPoints = lineBonus + earlyBonus + artBonus;
    return {
      total: weeks.length, best: best, current: run, map: map, weeks: weeks,
      hiddenWeeks: hiddenWeeks, hiddenCount: hiddenWeeks.length, hiddenUnlocked: hiddenWeeks.length > 0,
      basePoints: basePoints, lineBonus: lineBonus, earlyBonus: earlyBonus, artBonus: artBonus,
      bonusPoints: bonusPoints, totalPoints: basePoints + bonusPoints,
      line: { unlocked: lineWeeks.length > 0, hintUnlocked: hintUnlocked, bestChars: bestChars, bestSents: bestSents,
        target: target, streak: lineStreak, masterCleared: masterCleared, masterWeek: masterWeek,
        bonus: lineBonus, count: lineWeeks.length, weeks: lineWeeks, weekPts: lineWeekPts },
      early: { unlocked: earlyWeeks.length > 0, hintUnlocked: earlyHintUnlocked, bonus: earlyBonus, count: earlyWeeks.length, weeks: earlyWeeks },
      art: { unlocked: artWeeks.length > 0, hintUnlocked: artHintUnlocked, bonus: artBonus, count: artWeeks.length, weeks: artWeeks }
    };
  }
  function missionGifts() {
    var g = loadJSON(LS.mission, null);
    var g20 = (g && typeof g.gift20 === 'string') ? g.gift20 : '';
    var g52 = (g && typeof g.gift52 === 'string') ? g.gift52 : '';
    var g150 = (g && typeof g.gift150 === 'string') ? g.gift150 : '';
    if (!g20 && state && state.config && state.config.gift20_msg) g20 = state.config.gift20_msg;
    if (!g52 && state && state.config && state.config.gift52_msg) g52 = state.config.gift52_msg;
    if (!g150 && state && state.config && state.config.gift150_msg) g150 = state.config.gift150_msg;
    return {
      gift20: String(g20 || '').trim() || MISSION_GIFT_DEFAULT.gift20,
      gift52: String(g52 || '').trim() || MISSION_GIFT_DEFAULT.gift52,
      gift150: String(g150 || '').trim() || MISSION_GIFT_DEFAULT.gift150
    };
  }
  function saveGiftMessages() {
    var i20 = $('#gift20Input'), i52 = $('#gift52Input'), i150 = $('#gift150Input');
    var v20 = String(i20 ? i20.value : '').trim().slice(0, 40);
    var v52 = String(i52 ? i52.value : '').trim().slice(0, 40);
    var v150 = String(i150 ? i150.value : '').trim().slice(0, 40);
    var g = loadJSON(LS.mission, {}) || {};
    g.gift20 = v20; g.gift52 = v52; g.gift150 = v150;
    try { localStorage.setItem(LS.mission, JSON.stringify(g)); } catch (e) {}
    if (state && state.config) {
      state.config.gift20_msg = v20;
      state.config.gift52_msg = v52;
      state.config.gift150_msg = v150;
      saveLocal();
    }
    renderAll();
    toast('선물 문구를 저장했어요 🎁');
    if (isSync()) {
      pushServerConfig('gift20_msg', v20);
      pushServerConfig('gift52_msg', v52);
      pushServerConfig('gift150_msg', v150);
    }
  }
  /* 제출 직후 새로 달성한 히든 미션 축하 토스트 문구 (전 → 후 비교) */
  function hiddenToastText(before, after) {
    var parts = [];
    var L1 = before.line, L2 = after.line;
    if (L2.bonus > L1.bonus) {
      var gained = L2.bonus - L1.bonus;
      if (gained >= 2) {
        if (L2.masterCleared && !L1.masterCleared) {
          parts.push('👑 15줄 마스터 클리어! 15줄 3주 연속 돌파 (+2점) → 이후 15줄 이상 매주 +1점!');
        } else {
          parts.push('🎉 레벨업! ' + L1.target + '줄 3주 연속 돌파 (+2점) → 다음 목표 ' + L2.target + '줄!');
        }
      } else if (L1.masterCleared) {
        parts.push('👑 15줄 마스터 유지! 15줄 이상 작성 보너스 +1점!');
      } else if (!L1.unlocked) {
        parts.push('✨ 히든 미션 ① 해금! ' + L2.target + '줄 작성 보너스 +1점! (연속 ' + L2.streak + '/' + LINE_LEVEL_STREAK + '주)');
      } else {
        parts.push('✨ 히든 미션 ① 돌파! ' + L2.target + '줄 작성 보너스 +1점! (연속 ' + L2.streak + '/' + LINE_LEVEL_STREAK + '주)');
      }
    }
    if (after.early.bonus > before.early.bonus) parts.push('🐦 얼리버드 작가! +1점');
    if (after.art.bonus > before.art.bonus) parts.push('🎨 꼬마 화가! +1점');
    if (!before.line.hintUnlocked && after.line.hintUnlocked && !after.line.unlocked) {
      parts.push('💡 어? 히든 미션 ①의 힌트를 찾았어! ' + HIDDEN_LINE_HINT);
    }
    if (!before.early.hintUnlocked && after.early.hintUnlocked && !after.early.unlocked) {
      parts.push('💡 어? 히든 미션 ②의 힌트를 찾았어! ' + HIDDEN_EARLY_HINT);
    }
    if (!before.art.hintUnlocked && after.art.hintUnlocked && !after.art.unlocked) {
      parts.push('💡 어? 히든 미션 ③의 힌트를 찾았어! ' + HIDDEN_ART_HINT);
    }
    return parts.join(' ');
  }
  function missionOpenWeek(week) {
    var st = missionStats();
    var m = st.map[week];
    if (!m || !m.openEntry) { toast(week + '주차 도장은 아직 비어 있어요 ✍️'); return; }
    openSheet({ type: 'entry', id: m.openEntry.id });
  }

  /* ── v9: 🎰 주간 랜덤 뽑기판 (26칸 = 당첨 3 + 꽝 23 · 제출한 주당 3번 · localStorage taeho_raffle_v1) ──
     weeks[주차] = { week, seed, order[26], opened{칸:prize}, chances, granted, granted_at }
     rewards[] = { id, prize, week, at, used, used_at }  ← 내 보상함 (엄빠 모드 [사용 완료]로 차감) */
  var RAFFLE_CHANCES = 3;
  var RAFFLE_TILES = 26;
  var RAFFLE_PRIZE_LIST = [
    { id: 'pass', icon: '🎟️', label: '1주 패스권', short: '1주 패스권' },
    { id: 'game30', icon: '🎮', label: '게임 30분 추가', short: '게임 30분' },
    { id: 'game60', icon: '🎮', label: '게임 1시간 추가', short: '게임 1시간' }
  ];
  var RAFFLE_BLANK = { id: 'blank', icon: '🍀', label: '꽝', short: '꽝' };
  function rafflePrize(id) {
    for (var i = 0; i < RAFFLE_PRIZE_LIST.length; i++) if (RAFFLE_PRIZE_LIST[i].id === id) return RAFFLE_PRIZE_LIST[i];
    return RAFFLE_BLANK;
  }
  function raffleLoad() {
    var r = loadJSON(LS.raffle, null);
    if (!r || typeof r !== 'object' || r.version !== 1) r = { version: 1, weeks: {}, rewards: [] };
    if (!r.weeks || typeof r.weeks !== 'object') r.weeks = {};
    if (!Array.isArray(r.rewards)) r.rewards = [];
    return r;
  }
  function raffleSave(r) { try { localStorage.setItem(LS.raffle, JSON.stringify(r)); } catch (e) {} }
  function raffleRng(seed) {
    var a = (seed >>> 0) || 1;
    return function () {
      a = (a + 0x6D2B79F5) | 0;
      var t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  /* 시드로 26칸 내용(당첨 3 + 꽝 23)을 결정적으로 섞는다 — 같은 시드 = 같은 배치 */
  function raffleShuffle(seed) {
    var arr = [];
    for (var i = 0; i < RAFFLE_TILES; i++) arr.push('blank');
    arr[0] = 'pass'; arr[1] = 'game30'; arr[2] = 'game60';
    var rnd = raffleRng(seed);
    for (var j = arr.length - 1; j > 0; j--) {
      var k = Math.floor(rnd() * (j + 1));
      var t = arr[j]; arr[j] = arr[k]; arr[k] = t;
    }
    return arr;
  }
  function ensureRaffleWeek(week, all) {
    var r = all || raffleLoad();
    var key = String(week);
    var st = r.weeks[key];
    if (!st || typeof st !== 'object') {
      var seed = (Math.floor(Math.random() * 0x7fffffff)) >>> 0;
      st = r.weeks[key] = { week: Number(week), seed: seed, order: raffleShuffle(seed), opened: {}, chances: 0, granted: false, granted_at: '' };
    }
    if (!Array.isArray(st.order) || st.order.length !== RAFFLE_TILES) st.order = raffleShuffle(st.seed || 1);
    if (!st.opened || typeof st.opened !== 'object') st.opened = {};
    if (!st.granted && weekHasEntry(week)) {
      st.granted = true; st.granted_at = new Date().toISOString(); st.chances = RAFFLE_CHANCES;
    }
    return st;
  }
  function raffleWeekState(week) {
    var r = raffleLoad();
    var st = ensureRaffleWeek(week, r);
    raffleSave(r);
    return st;
  }
  function raffleRewards(all) {
    var r = all || raffleLoad();
    var out = { pass: 0, game30: 0, game60: 0, items: r.rewards.slice() };
    r.rewards.forEach(function (it) {
      if (it && it.used) return;
      if (it && (it.prize === 'pass' || it.prize === 'game30' || it.prize === 'game60')) out[it.prize] += 1;
    });
    return out;
  }
  function pickRaffle(tile) {
    var week = curWeek();
    if (!weekHasEntry(week)) { toast('글을 제출하면 뽑기 3번이 열려요!'); return; }
    var r = raffleLoad();
    var st = ensureRaffleWeek(week, r);
    var idx = Number(tile);
    if (!(idx >= 0 && idx < RAFFLE_TILES)) return;
    if (Object.prototype.hasOwnProperty.call(st.opened, String(idx))) return;   // 이미 연 칸
    if (st.chances <= 0) { toast('이번 주 뽑기 기회를 다 썼어요! 다음 주에 또 열려요 🎰'); return; }
    var prize = st.order[idx];
    st.opened[String(idx)] = prize;
    st.chances -= 1;
    if (prize !== 'blank') {
      var p = rafflePrize(prize);
      r.rewards.unshift({ id: 'rw-' + week + '-' + idx + '-' + Date.now(), prize: prize, week: week, at: new Date().toISOString(), used: false, used_at: '' });
      toast('🎉 축하해요! ' + p.icon + ' ' + p.label + ' 당첨! 내 보상함에 담아 뒀어요');
    } else {
      toast('꽝! 🍀 남은 기회 ' + st.chances + '번 — 다음 칸에 행운이 있을지도!');
    }
    raffleSave(r);
    ui.raffleJustOpened = idx;
    renderMission();
  }
  function useRaffleReward(id) {
    var r = raffleLoad();
    var hit = null;
    for (var i = 0; i < r.rewards.length; i++) if (r.rewards[i].id === id) hit = r.rewards[i];
    if (!hit || hit.used) return;
    hit.used = true;
    hit.used_at = new Date().toISOString();
    raffleSave(r);
    renderAll();
    toast('보상 사용 완료로 표시했어요 ✓');
  }
  function scheduleRaffleToast() {
    if (raffleToastTimer) clearTimeout(raffleToastTimer);
    raffleToastTimer = setTimeout(function () {
      raffleToastTimer = null;
      toast('🎰 이번 주 뽑기 기회 3번 생겼어! 미션 탭에서 뽑아 봐!');
    }, 2700);
  }
  function raffleCardHtml() {
    var week = curWeek();
    var r = raffleLoad();
    var st = ensureRaffleWeek(week, r);
    raffleSave(r);
    var locked = !weekHasEntry(week) || !st.granted;
    var just = ui.raffleJustOpened;
    ui.raffleJustOpened = -1;
    var html = '<div class="card raffle-card' + (locked ? ' locked' : '') + '" id="raffleCard">' +
      '<div class="manage-title"><span>🎰 이번 주 뽑기판 (26칸)</span><small>' + esc(String(state.config.year_label || '2027')) + ' · ' + week + '주차</small></div>' +
      '<div class="raffle-status' + (locked ? ' lock' : '') + '" id="raffleStatus">' +
      (locked ? '🔒 글을 제출하면 뽑기 3번이 열려요!'
        : (st.chances > 0 ? '🎁 원하는 칸을 톡 눌러 뽑아 보세요! <b>남은 기회 <span id="raffleChances">' + st.chances + '</span>/' + RAFFLE_CHANCES + '</b>'
          : '🎰 이번 주 뽑기 기회를 다 썼어요! <b>남은 기회 <span id="raffleChances">0</span>/' + RAFFLE_CHANCES + '</b>')) +
      '</div>';
    if (!locked) {
      html += '<div class="raffle-dots" id="raffleDots">' +
        [0, 1, 2].map(function (i) { return '<span class="rdot' + (i < st.chances ? ' on' : '') + '">' + (i < st.chances ? '🎫' : '·') + '</span>'; }).join('') + '</div>';
    }
    html += '<div class="raffle-grid" id="raffleGrid">';
    for (var i = 0; i < RAFFLE_TILES; i++) {
      var key = String(i);
      if (Object.prototype.hasOwnProperty.call(st.opened, key)) {
        var pid = st.opened[key];
        var p = pid === 'blank' ? RAFFLE_BLANK : rafflePrize(pid);
        html += '<button type="button" class="raffle-tile open ' + (pid === 'blank' ? 'blank' : 'win') + (just === i ? ' just' : '') + '" id="raffleTile' + i + '" data-tile="' + i + '" disabled aria-label="' + (i + 1) + '번 칸 — ' + esc(p.label) + '">' +
          '<span class="rt-face">' + p.icon + '</span><span class="rt-label">' + esc(p.short) + '</span></button>';
      } else {
        html += '<button type="button" class="raffle-tile' + (locked ? ' dim' : '') + '" id="raffleTile' + i + '" data-tile="' + i + '"' + (locked ? ' disabled' : ' data-action="raffle-pick"') + ' aria-label="' + (i + 1) + '번 뽑기 칸">' +
          '<span class="rt-back">?</span></button>';
      }
    }
    html += '</div>';
    if (!locked && st.chances <= 0) html += '<div class="raffle-done-note">이번 주 3번 다 뽑았어요! 다음 주에 새로 열려요 🎰</div>';
    var rw = raffleRewards(r);
    html += '<div class="raffle-box" id="raffleBox">' +
      '<div class="rb-title">🎁 내 보상함</div>' +
      '<div class="rb-counts">' +
      '<span class="rb-chip pass">🎟️ 1주 패스권 <b id="rbPass">' + rw.pass + '</b>장</span>' +
      '<span class="rb-chip g30">🎮 게임 30분 <b id="rbGame30">' + rw.game30 + '</b>장</span>' +
      '<span class="rb-chip g60">🎮 게임 1시간 <b id="rbGame60">' + rw.game60 + '</b>장</span>' +
      '</div>';
    if (rw.items.length) {
      html += '<div class="rb-history" id="rbHistory">' + rw.items.slice(0, 20).map(function (it) {
        var p = it.prize === 'blank' ? RAFFLE_BLANK : rafflePrize(it.prize);
        return '<div class="rb-row' + (it.used ? ' used' : '') + '"><span>' + p.icon + ' ' + esc(p.label) + ' · ' + it.week + '주차' + (it.used ? ' · 사용 완료 ✓' : '') + '</span><span>' + esc(fmtDate(it.at)) + '</span></div>';
      }).join('') + '</div>';
    } else {
      html += '<div class="rb-empty" id="rbEmpty">아직 뽑은 보상이 없어요</div>';
    }
    html += '</div></div>';
    return html;
  }
  function parentRaffleHtml() {
    var r = raffleLoad();
    var rw = raffleRewards(r);
    var html = '<div class="card raffle-admin" id="parentRaffleCard">' +
      '<div class="manage-title"><span>🎰 뽑기 당첨 내역 · 보상함 관리</span><small>사용 완료를 누르면 차감돼요</small></div>' +
      '<div class="ra-counts" id="raCounts">보유 · 🎟️ 1주 패스권 <b>' + rw.pass + '</b>장 · 🎮 게임 30분 <b>' + rw.game30 + '</b>장 · 🎮 게임 1시간 <b>' + rw.game60 + '</b>장</div>';
    if (!rw.items.length) {
      html += '<p class="ra-empty">아직 뽑기 당첨 내역이 없어요. 태호가 미션 탭에서 뽑으면 여기에 모여요!</p>';
    } else {
      html += '<div class="ra-list" id="raList">';
      rw.items.forEach(function (it) {
        var p = it.prize === 'blank' ? RAFFLE_BLANK : rafflePrize(it.prize);
        html += '<div class="ra-row' + (it.used ? ' used' : '') + '" data-reward="' + esc(it.id) + '">' +
          '<span class="ra-ico">' + p.icon + '</span>' +
          '<span class="ra-txt"><b>' + esc(p.label) + '</b><small>' + it.week + '주차 · ' + esc(fmtDate(it.at)) + (it.used ? ' · 사용 완료 ✓' : '') + '</small></span>' +
          (it.used ? '<span class="ra-used">사용 완료</span>' : '<button type="button" class="mini-btn ra-use" data-action="raffle-use" data-id="' + esc(it.id) + '">사용 완료</button>') +
          '</div>';
      });
      html += '</div>';
    }
    html += '</div>';
    return html;
  }

  /* ── 서버 통신 ── */
  function fetchJSON(url, opts) {
    return fetch(url, opts).then(function (r) { return r.text().then(function (t) { var d; try { d = JSON.parse(t); } catch (e) { throw new Error('BAD_JSON'); } if (!r.ok && !d) throw new Error('HTTP_' + r.status); return d; }); });
  }
  function postAction(payload, opts) {
    opts = opts || {};
    if (!isSync()) return Promise.resolve({ ok: true, local: true });
    return fetchJSON(gasUrl, {
      method: 'POST', redirect: 'follow',
      headers: { 'Content-Type': 'text/plain;charset=utf-8' },
      body: JSON.stringify(payload)
    }).then(function (data) {
      if (!data || data.ok === false) throw new Error((data && data.error) || 'SERVER_ERROR');
      online = true;
      if (data.state) { adoptServerState(data.state); }
      renderWeek();
      if (opts.queueOnFail !== false && payload.action !== 'saveDraft') {
        // 성공했으면 그 사이 대기열에 쌓인 건 없음
      }
      return data;
    }).catch(function (err) {
      online = false;
      if (opts.queueOnFail !== false && payload.action !== 'saveDraft') {
        queue.push(payload);
        try { localStorage.setItem(LS.queue, JSON.stringify(queue)); } catch (e) {}
      }
      renderAll();
      return { ok: false, error: String(err && err.message || err) };
    });
  }
  function syncNow(opts) {
    opts = opts || {};
    if (!isSync() || syncBusy) return Promise.resolve(false);
    syncBusy = true;
    var flush = Promise.resolve();
    if (queue.length) {
      flush = (function () {
        var i = 0;
        function next() {
          if (i >= queue.length) return Promise.resolve();
          return fetchJSON(gasUrl, { method: 'POST', redirect: 'follow', headers: { 'Content-Type': 'text/plain;charset=utf-8' }, body: JSON.stringify(queue[i]) })
            .then(function (d) { if (!d || d.ok === false) throw new Error('QUEUE_FAIL'); queue.shift(); i++; try { localStorage.setItem(LS.queue, JSON.stringify(queue)); } catch (e) {} return next(); });
        }
        return next();
      })();
    }
    return flush.then(function () {
      return fetchJSON(gasUrl + (gasUrl.indexOf('?') >= 0 ? '&' : '?') + 'action=sync&t=' + Date.now(), { redirect: 'follow', cache: 'no-store' });
    }).then(function (d) {
      if (!d || !d.ok) throw new Error((d && d.error) || 'SYNC_FAIL');
      online = true;
      adoptServerState(d.state);
      return true;
    }).catch(function () {
      online = false;
      renderAll();
      return false;
    }).then(function (ok) { syncBusy = false; return ok; });
  }
  /* ── v8: 선물 문구 · 가족 접속 비번 서버 동기화 (Code.gs v4 하위 호환) ──
     sync 응답 config에 gift20_msg · gift52_msg · gift150_msg · gate_pin 이 오면 기기에 반영하고,
     저장할 때도 같은 값을 서버로 보낸다. 구버전 서버(필드 없음)면 로컬에만 저장하고 아무것도 보내지 않는다. */
  function serverConfigOf(raw) { return (raw && raw.config && typeof raw.config === 'object') ? raw.config : null; }
  function applyServerSettings(raw) {
    var c = serverConfigOf(raw);
    if (!c) { serverSettingsSync = false; return; }
    var hasGift = ('gift20_msg' in c) || ('gift52_msg' in c) || ('gift150_msg' in c);
    var hasGate = ('gate_pin' in c);
    serverSettingsSync = hasGift || hasGate;
    if (!serverSettingsSync) return;
    if (hasGift) {
      var mg = loadJSON(LS.mission, {}) || {};
      [['gift20', 'gift20_msg'], ['gift52', 'gift52_msg'], ['gift150', 'gift150_msg']].forEach(function (pair) {
        if (!(pair[1] in c)) return;
        mg[pair[0]] = String(c[pair[1]] == null ? '' : c[pair[1]]).trim().slice(0, 40);
      });
      try { localStorage.setItem(LS.mission, JSON.stringify(mg)); } catch (e) {}
    }
    if (hasGate) {
      var gp = String(c.gate_pin == null ? '' : c.gate_pin).replace(/\D/g, '');
      if (/^\d{4}$/.test(gp)) {
        var g = gateState();
        if (gp === GATE_PIN_DEFAULT) delete g.pin; else g.pin = gp;
        saveGateState(g);
      }
    }
  }
  function adoptServerState(raw) {
    applyServerSettings(raw);
    state = normalizeState(raw);
    saveLocal();
    renderAll();
  }
  function pushServerConfig(key, value) {
    if (!isSync() || !serverSettingsSync) return;
    try {
      fetchJSON(gasUrl, {
        method: 'POST', redirect: 'follow',
        headers: { 'Content-Type': 'text/plain;charset=utf-8' },
        body: JSON.stringify({ action: 'updateConfig', key: key, value: String(value == null ? '' : value) })
      }).then(function (d) {
        if (d && d.ok && d.state) { online = true; adoptServerState(d.state); }
      }).catch(function () {});
    } catch (e) {}
  }
  function scheduleCloudDraftSave() {
    if (!isSync()) return;
    if (cloudDraftTimer) clearTimeout(cloudDraftTimer);
    cloudDraftTimer = setTimeout(function () {
      var body = $('#bodyInput').value;
      if (!body.trim()) return;
      var cur = curWeek();
      var topic = getTopic(cur) || { title: '', hints_json: [] };
      postAction({
        action: 'saveDraft',
        entry: {
          id: 'w' + cur, week_no: cur, year_label: String(state.config.year_label || '2027'),
          topic_title: topic.title, topic_hints: hintsOf(topic), body: body,
          image_data_or_url: '', char_count: countChars(body)
        }
      }, { queueOnFail: false, silent: true });
    }, 5000);
  }

  /* ────────────────────────── 4. 임시 저장 ────────────────────────── */
  function loadDrafts() { return loadJSON(LS.draft, {}) || {}; }
  function saveDraftLocal() {
    var drafts = loadDrafts();
    drafts[String(curWeek())] = { body: $('#bodyInput').value, image: ui.pendingAttachment || '', updated_at: Date.now() };
    try { localStorage.setItem(LS.draft, JSON.stringify(drafts)); } catch (e) {}
    scheduleCloudDraftSave();
  }
  function clearDraftLocal(w) {
    var drafts = loadDrafts();
    delete drafts[String(w)];
    try { localStorage.setItem(LS.draft, JSON.stringify(drafts)); } catch (e) {}
  }
  function loadDraftForCurrentWeek() {
    var drafts = loadDrafts();
    var d = drafts[String(curWeek())];
    $('#bodyInput').value = d && d.body ? d.body : '';
    ui.pendingAttachment = d && d.image ? d.image : null;
  }

  /* ────────────────────────── 5. 감상평 초안 자동 생성 ────────────────────────── */
  function pickCoreQuote(sentences, variant) {
    var cands = sentences.filter(function (s) { return s.replace(/[\s.!?~…"'“”]/g, '').length >= 8; });
    if (!cands.length) return '';
    var scored = cands.map(function (s, i) {
      var sc = 0;
      if (/(왜냐하면|때문|그래서|그러니까|그런데|하지만)/.test(s)) sc += 3;
      if (/(하고 싶|해 보고 싶|해보고 싶|노력|연습|할 것 같|계획)/.test(s)) sc += 2;
      if (/(기대|걱정|느꼈|생각|마음|좋겠|중요|궁금)/.test(s)) sc += 1;
      var len = s.replace(/\s/g, '').length;
      if (len >= 16 && len <= 58) sc += 2;
      return { s: s, sc: sc, i: i };
    }).sort(function (a, b) { return b.sc - a.sc || a.i - b.i; });
    var top = scored.slice(0, Math.min(3, scored.length));
    var pick = top[variant % top.length];
    var q = pick.s.trim().replace(/^["“”'']+|["“”'']+$/g, '').trim();
    q = q.replace(/[.!?~…]+$/g, '').trim();
    if (q.length > 44) {
      var cut = q.slice(0, 44);
      var sp = cut.lastIndexOf(' ');
      q = (sp > 20 ? cut.slice(0, sp) : cut).trim();
    }
    return q;
  }
  function buildPraise(body, sentences) {
    var list = [];
    if (/(왜냐하면|때문|그래서|그러니까)/.test(body)) list.push('이유를 차근차근 밝혀 준 것');
    if (/(해 보고 싶|하고 싶|해보고 싶|연습|노력|계획)/.test(body)) list.push('스스로 해 보고 싶은 방법까지 생각해 낸 것');
    if (/(기대|설레)/.test(body) && /(걱정|무서|떨리)/.test(body)) list.push('기대되는 마음과 걱정되는 마음을 둘 다 솔직하게 꺼내 준 것');
    if (body.replace(/\s/g, '').length >= GOAL_CHARS || sentences.length >= GOAL_SENTENCES) list.push('다섯 줄이 넘도록 생각을 길게 이어 쓴 것');
    if (/(친구|엄마|아빠|가족|동생|형|누나)/.test(body)) list.push('주변 사람을 떠올리며 마음을 담아 쓴 것');
    if (!list.length) list.push('자기 생각을 자기 말로 솔직하게 써 준 것');
    return list;
  }
  function buildNextQuestion(entry, variant) {
    var title = String(entry && entry.topic_title || '');
    var pool = [];
    if (/가족|설명서/.test(title)) pool.push('다음 주엔 우리 가족이 꼭 같이 해 보고 싶은 일도 들려줄래?');
    if (/용돈|만 원|10만/.test(title)) pool.push('진짜로 10만 원이 생기면 제일 먼저 살 것도 알려 줘!');
    if (/시간|하루|주말|스마트폰/.test(title)) pool.push('만약 하루가 두 번 온다면 뭘 하며 보낼지도 궁금해!');
    if (/교장|학교|교실|우리 반/.test(title)) pool.push('네가 만든 학교의 급식 메뉴도 다음에 들려줄래?');
    if (/친구|여행/.test(title)) pool.push('그 친구랑 다음에 같이 하고 싶은 것도 알려 줄래?');
    if (/타임캡슐|미래|10년|스무 살/.test(title)) pool.push('스무 살의 네가 이 편지를 보면 뭐라고 답할지도 궁금해!');
    if (/동물/.test(title)) pool.push('동물이 한 말 중에 제일 웃겼던 건 뭐였는지도 알려 줘!');
    if (/규칙|인터넷/.test(title)) pool.push('네가 만든 규칙을 친구가 어기면 어떻게 할지도 궁금해!');
    pool.push('다음 글에서는 네가 제일 좋아하는 것도 하나 들려줄래?', '오늘 이야기 더 듣고 싶다! 다음엔 뭘 써 볼까?', '네 생각을 하나 더 들려줄래?');
    return pool[variant % pool.length];
  }
  function generateDraft(entry, senderMode, variant) {
    var v = Math.max(0, variant | 0);
    var body = String(entry && entry.body || '').trim();
    var sentences = splitSentences(body);
    var quote = pickCoreQuote(sentences, v);
    var iAm = senderMode === '엄마' ? '엄마는' : senderMode === '아빠' ? '아빠는' : '엄마도 아빠도';
    var openings = [
      '태호야, 오늘 글 읽으면서 ' + iAm + ' 마음이 참 따뜻해졌어!',
      '태호야, 네 생각을 읽으니 ' + iAm + ' 괜히 신이 났어!',
      '태호야, 솔직하게 써 준 네 글을 ' + iAm + ' 몇 번이나 다시 읽었어.'
    ];
    var praises = buildPraise(body, sentences);
    var praise = praises[v % praises.length];
    var praiseMore = praises.length > 1 ? praises[(v + 1) % praises.length] : '';
    var praiseAdv = praise.replace(/ 것$/, '');   // '…한 것' + '게' → '…한 게'
    var impressivePool = senderMode === '엄마'
      ? ['정말 기특했어', '참 대단하더라', '마음이 찡했어']
      : senderMode === '아빠'
        ? ['진짜 멋지더라', '참 고학년답더라', '아빠 마음에 쏙 들었어']
        : ['정말 기특했어', '진짜 고학년답고 멋지더라', '참 대단하더라'];
    var impressive = impressivePool[v % impressivePool.length];
    var tail = /다$/.test(quote) ? '고' : '라고';
    var middlePool = quote
      ? [
          '특히 “' + quote + '”' + tail + ' ' + praiseAdv + ' 게 ' + impressive + '.',
          '“' + quote + '”' + tail + ' 쓴 부분이 특히 좋았어. ' + praiseAdv + ' 게 ' + impressive + '.',
          '무엇보다 “' + quote + '”' + tail + ' 적어 준 게 눈에 쏙 들어왔어. ' + praiseAdv + ' 게 ' + impressive + '.'
        ]
      : [
          praiseAdv + ' 게 ' + impressive + '.',
          '무엇보다 ' + praiseAdv + ' 게 ' + impressive + '.',
          '특히 ' + praiseAdv + ' 게 ' + impressive + '.'
        ];
    var middle = middlePool[v % middlePool.length];
    if (praiseMore && (v % 2 === 1)) middle += ' ' + praiseMore + ' 것도 정말 좋았어.';
    var closings = senderMode === '엄마'
      ? ['엄마는 네가 하나씩 해 나가는 모습을 가까이서 지켜볼게!', '엄마는 언제나 네 편이야. 오늘도 수고했어!']
      : senderMode === '아빠'
        ? ['아빠도 네가 좋아하는 거 챙겨 하면서 계획 세우는 걸 옆에서 응원할게!', '아빠는 네가 어떤 걸 해내든 끝까지 믿고 지켜봐 줄게!']
        : ['엄마도 아빠도 네가 하나씩 해 나가는 걸 옆에서 응원할게!', '엄마도 아빠도 우리 태호가 제일 자랑스러워!'];
    var closing = closings[v % closings.length];
    var question = buildNextQuestion(entry, v);
    var heart = v % 2 === 0 ? '❤️' : '💛';
    return openings[v % openings.length] + '\n\n' + middle + '\n\n' + closing + ' ' + question + ' ' + heart;
  }
  function draftToHtml(text) {
    var html = esc(text).replace(/(“[^”]{1,64}”)/g, '<mark class="highlight">$1</mark>');
    return html.split('\n').join('<br>');
  }
  function readDraftText(el) {
    return String(el.innerText || el.textContent || '').replace(/\u00a0/g, ' ').replace(/\n+$/, '');
  }

  /* ────────────────────────── 6. 렌더링 ────────────────────────── */
  function toast(msg) {
    var t = $('#toast');
    t.textContent = msg;
    t.classList.remove('hidden');
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { t.classList.add('hidden'); }, 2600);
  }

  function renderAll() {
    if (!state) return;
    if (isGateLocked()) return;   // 가족 접속 잠금 전에는 본문을 그리지 않는다
    document.body.classList.toggle('parent-mode', ui.tab === 'mailbox');
    renderTabs();
    renderWeek();
    renderArchive();
    renderReplies();
    renderMission();
    renderMailbox();
  }

  function renderTabs() {
    $$('#tabbar .nav-item').forEach(function (b) {
      var on = b.getAttribute('data-tab') === ui.tab;
      b.classList.toggle('on', on);
      b.classList.toggle('dad', on && ui.tab === 'mailbox');
    });
    $$('#main .view').forEach(function (v) { v.classList.toggle('active', v.id === 'view-' + ui.tab); });
  }

  function renderWeek() {
    var cur = curWeek();
    var cfg = state.config;
    var avatarSrc = cfg.avatar_url ? cfg.avatar_url : AVATAR_DEFAULT;
    var av = $('#kidAvatar'); if (av && av.getAttribute('src') !== avatarSrc) av.setAttribute('src', avatarSrc);
    var topic = getTopic(cur) || { title: '이번 주 자유 주제', subtitle: '이번 주는 어떤 생각이든 자유롭게 써 보자!', hints_json: ['💭 왜 그렇게 생각했어?', '🤔 만약 ~라면?', '✨ 내가 바꿔 보고 싶은 점'] };
    var hints = hintsOf(topic);
    while (hints.length < 3) hints.push(['💭 왜 그렇게 생각했어?', '🤔 만약 ~라면?', '✨ 내가 바꿔 보고 싶은 점'][hints.length]);
    var streak = computeStreak();
    var streakTxt = streak > 0 ? ('🔥 ' + streak + '주 연속 도전 중!') : '🌱 이번 주가 첫 시작!';
    var card = $('#topicCard');
    if (card) {
      card.innerHTML =
        '<div class="week-row"><span class="week-badge">' + esc(cfg.year_label || '2027') + ' · ' + cur + '주차</span>' +
        '<span class="streak">' + esc(streakTxt) + '</span></div>' +
        '<div class="topic-title" id="topicTitle">' + esc(topic.title) + '</div>' +
        '<div class="topic-sub" id="topicSub">' + esc(topic.subtitle || '') + '</div>' +
        '<div class="hints" id="topicHints">' + hints.map(function (h) { return '<span class="hint">' + esc(h) + '</span>'; }).join('') + '</div>';
    }
    var banner = $('#offlineBanner');
    if (banner) banner.classList.toggle('hidden', !(isSync() && !online));
    renderWeekReminder();
    renderAttachment();
    updateMeter();
  }

  function renderAttachment() {
    var box = $('#attachPreview'), img = $('#attachImg');
    if (!box || !img) return;
    if (ui.pendingAttachment) {
      img.src = ui.pendingAttachment;
      box.classList.remove('hidden');
    } else {
      img.removeAttribute('src');
      box.classList.add('hidden');
    }
  }

  function bodyStats() {
    var body = $('#bodyInput') ? $('#bodyInput').value : '';
    var chars = countChars(body);
    var sents = countSentences(body);
    var ratio = Math.min(1, Math.max(chars / GOAL_CHARS, sents / GOAL_SENTENCES));
    var reached = chars >= GOAL_CHARS || sents >= GOAL_SENTENCES;
    return { chars: chars, sents: sents, ratio: ratio, reached: reached };
  }
  function updateMeter() {
    var st = bodyStats();
    var pill = $('#meterPill'), fill = $('#barFill'), info = $('#charInfo'), goal = $('#goalInfo');
    if (pill) {
      pill.textContent = st.reached ? '✓ 5줄 달성!' : ('✍️ 5줄 도전 중 (' + Math.round(st.ratio * 100) + '%)');
      pill.classList.toggle('ok', st.reached);
    }
    if (fill) fill.style.width = Math.round(st.ratio * 100) + '%';
    if (info) info.textContent = st.chars + '자 · ' + st.sents + '문장';
    if (goal) goal.textContent = st.reached ? '목표: 5줄 이상 ✓' : '목표: 5줄 이상 (약 ' + GOAL_CHARS + '자)';
  }

  function renderArchive() {
    var box = $('#archiveContent');
    if (!box) return;
    var pill = $('#semesterPill');
    if (pill) pill.textContent = state.config.semester_label || '5학년 1학기';
    var list = archiveEntries().slice().sort(function (a, b) {
      return (parseDate(b.sent_at) || 0) - (parseDate(a.sent_at) || 0) || b.week_no - a.week_no;
    });
    var streak = computeStreak();
    var html = '';
    html += '<div class="card hero"><div class="hero-l">' +
      '<div class="h-sub">엄태호 · ' + esc(state.config.year_label || '2027') + ' 기록</div>' +
      '<div class="h-big">차곡차곡 쌓이는 중 ✨</div></div>' +
      '<div class="hero-stats"><div class="stat"><b>' + list.length + '</b><span>편</span></div>' +
      '<div class="stat"><b>' + streak + '주</b><span>연속</span></div></div></div>';
    html += '<div class="sec-row"><span class="sec-t">주차별 글 모아보기</span><span class="sec-b">전체 ' + list.length + '편</span></div>';
    if (!list.length) {
      html += '<div class="card empty-card"><div class="big">📝</div><b>아직 쌓인 생각글이 없어요</b><p>이번 주 주제로 첫 글을 쓰고<br>엄빠에게 보내 보자!</p></div>';
    } else {
      list.forEach(function (e) {
        var cls = e.status === 'replied' ? 'done' : 'wait';
        html += '<button type="button" class="card entry" data-action="open-entry" data-id="' + esc(e.id) + '">' +
          '<div class="e-top"><span class="e-wk ' + cls + '">' + esc(weekLabel(e) + ' · ' + statusText(e)) + '</span>' +
          '<span class="e-date">' + esc(fmtDate(e.sent_at)) + '</span></div>' +
          '<div class="e-title">' + esc(e.topic_title) + '</div>' +
          '<div class="e-prev">' + esc(truncate(e.body, 70)) + '</div>' +
          (e.final_reply ? '<div class="e-reply">💌 ' + esc(e.replied_by || '엄빠') + ': “' + esc(truncate(e.final_reply, 60)) + '”</div>' : '') +
          '</button>';
      });
    }
    html += '<button type="button" class="pdf-btn" data-action="open-print">📖 한 학기 생각글쓰기 책자(PDF)로 저장하기</button>';
    box.innerHTML = html;
  }

  function renderReplies() {
    var box = $('#replyList');
    if (!box) return;
    var list = repliedEntries();
    var pill = $('#replyCountPill');
    if (pill) pill.textContent = '받은 편지 ' + list.length + '통';
    if (!list.length) {
      box.innerHTML = '<div class="card empty-card"><div class="big">💌</div><b>아직 엄빠 답장이 없어요</b><p>글을 보내면 엄마·아빠가 편지로<br>답장을 보내 줄 거예요!</p></div>';
      return;
    }
    var html = '';
    list.forEach(function (e) {
      var unread = !e.kid_read;
      var hearted = !!hearts[e.id];
      html += '<article class="card reply-card' + (unread ? ' unread' : '') + '" data-action="open-reply" data-id="' + esc(e.id) + '">' +
        '<div class="reply-top"><span class="reply-from">💌 ' + esc(e.replied_by || '엄빠') + '의 답장</span><span class="reply-date">' + esc(fmtDate(e.replied_at)) + '</span></div>' +
        '<div class="reply-topic">' + esc(weekLabel(e) + ' · ' + e.topic_title) + '</div>' +
        '<div class="letter-paper">' + esc(e.final_reply).replace(/\n/g, '<br>') + '</div>' +
        '<div class="reply-foot"><span>' + (unread ? '<span class="new-tag">새 답장</span>' : '<span class="read-tag">읽음 ✓</span>') + '</span>' +
        '<button type="button" class="heart-btn" data-action="toggle-heart" data-id="' + esc(e.id) + '" aria-label="하트 스티커">' + (hearted ? '❤️' : '🤍') + '</button></div>' +
        '</article>';
    });
    box.innerHTML = html;
  }

  /* ── 미션 탭 ── */
  function hmCardHtml(id, stateCls, icon, title, sub, badge) {
    return '<div class="card hidden-mission ' + stateCls + '" id="' + id + '">' +
      '<div class="hm-head"><div class="hm-ico">' + icon + '</div>' +
      '<div class="hm-info"><div class="hm-title" id="' + id + 'Title">' + esc(title) + '</div>' +
      '<div class="hm-sub" id="' + id + 'Sub">' + esc(sub) + '</div></div>' +
      '<span class="hm-badge" id="' + id + 'Badge">' + esc(badge) + '</span></div></div>';
  }
  /* 히든 미션 3종 카드 — 3단계: 완전 잠김(🔒 ??? · 공통 안내) → 힌트 발견(💡 한 줄 힌트) → 완전 해금(조건·단계·점수)
     엄빠 모드(parentPreview)는 잠금·힌트·해금 상태와 무관하게 3종 정확한 조건·단계·달성 횟수 미리보기 */
  function hiddenMissionCardsHtml(st, parentPreview, prefix) {
    var out = '';
    var P = prefix || '';
    /* ① 줄 수 돌파 레벨업 (10줄 → 15줄) */
    var L = st.line;
    if (L.unlocked) {
      if (L.masterCleared) {
        out += hmCardHtml(P + 'hmLine', 'unlocked', '👑', '👑 히든 미션 ① 15줄 마스터!',
          '👑 15줄 마스터 완료 · 이후 15줄 이상 매주 +1점! · 달성 ' + L.count + '주 · 보너스 +' + L.bonus + '점', '+' + L.bonus + '점');
      } else {
        out += hmCardHtml(P + 'hmLine', 'unlocked', '✨', '✨ 히든 미션 ① 줄 수 돌파',
          LINE_START_TARGET + '줄 → 현재 ' + L.target + '줄 도전 중 · 연속 ' + L.streak + '/' + LINE_LEVEL_STREAK + '주 · 달성 ' + L.count + '주 · 보너스 +' + L.bonus + '점', '+' + L.bonus + '점');
      }
    } else if (parentPreview) {
      out += hmCardHtml(P + 'hmLine', 'locked preview', '✨', '✨ 히든 미션 ① 줄 수 돌파 (10→15줄)',
        '미리보기 · 10줄 이상 쓰면 주차당 +1점 · 3주 연속이면 그 주 +1점 더 & 다음 줄로 레벨업! 현재 ' + L.target + '줄 도전 중 · 연속 ' + L.streak + '/3주 · 달성 ' + L.count + '주 · 보너스 +' + L.bonus + '점', '미리보기');
    } else if (L.hintUnlocked) {
      out += hmCardHtml(P + 'hmLine', 'locked hint', '🔒', '🔒 히든 미션 ① · 힌트 발견!', HIDDEN_LINE_HINT, '💡');
    } else {
      out += hmCardHtml(P + 'hmLine', 'locked', '🔒', '🔒 히든 미션 ①', HIDDEN_LOCKED_TEXT, '???');
    }
    /* ② 얼리버드 작가 — 힌트: 수·목 제출 존재 */
    var E = st.early;
    if (E.unlocked) {
      out += hmCardHtml(P + 'hmEarly', 'unlocked', '🐦', '🐦 얼리버드 작가 (+1점)',
        '월·화요일 제출 보너스 · 달성 ' + E.count + '주 · 보너스 +' + E.bonus + '점', '+' + E.bonus + '점');
    } else if (parentPreview) {
      out += hmCardHtml(P + 'hmEarly', 'locked preview', '🐦', '🐦 얼리버드 작가 (+1점)',
        '미리보기 · 월·화요일(Asia/Seoul) 안에 제출하면 주차당 +1점 · 힌트 ' + (E.hintUnlocked ? '발견' : '아직') + ' · 달성 ' + E.count + '주 · 보너스 +' + E.bonus + '점', '미리보기');
    } else if (E.hintUnlocked) {
      out += hmCardHtml(P + 'hmEarly', 'locked hint', '🔒', '🔒 히든 미션 ② · 힌트 발견!', HIDDEN_EARLY_HINT, '💡');
    } else {
      out += hmCardHtml(P + 'hmEarly', 'locked', '🔒', '🔒 히든 미션 ②', HIDDEN_LOCKED_TEXT, '???');
    }
    /* ③ 꼬마 화가 — 힌트: 누적 3편 이상 제출 */
    var A = st.art;
    if (A.unlocked) {
      out += hmCardHtml(P + 'hmArt', 'unlocked', '🎨', '🎨 꼬마 화가 (+1점)',
        '그림·사진 첨부 보너스 · 달성 ' + A.count + '주 · 보너스 +' + A.bonus + '점', '+' + A.bonus + '점');
    } else if (parentPreview) {
      out += hmCardHtml(P + 'hmArt', 'locked preview', '🎨', '🎨 꼬마 화가 (+1점)',
        '미리보기 · 그림/사진을 붙여 제출하면 주차당 +1점 · 3편 이상 제출하면 힌트 발견 · 힌트 ' + (A.hintUnlocked ? '발견' : '아직') + ' · 달성 ' + A.count + '주 · 보너스 +' + A.bonus + '점', '미리보기');
    } else if (A.hintUnlocked) {
      out += hmCardHtml(P + 'hmArt', 'locked hint', '🔒', '🔒 히든 미션 ③ · 힌트 발견!', HIDDEN_ART_HINT, '💡');
    } else {
      out += hmCardHtml(P + 'hmArt', 'locked', '🔒', '🔒 히든 미션 ③', HIDDEN_LOCKED_TEXT, '???');
    }
    return out;
  }
  function renderMission() {
    var box = $('#missionContent');
    if (!box) return;
    var st = missionStats();
    var gifts = missionGifts();
    var year = state.config.year_label || '2027';
    var pill = $('#missionYearPill'); if (pill) pill.textContent = year + ' · 52주 도장판';
    var half = ui.missionHalf === 'second' ? 'second' : 'first';
    var start = half === 'first' ? 1 : 27;
    var end = half === 'first' ? 26 : 52;
    var parentPreview = !!ui.unlocked;
    var ms = [
      { id: 'ms20', target: 20, pts: 40, icon: '🎁', title: '20주 연속 성공 (40점)', gift: gifts.gift20 },
      { id: 'ms52', target: 50, pts: 100, icon: '🏆', title: '50주 연속 성공 (100점)', gift: gifts.gift52 }
    ];
    var html = '';
    var rm = reminderInfo();
    if (rm.show) html += '<div class="reminder-banner" id="missionReminder">' + esc(rm.text) + '</div>';
    var pSub = '기본 ' + st.basePoints + '점' + (st.hiddenUnlocked ? ' (+보너스 ' + st.bonusPoints + '점)' : '') + ' / ' + MAX_POINTS + '점';
    /* 1) 요약 카드 */
    html += '<div class="card mission-hero">' +
      '<div class="mh-top"><span class="mh-title">🎯 ' + esc(year) + ' 미션 현황</span><span class="mh-sub">글을 보내면 그 주에 쾅! 도장</span></div>' +
      '<div class="mh-points">' +
      '<div class="mh-pts-main"><span class="mh-pts-lab">⭐ 점수</span><b><span id="missionPoints">' + st.totalPoints + '</span>점</b><span class="mh-pts-max">/ ' + MAX_TOTAL_POINTS + '점</span></div>' +
      '<div class="mh-pts-sub" id="missionPointsSub">' + esc(pSub) + '</div>' +
      '</div>' +
      '<div class="mh-stats">' +
      '<div class="mh-stat"><span class="mh-lab">누적 도장</span><b><span id="missionTotal">' + st.total + '</span>개</b></div>' +
      '<div class="mh-stat"><span class="mh-lab">현재 연속</span><b><span id="missionCurrent">' + st.current + '</span>주</b></div>' +
      '<div class="mh-stat"><span class="mh-lab">최고 연속</span><b><span id="missionBest">' + st.best + '</span>주</b></div>' +
      '</div></div>';
    /* 2) 52주 도장판 (v7.1 — 미션 현황 바로 아래로 이동) */
    html += '<div class="card board-card">' +
      '<div class="manage-title"><span>🗓️ ' + esc(year) + '년 52주 도장판</span><small>도장을 누르면 그 주 글이 열려요</small></div>' +
      '<div class="seg-row">' +
      '<button type="button" class="seg-btn' + (half === 'first' ? ' on' : '') + '" id="segFirst" data-action="mission-half" data-half="first">상반기 (1~26주)</button>' +
      '<button type="button" class="seg-btn' + (half === 'second' ? ' on' : '') + '" id="segSecond" data-action="mission-half" data-half="second">하반기 (27~52주)</button>' +
      '</div><div class="stamp-grid" id="missionGrid">';
    for (var w = start; w <= end; w++) {
      var m = st.map[w];
      if (m) {
        html += '<button type="button" class="stamp-cell stamped ' + (m.replied ? 'replied' : 'submitted') + '" data-action="mission-week" data-week="' + w + '" aria-label="' + w + '주차 ' + (m.replied ? '답장 완료' : '제출 완료') + ' · +2점">' +
          '<span class="sc-wk">' + w + '주</span><span class="sc-stamp">쾅!</span><span class="sc-pts">+2점</span>' +
          (m.replied ? '<span class="sc-star">⭐</span>' : '') + '</button>';
      } else {
        html += '<button type="button" class="stamp-cell empty" data-action="mission-week" data-week="' + w + '" aria-label="' + w + '주차 아직 없음">' +
          '<span class="sc-wk">' + w + '주</span><span class="sc-dot"></span></button>';
      }
    }
    html += '</div>' +
      '<div class="stamp-legend"><span><i class="lg lg-sub"></i>제출 완료 쾅!</span><span><i class="lg lg-rep"></i>답장 완료 ⭐</span><span><i class="lg lg-empty"></i>아직 안 씀</span></div>' +
      '</div>';
    /* 2-2) v9: 🎰 이번 주 뽑기판 (26칸) — 도장판 바로 아래 */
    html += raffleCardHtml();
    /* 3) 히든 미션 3종 (달성 전에는 🔒·한 줄 힌트 · 엄빠 모드는 미리보기) */
    var anyHidden = st.line.unlocked || st.early.unlocked || st.art.unlocked;
    var hhTitle = (!parentPreview && !anyHidden) ? '🔒 히든 미션이 숨어 있어요!' : '✨ 히든 미션 3종';
    var hhSub = parentPreview ? '엄빠 미리보기 · 조건·단계·달성 횟수 확인'
      : ((!anyHidden) ? '글을 보내다 보면 하나씩 열려요 ✨' : '찾은 만큼 보너스 점수가 쌓여요!');
    html += '<div class="hidden-wrap" id="hiddenMission">' +
      '<div class="hidden-head"><span class="hh-title" id="hiddenHeadTitle">' + esc(hhTitle) + '</span><span class="hh-sub" id="hiddenHeadSub">' + esc(hhSub) + '</span></div>' +
      hiddenMissionCardsHtml(st, parentPreview) +
      '</div>';
    /* 4) 연속 달성 선물 마일스톤 2종 (20주 40점 · 50주 100점) */
    ms.forEach(function (m) {
      var prog = Math.min(m.target, st.best);
      var pct = Math.round(prog / m.target * 100);
      var done = st.best >= m.target;
      var remain = Math.max(0, m.target - prog);
      var stateTxt = done ? '달성! 🎉' : (m.target + '주까지 ' + remain + '주 남음');
      var progPts = Math.round(prog * POINTS_PER_WEEK);
      html += '<div class="card milestone' + (done ? ' done' : '') + '" id="' + m.id + '">' +
        '<div class="ms-head">' +
        '<div class="ms-ico">' + m.icon + '</div>' +
        '<div class="ms-info"><div class="ms-title">' + m.title + '</div><div class="ms-gift" id="' + m.id + 'Gift">' + esc(m.gift) + '</div></div>' +
        '<div class="ms-state" id="' + m.id + 'State">' + esc(stateTxt) + '</div>' +
        '</div>' +
        '<div class="ms-bar"><div class="ms-fill" id="' + m.id + 'Bar" style="width:' + pct + '%"></div></div>' +
        '<div class="ms-foot"><span id="' + m.id + 'Count">' + prog + ' / ' + m.target + '주 (' + progPts + ' / ' + m.pts + '점)</span><span class="ms-note">최고 연속 기준</span></div>' +
        '</div>';
    });
    /* 5) 150점 돌파 특급 선물 (기본 + 히든 보너스 총점 기준) */
    var p150 = Math.min(GIFT150_TARGET, st.totalPoints);
    var pct150 = Math.round(p150 / GIFT150_TARGET * 100);
    var done150 = st.totalPoints >= GIFT150_TARGET;
    var remain150 = Math.max(0, GIFT150_TARGET - st.totalPoints);
    var state150 = done150 ? '달성! 🎉' : (GIFT150_TARGET + '점까지 ' + remain150 + '점 남음');
    html += '<div class="card milestone' + (done150 ? ' done' : '') + '" id="ms150">' +
      '<div class="ms-head">' +
      '<div class="ms-ico">👑</div>' +
      '<div class="ms-info"><div class="ms-title">150점 돌파 (총점)</div><div class="ms-gift" id="ms150Gift">' + esc(gifts.gift150) + '</div></div>' +
      '<div class="ms-state" id="ms150State">' + esc(state150) + '</div>' +
      '</div>' +
      '<div class="ms-bar"><div class="ms-fill" id="ms150Bar" style="width:' + pct150 + '%"></div></div>' +
      '<div class="ms-foot"><span id="ms150Count">' + p150 + ' / ' + GIFT150_TARGET + '점</span><span class="ms-note">총점 기준</span></div>' +
      '</div>';
    box.innerHTML = html;
  }

  /* ── 엄빠의 우체통 ── */
  function renderMailbox() {
    var lock = $('#mailboxLock'), main = $('#mailboxMain');
    if (!lock || !main) return;
    if (!ui.unlocked) {
      lock.classList.remove('hidden');
      main.classList.add('hidden');
      main.innerHTML = '';
      mailboxHtml = '';
      return;
    }
    lock.classList.add('hidden');
    main.classList.remove('hidden');
    renderMailboxMain();
    main.innerHTML = mailboxHtml;
  }
  var mailboxHtml = '';
  function ensureSelectedPending(force) {
    var pend = pendingEntries();
    if (!pend.length) { ui.selectedEntryId = null; return null; }
    var cur = pend.filter(function (e) { return e.id === ui.selectedEntryId; })[0];
    if (!cur || force) {
      cur = pend[0];
      ui.selectedEntryId = cur.id;
      selectEntryDraft(cur, false);
    }
    return cur;
  }
  function selectEntryDraft(entry, keepVariant) {
    ui.draftEntryId = entry.id;
    ui.kidExpanded = false;
    if (!keepVariant) ui.draftVariant = 0;
    ui.draftSender = '엄빠 함께';
    ui.draftDirty = false;
    if (entry.draft_reply && entry.draft_reply.trim()) {
      ui.draftText = entry.draft_reply.trim();
      ui.draftSource = 'external';
    } else {
      ui.draftText = generateDraft(entry, ui.draftSender, ui.draftVariant);
      ui.draftSource = 'local';
    }
  }

  function renderMailboxMain() {
    var cur = curWeek();
    var giftRaw = loadJSON(LS.mission, {}) || {};
    var pend = pendingEntries();
    var sel = ensureSelectedPending(false);
    var nextW = cur + 1;
    var nextTopic = getTopic(nextW);
    var html = '';

    html += '<header class="header parent-head">' +
      '<div class="brand"><div class="brand-dot purple">🔒</div><span>엄빠의 우체통</span></div>' +
      '<div class="hdr-right">' +
      '<button type="button" class="icon-btn" data-action="open-settings" aria-label="설정 · 연결">⚙️</button>' +
      '<button type="button" class="pill dad pressable" data-action="lock-mailbox" aria-label="다시 잠그기">PIN 잠금 ✓</button>' +
      '</div></header>';

    html += '<div class="content">';
    if (isSync() && !online) {
      html += '<div class="offline-banner">📴 연결이 끊겨서 마지막으로 받은 내용을 보여 주고 있어요. 보낸 답장은 다시 연결되면 자동으로 전해져요.</div>';
    }

    /* 🎧 영어 퀘스트 열기 — 태호 모드에서 숨기고 엄빠 모드(잠금 해제 후)에만 둔다 */
    html += '<a class="card en-open" id="enQuestLink" href="english/" aria-label="영어 퀘스트 열기">' +
      '<span class="en-open-ico">🎧</span>' +
      '<span class="en-open-txt"><b>영어 퀘스트 열기</b><small>태호의 영어 말하기 앱으로 이동해요</small></span>' +
      '<span class="chev">›</span></a>';

    if (pend.length) {
      var firstW = pend[0];
      var alertTxt = pend.length === 1
        ? ((isTrial(firstW) ? '체험판' : firstW.week_no + '주차') + ' 글이 도착했어요!')
        : ('새 글이 ' + pend.length + '편 도착했어요!');
      html += '<div class="alert"><span class="alert-l">📬 ' + esc(alertTxt) + '</span><span class="alert-r">검수 대기 ' + pend.length + '건</span></div>';
    } else {
      html += '<div class="alert calm"><span class="alert-l">✨ 지금은 검수할 글이 없어요</span><span class="alert-r">검수 대기 0건</span></div>';
    }

    if (pend.length > 1) {
      html += '<div class="pending-tabs">' + pend.map(function (e) {
        var label = (isTrial(e) ? '체험판' : e.week_no + '주차') + ' 글';
        return '<button type="button" class="pending-tab' + (sel && sel.id === e.id ? ' on' : '') + '" data-action="select-pending" data-id="' + esc(e.id) + '">' + esc(label) + '</button>';
      }).join('') + '</div>';
    }

    if (sel) {
      var longBody = countChars(sel.body) > 110;
      var clamped = longBody && !ui.kidExpanded;
      html += '<div class="card kid-box' + (clamped ? ' clamp' : '') + '">' +
        '<div class="kid-head"><span class="kid-title">태호의 글 · ' + esc(weekLabel(sel)) + '</span>' +
        '<span class="kid-meta">' + sel.char_count + '자 · ' + paragraphCount(sel.body) + '문단 · ' + esc(fmtShortDate(sel.sent_at)) + '</span></div>' +
        '<div class="kid-topic-row"><div class="kid-topic">' + esc(sel.topic_title) + '</div>' +
        (longBody ? '<button type="button" class="kid-more" data-action="toggle-kid-text">' + (ui.kidExpanded ? '접기 ▴' : '전체 글 보기 ▾') + '</button>' : '') + '</div>' +
        '<div class="kid-body"><div class="kid-text">' + esc(sel.body) + '</div>' +
        (sel.image_data_or_url ? '<div class="kid-thumb" data-action="open-entry" data-id="' + esc(sel.id) + '" role="button" aria-label="첨부한 그림·사진 크게 보기"><img src="' + esc(sel.image_data_or_url) + '" alt="태호가 첨부한 그림·사진"><span class="kid-thumb-tip">🔍</span></div>' : '') +
        '</div></div>';

      html += '<div class="card draft-card">' +
        '<div class="draft-top"><span class="ai-badge">✨ 탱의 감상평 초안' + (ui.draftSource === 'external' ? ' · 직접 쓴 초안' : '') + '</span>' +
        '<span class="edit-tip">눌러서 직접 수정 가능</span></div>' +
        '<div class="draft-text" id="draftEditor" contenteditable="true" spellcheck="false" role="textbox" aria-label="탱의 감상평 초안">' + draftToHtml(ui.draftText) + '</div>' +
        '<div class="sender-row"><span class="sender-label">보내는 사람</span>' +
        ['엄빠 함께', '엄마', '아빠'].map(function (s) {
          return '<button type="button" class="sender-chip' + (ui.draftSender === s ? ' on' : '') + '" data-action="pick-sender" data-sender="' + esc(s) + '">' + esc(s) + '</button>';
        }).join('') + '</div></div>';

      html += '<div class="next-topic"><span class="nt-text">다음 주: <b>' + esc(nextTopic ? nextTopic.title : '아직 정하지 않았어요') + '</b></span>' +
        '<button type="button" class="next-chg" data-action="change-topic" data-target="next">주제 바꾸기</button></div>';

      html += '<div class="btn-row">' +
        '<button type="button" class="btn-sub purple" data-action="regen-draft">다시 초안</button>' +
        '<button type="button" class="btn-main purple" data-action="send-reply">확인 · 태호에게 보내기 💌</button>' +
        '</div>';
    } else {
      html += '<div class="card empty-card"><div class="big">🎉</div><b>지금은 검수할 글이 없어요</b><p>태호가 새 글을 보내면 여기로 쏙 도착해요!<br>아래에서 다음 주 주제도 미리 정해 둘 수 있어요.</p></div>';
    }

    /* 주제 관리 — 항상 한눈에 */
    var curTopic = getTopic(cur);
    html += '<div class="card manage-card">' +
      '<div class="manage-title"><span>🗂️ 주제 관리</span><small>바꾸면 바로 반영돼요</small></div>' +
      '<div class="manage-row"><div class="m-text"><div class="m-label">이번 주 · ' + cur + '주차</div>' +
      '<div class="m-title">' + esc(curTopic ? curTopic.title : '아직 정하지 않았어요') + '</div></div>' +
      '<button type="button" class="mini-btn" data-action="change-topic" data-target="current">바꾸기</button></div>' +
      '<div class="manage-row"><div class="m-text"><div class="m-label">다음 주 · ' + nextW + '주차</div>' +
      '<div class="m-title">' + esc(nextTopic ? nextTopic.title : '아직 정하지 않았어요') + '</div></div>' +
      '<button type="button" class="mini-btn" data-action="change-topic" data-target="next">바꾸기</button></div>' +
      '<div class="manage-foot">' +
      '<div class="week-step"><button type="button" data-action="week-prev" aria-label="이전 주차"' + (cur <= 1 ? ' disabled' : '') + '>◀</button>' +
      '<span>이번 주차 <b>' + cur + '주차</b></span>' +
      '<button type="button" data-action="week-next" aria-label="다음 주차"' + (cur >= maxWeekNo() ? ' disabled' : '') + '>▶</button></div>' +
      '<button type="button" class="mini-btn add" data-action="add-topic">＋ 새 주제 추가</button>' +
      '</div></div>';

    /* 🎁 선물 문구 3단 — 미션 탭에 그대로 반영 (이 기기 저장 · 서버 스키마 무변경) */
    var giftNew20 = String(giftRaw.gift20 || '');
    var giftNew52 = String(giftRaw.gift52 || '');
    var giftNew150 = String(giftRaw.gift150 || '');
    html += '<div class="card gift-set" id="giftSetCard">' +
      '<div class="manage-title"><span>🎁 선물 문구 설정</span><small>미션 탭에 그대로 보여요</small></div>' +
      '<div class="gift-fields">' +
      '<div class="field"><label for="gift20Input">20주 연속 선물</label>' +
      '<input id="gift20Input" type="text" maxlength="40" placeholder="20주 연속 선물" value="' + esc(giftNew20) + '"></div>' +
      '<div class="field"><label for="gift52Input">50주 연속 선물</label>' +
      '<input id="gift52Input" type="text" maxlength="40" placeholder="50주 연속 선물" value="' + esc(giftNew52) + '"></div>' +
      '<div class="field wide"><label for="gift150Input">150점 돌파 특급 선물 👑</label>' +
      '<input id="gift150Input" type="text" maxlength="40" placeholder="150점 돌파 특급 선물" value="' + esc(giftNew150) + '"></div>' +
      '</div>' +
      '<div class="btn-row-2"><button type="button" class="btn-sm fill" id="saveGiftsBtn" data-action="save-gifts">선물 문구 저장</button></div>' +
      '<p class="hint-text">비워 두고 저장하면 기본 문구(20주 연속 선물 · 50주 연속 선물 · 150점 돌파 특급 선물)로 돌아가요.</p>' +
      '</div>';
    /* ✨ 히든 미션 미리보기 — 엄빠 모드에서만 정확한 조건·단계·달성 횟수 표시 */
    var hmSt = missionStats();
    html += '<div class="card hidden-preview" id="parentHiddenPreview">' +
      '<div class="manage-title"><span>✨ 히든 미션 3종 미리보기</span><small>태호 모드엔 달성 전까지 🔒로 보여요</small></div>' +
      hiddenMissionCardsHtml(hmSt, true, 'pv') +
      '</div>';
    /* 📖 점수 · 히든 미션 안내 — 엄빠 모드(#mailboxMain) 전용. 태호 모드·미션 탭에는 절대 노출하지 않는다 */
    var gdLineChip = hmSt.line.masterCleared
      ? ('👑 15줄 마스터 · 달성 ' + hmSt.line.count + '주 · +' + hmSt.line.bonus + '점')
      : ('현재 ' + hmSt.line.target + '줄 도전 중 · 연속 ' + hmSt.line.streak + '/' + LINE_LEVEL_STREAK + '주 · 달성 ' + hmSt.line.count + '주 · +' + hmSt.line.bonus + '점');
    html += '<div class="card guide-card" id="parentScoreGuide">' +
      '<div class="manage-title"><span>📖 점수 · 히든 미션 안내</span><small>엄빠만 보여요</small></div>' +
      '<div class="gd-base">' +
      '<div><b>기본 점수</b> · 제출 1주 = <b>+2점</b> (50주 = 100점 만점 · 체험판 제외)</div>' +
      '<div><b>3단 선물 기준</b> · 20주 연속 (40점) · 50주 연속 (100점) · 150점 돌파 (기본+히든 총점)</div>' +
      '</div>' +
      '<div class="gd-item" id="gdLine"><h4>① 줄 수 돌파 레벨업 <span class="gd-chip" id="gdLineChip">' + esc(gdLineChip) + '</span></h4><ul>' +
      '<li>힌트 해금: <b>8줄 이상</b> 제출</li>' +
      '<li>추가 점수: 현재 목표 줄 수(<b>10→11→12→13→14→15줄</b>) 이상 제출 시 <b>+1점</b></li>' +
      '<li>3주 연속 달성: 그 주 추가 <b>+1점</b>(총 <b>+2점</b>) 지급 후 다음 줄 수로 레벨업</li>' +
      '<li>15줄 3주 연속 마스터 이후: 15줄 이상 작성 시 매주 계속 <b>+1점</b> 유지</li>' +
      '</ul></div>' +
      '<div class="gd-item" id="gdEarly"><h4>② 얼리버드 작가 <span class="gd-chip" id="gdEarlyChip">달성 ' + hmSt.early.count + '주 · +' + hmSt.early.bonus + '점</span></h4><ul>' +
      '<li>힌트 해금: <b>수~목요일</b> 제출</li>' +
      '<li>추가 점수: <b>월·화요일</b> 제출 시 <b>+1점</b></li>' +
      '</ul></div>' +
      '<div class="gd-item" id="gdArt"><h4>③ 꼬마 화가 <span class="gd-chip" id="gdArtChip">달성 ' + hmSt.art.count + '주 · +' + hmSt.art.bonus + '점</span></h4><ul>' +
      '<li>힌트 해금: 누적 <b>3편 이상</b> 제출</li>' +
      '<li>추가 점수: <b>그림/사진 첨부</b> 제출 시 <b>+1점</b></li>' +
      '</ul></div>' +
      '</div>';

    /* v9: 🎰 뽑기 당첨 내역 · 보상함 관리 (엄빠 모드 전용) */
    html += parentRaffleHtml();

    var replied = repliedEntries();
    if (replied.length) {
      html += '<div class="sec-label">답장 보낸 글 ' + replied.length + '편</div><div class="replied-list">';
      replied.forEach(function (e) {
        html += '<button type="button" class="mini-entry" data-action="open-entry" data-id="' + esc(e.id) + '">' +
          '<span><span class="me-t">' + esc(weekLabel(e) + ' · ' + e.topic_title) + '</span>' +
          '<span class="me-s">💌 ' + esc(e.replied_by || '엄빠') + ' · ' + esc(fmtDate(e.replied_at)) + '</span></span>' +
          '<span class="chev">›</span></button>';
      });
      html += '</div>';
    }
    html += '</div>';
    mailboxHtml = html;
  }

  /* ── 시트(모달) ── */
  function openSheet(sheet) {
    ui.sheet = sheet;
    renderSheet();
    $('#sheetBackdrop').classList.remove('hidden');
    document.body.classList.add('sheet-open');
  }
  function closeSheet() {
    ui.sheet = null;
    $('#sheetBackdrop').classList.add('hidden');
    document.body.classList.remove('sheet-open');
    $('#sheet').innerHTML = '';
  }
  function renderSheet() {
    var s = ui.sheet; if (!s) return;
    var el = $('#sheet');
    if (s.type === 'topic') el.innerHTML = topicSheetHtml(s);
    else if (s.type === 'settings') el.innerHTML = settingsSheetHtml();
    else if (s.type === 'entry') el.innerHTML = entryDetailHtml(s.id);
    else if (s.type === 'avatar') el.innerHTML = avatarSheetHtml();
    else if (s.type === 'confirmSend') el.innerHTML = confirmSendSheetHtml();
  }
  function sheetHead(title) {
    return '<div class="sheet-head"><div class="sheet-title">' + esc(title) + '</div>' +
      '<button type="button" class="sheet-close" data-action="close-sheet" aria-label="닫기">✕</button></div>';
  }

  function topicSheetHtml(s) {
    var isAdd = s.mode === 'add';
    var slot = s.slot;
    var html = sheetHead(isAdd ? '＋ 새 주제 추가' : (slot + '주차 주제 바꾸기'));
    if (!isAdd) {
      html += '<div class="sheet-sub">주제를 고르면 <b>' + slot + '주차</b> 주제가 바로 바뀌어요. 다른 주차 주제를 고르면 두 주차가 서로 바뀌어요.</div>';
      html += '<div class="topic-bank">';
      state.topics.forEach(function (t) {
        var isNow = t.week_no === slot;
        html += '<button type="button" class="bank-row' + (isNow ? ' now' : '') + '" data-action="pick-topic" data-week="' + t.week_no + '">' +
          '<span class="bank-badge">' + t.week_no + '주차</span>' +
          '<span class="bank-title">' + esc(t.title) + '</span>' +
          (isNow ? '<span class="bank-now">지금 주제</span>' : '') + '</button>';
      });
      html += '</div><div class="sheet-divider">직접 쓰기</div>';
    } else {
      html += '<div class="sheet-sub">새 주제는 맨 뒤 주차(<b>' + slot + '주차</b>)로 추가되고, 이번 주·다음 주 주제로 언제든 고를 수 있어요.</div>';
    }
    var defaults = ['왜 그렇게 생각했어?', '만약 ~라면?', '내가 바꿔 보고 싶은 점'];
    html += '<div class="field"><label for="topicTitleInput">주제 제목 *</label>' +
      '<input id="topicTitleInput" type="text" maxlength="60" placeholder="예) 우리 가족 사용 설명서" value="' + esc(s.title || '') + '"></div>' +
      '<div class="field"><label for="topicSubInput">짧은 안내</label>' +
      '<input id="topicSubInput" type="text" maxlength="90" placeholder="한 문장으로 아이가 쓰고 싶어지게!" value="' + esc(s.subtitle || '') + '"></div>' +
      '<div class="hint-fields">' +
      '<div class="field"><label for="topicHint1">생각 힌트 1</label><input id="topicHint1" type="text" maxlength="40" placeholder="예) 💭 왜 그렇게 생각했어?" value="' + esc((s.hints && s.hints[0]) || '') + '"></div>' +
      '<div class="field"><label for="topicHint2">생각 힌트 2</label><input id="topicHint2" type="text" maxlength="40" placeholder="예) 🤔 만약 ~라면?" value="' + esc((s.hints && s.hints[1]) || '') + '"></div>' +
      '<div class="field"><label for="topicHint3">생각 힌트 3</label><input id="topicHint3" type="text" maxlength="40" placeholder="예) ✨ 내가 바꿔 보고 싶은 점" value="' + esc((s.hints && s.hints[2]) || '') + '"></div>' +
      '</div>' +
      '<p class="sheet-err hidden" id="topicError"></p>' +
      '<button type="button" class="btn-block" data-action="apply-custom-topic" style="margin-top:4px">' + (isAdd ? '새 주제 추가하기' : (slot + '주차에 이 주제 적용하기')) + '</button>';
    return html;
  }

  function settingsSheetHtml() {
    var url = gasUrl || '';
    var connected = isSync();
    var statusCls = connected ? (online ? 'on' : 'err') : 'off';
    var statusTxt = connected ? (online ? '🟢 연결됨 · 실시간 동기화' : '🔴 연결됨 · 지금 통신 안 됨') : '🟡 로컬 데모 모드';
    var html = sheetHead('설정 · 연결');
    html += '<div class="settings-sec">' +
      '<h3>연결 설정 <span class="status-chip ' + statusCls + '" id="connStatusChip">' + statusTxt + '</span></h3>' +
      '<div class="field"><label for="gasUrlInput">Apps Script 웹앱 URL</label>' +
      '<input id="gasUrlInput" type="url" inputmode="url" autocomplete="off" placeholder="https://script.google.com/macros/s/.../exec" value="' + esc(url) + '"></div>' +
      '<p class="hint-text">주소를 넣으면 <b>엄마·아빠·태호 3명 폰이 실시간으로</b> 같은 노트를 봐요. 비워 두면 이 폰에만 저장되는 로컬 데모 모드로 동작해요.</p>' +
      '<p class="sheet-err hidden" id="gasError"></p>' +
      '<div class="btn-row-2"><button type="button" class="btn-sm fill" data-action="save-gas" id="saveGasBtn">연결 저장</button>' +
      (connected ? '<button type="button" class="btn-sm warn" data-action="clear-gas">연결 해제</button>' : '') + '</div>' +
      (connected ? '<div class="btn-row-2"><button type="button" class="btn-sm" data-action="sync-now">지금 동기화</button></div>' : '') +
      '</div>';

    html += '<div class="settings-sec">' +
      '<h3>PIN 변경 <span class="status-chip off">엄빠의 우체통 잠금</span></h3>' +
      '<div class="field"><label for="newPinInput">새 PIN (숫자 4자리)</label><input id="newPinInput" type="password" inputmode="numeric" maxlength="4" pattern="[0-9]*" autocomplete="new-password" placeholder="새 PIN 4자리"></div>' +
      '<div class="field"><label for="newPin2Input">새 PIN 한 번 더</label><input id="newPin2Input" type="password" inputmode="numeric" maxlength="4" pattern="[0-9]*" autocomplete="new-password" placeholder="한 번 더 입력"></div>' +
      '<p class="sheet-err hidden" id="pinChangeError"></p>' +
      '<div class="btn-row-2"><button type="button" class="btn-sm fill" data-action="change-pin">PIN 변경</button></div>' +
      '</div>';

    html += '<div class="settings-sec">' +
      '<h3>공유 · 홈 화면 추가</h3>' +
      '<p class="hint-text"><b>① 공유 링크</b>를 복사해서 엄마·아빠·태호 폰에 각각 보내 주세요.<br>' +
      '<b>② 폰 브라우저 메뉴</b>에서 <b>홈 화면에 추가</b>를 누르면 앱처럼 전체 화면으로 열려요.<br>' +
      '· 크롬: 오른쪽 위 ⋮ → 홈 화면에 추가<br>· 사파리: 공유 버튼 → 홈 화면에 추가</p>' +
      '<div class="btn-row-2"><button type="button" class="btn-sm" data-action="copy-link">🔗 공유 링크 복사</button>' +
      (deferredInstall ? '<button type="button" class="btn-sm fill" data-action="install-app">📲 앱으로 설치</button>' : '') + '</div>' +
      '</div>';

    html += '<div class="settings-sec"><h3>태호 프로필 사진</h3>' +
      '<p class="hint-text">태호 계정의 동그란 사진은 이 폰에서 바꿀 수 있어요. (태호 화면 오른쪽 위 <b>태호 모드</b>를 눌러도 바뀌어요.)</p>' +
      '<div class="btn-row-2"><button type="button" class="btn-sm" data-action="open-avatar">프로필 사진 바꾸기</button></div></div>';

    html += '<div class="settings-sec" id="gatePinSec">' +
      '<h3>가족 접속 비밀번호 <span class="status-chip off" id="gatePinChip">현재 ' + esc(gatePin()) + (gatePin() === GATE_PIN_DEFAULT ? ' (기본)' : '') + '</span></h3>' +
      '<div class="field"><label for="gatePinNew">새 접속 비밀번호 (4자리 · 비우면 기본 0128)</label>' +
      '<input id="gatePinNew" type="password" inputmode="numeric" maxlength="4" pattern="[0-9]*" autocomplete="new-password" placeholder="새 4자리 (비우면 0128)"></div>' +
      '<p class="sheet-err hidden" id="gatePinError"></p>' +
      '<div class="btn-row-2"><button type="button" class="btn-sm fill" data-action="change-gate-pin">접속 비밀번호 저장</button></div>' +
      '<p class="hint-text">앱을 처음 열 때 묻는 가족 공용 비밀번호예요. 엄빠 모드 PIN과는 따로 동작하고, 이 기기에만 저장돼요.</p>' +
      '</div>';

    html += '<p class="hint-text" style="text-align:center;margin-top:4px">생각 우체통 · v1.0 · PWA</p>';
    return html;
  }

  function avatarSheetHtml() {
    var src = state.config.avatar_url || AVATAR_DEFAULT;
    return sheetHead('태호 프로필 사진') +
      '<div style="display:flex;flex-direction:column;align-items:center;gap:10px;padding:4px 0 8px">' +
      '<img src="' + esc(src) + '" alt="태호 프로필 사진 미리보기" style="width:112px;height:112px;border-radius:50%;object-fit:cover;border:3px solid #FFD09B;background:#FFEBD4">' +
      '<p class="sheet-sub" style="text-align:center;margin:0">헤더의 동그란 아바타에 사각형 얼굴 중심으로 잘라 저장돼요.</p></div>' +
      '<div class="btn-row-2" style="flex-direction:column">' +
      '<button type="button" class="btn-block orange" data-action="pick-avatar">🖼️ 내 폰에서 사진 고르기</button>' +
      '<button type="button" class="btn-block plain" data-action="reset-avatar">기본 캐릭터로 되돌리기</button></div>';
  }

  function entryDetailHtml(id) {
    var e = getEntry(id); if (!e) return sheetHead('생각노트') + '<p class="sheet-sub">글을 찾을 수 없어요.</p>';
    var html = sheetHead(weekLabel(e) + ' 생각노트');
    html += '<div class="e-top" style="margin-bottom:8px"><span class="e-wk ' + (e.status === 'replied' ? 'done' : 'wait') + '">' + esc(weekLabel(e) + ' · ' + statusText(e)) + '</span>' +
      '<span class="e-date">' + esc(fmtDate(e.sent_at)) + '</span></div>' +
      '<div class="e-title" style="font-size:17px;margin-bottom:4px">' + esc(e.topic_title) + '</div>';
    if (e.topic_hints && e.topic_hints.length) html += '<div class="sheet-sub">' + esc(e.topic_hints.join(' · ')) + '</div>';
    html += '<div class="detail-body">' + esc(e.body) + '</div>';
    if (e.image_data_or_url) html += '<div class="detail-img"><img src="' + esc(e.image_data_or_url) + '" alt="태호가 첨부한 그림·사진"></div>';
    html += '<div class="detail-meta">✍️ ' + e.char_count + '자 · ' + paragraphCount(e.body) + '문단 · ' + esc(fmtDate(e.sent_at)) + '</div>';
    if (e.final_reply) {
      html += '<div class="detail-reply"><div class="dr-head">💌 ' + esc(e.replied_by || '엄빠') + '의 답장 · ' + esc(fmtDate(e.replied_at)) + '</div>' +
        '<div class="dr-text">' + esc(e.final_reply) + '</div></div>';
    }
    html += '<div style="height:14px"></div><button type="button" class="btn-block plain" data-action="close-sheet">닫기</button>';
    return html;
  }

  function confirmSendSheetHtml() {
    var st = bodyStats();
    return sheetHead('잠깐! 아직 5줄이 안 됐어요') +
      '<div class="sheet-sub">지금 ' + st.chars + '자 · ' + st.sents + '문장이에요. 조금만 더 쓰면 5줄을 채울 수 있어요!<br>그래도 지금 보낼까요?</div>' +
      '<div class="btn-row-2" style="flex-direction:column">' +
      '<button type="button" class="btn-block orange" data-action="submit-force">그대로 보내기 🚀</button>' +
      '<button type="button" class="btn-block plain" data-action="close-sheet">조금 더 쓰기 ✍️</button></div>';
  }

  /* ── 책자 인쇄 뷰 ── */
  function renderPrintView() {
    var list = archiveEntries().slice().sort(function (a, b) {
      return (a.week_no - b.week_no) || ((parseDate(a.sent_at) || 0) - (parseDate(b.sent_at) || 0));
    });
    var today = new Date();
    var html = '<div class="print-toolbar">' +
      '<button type="button" data-action="close-print">← 닫기</button>' +
      '<button type="button" class="primary" data-action="do-print">🖨️ 인쇄 · PDF로 저장</button></div>';
    html += '<div class="booklet">';
    html += '<section class="book-cover"><div class="bc-ico">✏️</div><h1>생각 우체통</h1>' +
      '<div class="bc-sub">엄태호 · ' + esc(state.config.year_label || '2027') + ' 생각글쓰기 책자</div>' +
      '<div class="bc-meta">총 ' + list.length + '편 · ' + today.getFullYear() + '.' + pad2(today.getMonth() + 1) + '.' + pad2(today.getDate()) + ' 저장</div></section>';
    if (!list.length) {
      html += '<section class="book-page"><h2>아직 담을 글이 없어요</h2><div class="bp-body"><p>이번 주 주제로 첫 생각글을 써서 보내면 이 책자에 차곡차곡 실려요.</p></div></section>';
    }
    list.forEach(function (e) {
      var paras = String(e.body).split(/\n+/).map(function (p) { return p.trim(); }).filter(Boolean);
      html += '<section class="book-page">' +
        '<div class="bp-top"><span class="bp-week">' + esc(weekLabel(e)) + '</span><span class="bp-date">' + esc(fmtDate(e.sent_at)) + '</span></div>' +
        '<h2>' + esc(e.topic_title) + '</h2>' +
        '<div class="bp-body">' + paras.map(function (p) { return '<p>' + esc(p) + '</p>'; }).join('') + '</div>' +
        (e.image_data_or_url ? '<div class="bp-img"><img src="' + esc(e.image_data_or_url) + '" alt="태호 그림·사진"></div>' : '') +
        (e.final_reply ? '<div class="bp-reply"><div class="bpr-head">💌 ' + esc(e.replied_by || '엄빠') + '의 답장</div><div class="bpr-text">' + esc(e.final_reply) + '</div></div>' : '') +
        '</section>';
    });
    html += '</div>';
    $('#printView').innerHTML = html;
  }
  function openPrint() {
    renderPrintView();
    $('#printView').classList.remove('hidden');
    document.body.classList.add('printing');
    window.scrollTo(0, 0);
  }
  function closePrint() {
    document.body.classList.remove('printing');
    $('#printView').classList.add('hidden');
    $('#printView').innerHTML = '';
  }

  /* ────────────────────────── 7. 동작(액션) ────────────────────────── */
  function switchTab(tab) {
    ui.tab = tab;
    if (tab === 'mailbox' && ui.unlocked) { /* 상태 유지 */ }
    renderAll();
    window.scrollTo(0, 0);
    if (tab === 'mailbox') {
      if (!ui.unlocked) {
        var pi = $('#pinInput'); if (pi) setTimeout(function () { try { pi.focus({ preventScroll: true }); } catch (e) {} }, 60);
      } else {
        ensureSelectedPending(false);
        renderMailbox();
      }
    }
    if (tab === 'archive' || tab === 'replies' || tab === 'mission') { if (isSync()) syncNow({ silent: true }); }
  }

  /* 태호 글 보내기 */
  function submitEntry(force) {
    if (speechListening) stopSpeech(true);
    var bodyInput = $('#bodyInput');
    var body = bodyInput.value.trim();
    if (!body) { toast('먼저 오늘 생각을 써 줘! ✍️'); bodyInput.focus(); return; }
    var st = bodyStats();
    if (!st.reached && !force) { openSheet({ type: 'confirmSend' }); return; }
    if (ui.busy) return;
    ui.busy = true;
    var cur = curWeek();
    var topic = getTopic(cur) || { title: '이번 주 자유 주제', subtitle: '', hints_json: [] };
    var hadWeek = weekHasEntry(cur);
    var beforeStats = missionStats();
    var entry = {
      id: 'w' + cur, week_no: cur, year_label: String(state.config.year_label || '2027'),
      topic_title: topic.title, topic_hints: hintsOf(topic), body: body,
      image_data_or_url: ui.pendingAttachment || '', char_count: countChars(body),
      sent_at: new Date().toISOString(), status: 'submitted',
      draft_reply: '', final_reply: '', replied_by: '', replied_at: '', kid_read: false
    };
    var idx = -1;
    for (var i = 0; i < state.entries.length; i++) if (state.entries[i].id === entry.id) idx = i;
    if (idx >= 0) state.entries[idx] = entry; else state.entries.push(entry);
    saveLocal();
    clearDraftLocal(cur);
    bodyInput.value = '';
    ui.pendingAttachment = null;
    renderAttachment();
    updateMeter();
    closeSheet();
    ui.busy = false;
    renderAll();
    /* 제출 직후 새로 달성한 히든 미션(레벨업·힌트 발견·얼리버드·꼬마 화가)을 기분 좋은 토스트로 알림 */
    var hiddenMsg = hiddenToastText(beforeStats, missionStats());
    toast(hiddenMsg || '🚀 엄빠 우체통에 쏙! 보냈어요');
    if (!hadWeek) scheduleRaffleToast();
    switchTab('archive');
    if (isSync()) postAction({ action: 'submit', entry: entry });
  }

  /* ── v8: 🎤 말로 쓰기 (Web Speech API · ko-KR · continuous · interimResults) ──
     말한 내용을 기존 글 뒤에 이어 붙이고, 글자 수·목표 게이지·임시 저장을 바로 갱신한다. */
  function speechSR() { return window.SpeechRecognition || window.webkitSpeechRecognition || null; }
  function joinSpeech(base, spoken) {
    base = String(base == null ? '' : base);
    spoken = String(spoken == null ? '' : spoken);
    if (!spoken) return base;
    if (!base) return spoken;
    return /\s$/.test(base) ? base + spoken : base + ' ' + spoken;
  }
  function updateSpeechBtn() {
    var btn = $('#micBtn');
    if (!btn) return;
    btn.classList.toggle('on', speechListening);
    btn.setAttribute('aria-pressed', speechListening ? 'true' : 'false');
    btn.textContent = speechListening ? '⏹ 멈춤' : '🎤 말로 쓰기';
    var ta = $('#bodyInput'); if (ta) ta.classList.toggle('listening', speechListening);
  }
  function stopSpeech(silent) {
    var rec = speechRec; speechRec = null;
    var was = speechListening;
    speechListening = false;
    if (rec) { try { rec.stop(); } catch (e) {} }
    updateSpeechBtn();
    if (was && !silent) toast('말로 쓰기를 멈췄어요 ✍️');
  }
  function startSpeech() {
    var SR = speechSR();
    if (!SR) { toast('이 브라우저는 말로 쓰기를 지원하지 않아요. 크롬에서 써 보거나 직접 써 주세요 ✍️'); return; }
    var inp = $('#bodyInput');
    var rec;
    try { rec = new SR(); } catch (e) { toast('말로 쓰기를 시작하지 못했어요. 잠시 뒤 다시 해 주세요.'); return; }
    speechBase = inp ? String(inp.value || '') : '';
    rec.lang = 'ko-KR';
    rec.continuous = true;
    rec.interimResults = true;
    rec.onstart = function () { speechListening = true; updateSpeechBtn(); };
    rec.onresult = function (ev) {
      var res = (ev && ev.results) || [];
      var finalTxt = '', interimTxt = '';
      for (var i = 0; i < res.length; i++) {
        var r = res[i];
        var tr = String((r && r[0] && r[0].transcript) || '');
        if (r && r.isFinal) finalTxt += tr; else interimTxt += tr;
      }
      var spoken = (finalTxt && interimTxt) ? joinSpeech(finalTxt, interimTxt) : (finalTxt + interimTxt);
      if (!spoken) return;
      var ta = $('#bodyInput');
      if (!ta) return;
      ta.value = joinSpeech(speechBase, spoken);
      updateMeter();
      saveDraftLocal();
    };
    rec.onerror = function (ev) {
      var code = String((ev && ev.error) || '');
      if (code === 'aborted') return;
      if (code === 'not-allowed' || code === 'service-not-allowed') {
        stopSpeech(true);
        toast('마이크를 쓸 수 없어요. 주소창의 마이크 허용을 켜 주세요 🎤');
      } else if (code === 'audio-capture') {
        stopSpeech(true);
        toast('마이크를 찾지 못했어요. 마이크가 연결돼 있는지 확인해 주세요 🎤');
      } else if (code === 'network') {
        stopSpeech(true);
        toast('음성 인식 서버에 연결이 안 돼요. 인터넷을 확인해 주세요 🌐');
      } else if (code === 'no-speech') {
        toast('잘 안 들렸어요. 다시 말해 볼까요? 🎤');
      }
    };
    rec.onend = function () {
      if (speechRec === rec) speechRec = null;
      if (speechListening) { speechListening = false; updateSpeechBtn(); }
    };
    speechRec = rec;
    try {
      rec.start();
      speechListening = true;
      updateSpeechBtn();
      toast('🎤 말해 보세요! 다 쓰면 ⏹ 멈춤을 눌러요');
    } catch (e) {
      speechRec = null; speechListening = false; updateSpeechBtn();
      toast('말로 쓰기를 시작하지 못했어요. 잠시 뒤 다시 해 주세요.');
    }
  }
  function toggleSpeech() { if (speechListening) stopSpeech(false); else startSpeech(); }

  /* ── v8: 🔥 일요일 저녁 미제출 리마인드 (Asia/Seoul · 토~일 · 이번 주 미제출일 때만) ── */
  var REMINDER_TEXT_PREFIX = '🔥 이번 주 도장 마감 얼마 안 남았어요! 오늘 글 쓰면 연속 ';
  function seoulNow() { return new Date(Date.now() + 9 * 3600 * 1000); }
  function weekHasEntry(w) {
    return archiveEntries().some(function (e) { return !isTrial(e) && Number(e.week_no) === Number(w); });
  }
  function reminderInfo(nowMs) {
    var now = (typeof nowMs === 'number') ? new Date(nowMs + 9 * 3600 * 1000) : seoulNow();
    var dow = now.getUTCDay();                 // 0=일 · 6=토 (Asia/Seoul 기준)
    var cur = curWeek();
    var done = weekHasEntry(cur);
    var streak = 0;
    for (var w = cur - 1; w >= 1; w--) { if (!weekHasEntry(w)) break; streak++; }
    var nextStreak = streak + 1;
    var weekend = (dow === 0 || dow === 6);
    return {
      show: weekend && !done, dow: dow, isSunday: dow === 0, currentWeek: cur, submitted: done, nextStreak: nextStreak,
      text: REMINDER_TEXT_PREFIX + nextStreak + '주 달성!'
    };
  }
  function renderWeekReminder() {
    var el = $('#weekReminder');
    if (!el) return;
    var info = reminderInfo();
    el.textContent = info.text;
    el.classList.toggle('hidden', !info.show);
  }

  /* 그림·사진 리사이즈 */
  function resizeImageFile(file, maxDim, quality) {
    return new Promise(function (resolve, reject) {
      if (!file) { reject(new Error('NO_FILE')); return; }
      var reader = new FileReader();
      reader.onerror = function () { reject(new Error('READ_FAIL')); };
      reader.onload = function () {
        var img = new Image();
        img.onerror = function () { reject(new Error('IMG_FAIL')); };
        img.onload = function () {
          var w = img.naturalWidth || img.width, h = img.naturalHeight || img.height;
          if (!w || !h) { reject(new Error('IMG_FAIL')); return; }
          var scale = Math.min(1, maxDim / Math.max(w, h));
          var cw = Math.max(1, Math.round(w * scale)), ch = Math.max(1, Math.round(h * scale));
          var c = document.createElement('canvas'); c.width = cw; c.height = ch;
          var ctx = c.getContext('2d');
          ctx.fillStyle = '#FFFFFF'; ctx.fillRect(0, 0, cw, ch);
          ctx.drawImage(img, 0, 0, cw, ch);
          try { resolve(c.toDataURL('image/jpeg', quality)); } catch (e) { reject(e); }
        };
        img.src = reader.result;
      };
      reader.readAsDataURL(file);
    });
  }
  function onImagePicked(e) {
    var file = e.target.files && e.target.files[0];
    e.target.value = '';
    if (!file) return;
    resizeImageFile(file, PAGE_SIZE_MAX, 0.82).then(function (dataUrl) {
      ui.pendingAttachment = dataUrl;
      renderAttachment();
      saveDraftLocal();
      toast('그림/사진을 붙였어요! 🖼️');
    }).catch(function () { toast('사진을 불러오지 못했어요. 다른 사진으로 해 주세요.'); });
  }

  /* 프로필 사진 */
  function onAvatarPicked(e) {
    var file = e.target.files && e.target.files[0];
    e.target.value = '';
    if (!file) return;
    resizeImageFile(file, 360, 0.86).then(function (dataUrl) {
      opUpdateConfig('avatar_url', dataUrl);
      closeSheet();
      toast('프로필 사진을 바꿨어요!');
    }).catch(function () { toast('사진을 불러오지 못했어요.'); });
  }
  function resetAvatar() {
    opUpdateConfig('avatar_url', '');
    closeSheet();
    toast('기본 캐릭터로 되돌렸어요');
  }

  function opUpdateConfig(key, value) {
    state.config[key] = String(value == null ? '' : value);
    saveLocal();
    renderAll();
    if (isSync()) postAction({ action: 'updateConfig', key: key, value: value });
  }

  /* PIN 잠금 해제 */
  function tryUnlock() {
    var input = $('#pinInput'), err = $('#pinError'), form = $('#pinForm');
    if (!input) return;
    var val = String(input.value || '').replace(/\D/g, '');
    if (val.length < 4) return;
    var pin = String(state.config.pin || '1728');
    if (val === pin) {
      ui.unlocked = true;
      ui.selectedEntryId = null;
      ui.draftEntryId = null;
      ui.draftText = '';
      input.value = '';
      if (err) err.classList.add('hidden');
      ensureSelectedPending(true);
      renderAll();
      window.scrollTo(0, 0);
    } else {
      if (err) err.classList.remove('hidden');
      input.value = '';
      if (form) { form.classList.remove('shake'); void form.offsetWidth; form.classList.add('shake'); }
      input.focus();
    }
  }
  function lockMailbox() {
    ui.unlocked = false;
    ui.selectedEntryId = null;
    ui.draftEntryId = null;
    ui.draftText = '';
    var pi = $('#pinInput'); if (pi) pi.value = '';
    var err = $('#pinError'); if (err) err.classList.add('hidden');
    renderAll();
    if (ui.tab !== 'mailbox') switchTab('mailbox');
    window.scrollTo(0, 0);
  }

  /* 감상평 초안 */
  function regenDraft() {
    var entry = ui.selectedEntryId ? getEntry(ui.selectedEntryId) : null;
    if (!entry) return;
    if (ui.draftSource === 'external') ui.draftVariant = 0;
    else ui.draftVariant += 1;
    ui.draftText = generateDraft(entry, ui.draftSender, ui.draftVariant);
    ui.draftSource = 'local';
    ui.draftDirty = false;
    var ed = $('#draftEditor');
    if (ed) ed.innerHTML = draftToHtml(ui.draftText);
    var badge = $('.ai-badge'); if (badge) badge.textContent = '✨ 탱의 감상평 초안';
    toast('새 초안을 써 봤어요! 마음에 안 들면 다시 눌러도 돼요 ✨');
  }
  function pickSender(sender) {
    ui.draftSender = sender;
    $$('.sender-chip').forEach(function (b) { b.classList.toggle('on', b.getAttribute('data-sender') === sender); });
    if (ui.draftSource === 'local' && !ui.draftDirty) {
      var entry = ui.selectedEntryId ? getEntry(ui.selectedEntryId) : null;
      if (entry) {
        ui.draftText = generateDraft(entry, ui.draftSender, ui.draftVariant);
        var ed = $('#draftEditor'); if (ed) ed.innerHTML = draftToHtml(ui.draftText);
      }
    }
  }
  function sendReply() {
    var entry = ui.selectedEntryId ? getEntry(ui.selectedEntryId) : null;
    if (!entry) return;
    var ed = $('#draftEditor');
    if (ed) ui.draftText = readDraftText(ed);
    var text = String(ui.draftText || '').trim();
    if (!text) { toast('답장 내용을 먼저 써 줘! 💌'); if (ed) ed.focus(); return; }
    var now = new Date().toISOString();
    entry.status = 'replied';
    entry.final_reply = text;
    entry.replied_by = ui.draftSender || '엄빠 함께';
    entry.replied_at = now;
    entry.kid_read = false;
    ui.selectedEntryId = null;
    ui.draftEntryId = null;
    ui.draftText = '';
    ui.draftDirty = false;
    if (isSync()) saveLocal();
    renderAll();
    toast('💌 답장을 보냈어요! 태호에게 도착했어요');
    if (isSync()) postAction({ action: 'sendReply', id: entry.id, final_reply: text, replied_by: entry.replied_by, replied_at: now });
  }

  /* 주제 관리 */
  function openTopicSheet(modeType, target) {
    var cur = curWeek();
    var slot = modeType === 'add' ? (maxWeekNo() + 1) : (target === 'current' ? cur : cur + 1);
    openSheet({ type: 'topic', mode: modeType, target: target || null, slot: slot, hints: [] });
  }
  function applyTopicResult(updatedTopics, payload) {
    saveLocal();
    closeSheet();
    renderAll();
    if (isSync()) postAction(payload);
  }
  function pickTopic(pickedWeek) {
    var s = ui.sheet; if (!s || s.type !== 'topic') return;
    var slot = s.slot;
    var src = getTopic(pickedWeek);
    if (!src) return;
    if (pickedWeek === slot) { closeSheet(); return; }
    var dst = getTopic(slot);
    var payloadTopics = [];
    if (dst) {
      var a = { week_no: dst.week_no, title: src.title, subtitle: src.subtitle, hints_json: src.hints_json.slice(), active: true };
      var b = { week_no: src.week_no, title: dst.title, subtitle: dst.subtitle, hints_json: dst.hints_json.slice(), active: true };
      dst.title = a.title; dst.subtitle = a.subtitle; dst.hints_json = a.hints_json;
      src.title = b.title; src.subtitle = b.subtitle; src.hints_json = b.hints_json;
      payloadTopics = [a, b];
    } else {
      var n = { week_no: slot, title: src.title, subtitle: src.subtitle, hints_json: src.hints_json.slice(), active: true };
      state.topics.push(n);
      state.topics.sort(function (x, y) { return x.week_no - y.week_no; });
      payloadTopics = [n];
    }
    applyTopicResult(null, { action: 'setTopic', topics: payloadTopics });
    toast(slot + '주차 주제를 바꿨어요!');
  }
  function applyCustomTopic() {
    var s = ui.sheet; if (!s || s.type !== 'topic') return;
    var title = ($('#topicTitleInput').value || '').trim();
    var subtitle = ($('#topicSubInput').value || '').trim();
    var err = $('#topicError');
    if (!title) {
      if (err) { err.textContent = '주제 제목을 꼭 넣어 주세요!'; err.classList.remove('hidden'); }
      $('#topicTitleInput').focus();
      return;
    }
    var defHints = ['왜 그렇게 생각했어?', '만약 ~라면?', '내가 바꿔 보고 싶은 점'];
    var hints = [1, 2, 3].map(function (i) {
      var v = ($('#topicHint' + i).value || '').trim();
      return v || defHints[i - 1];
    });
    if (!subtitle) subtitle = '주제에 대해 자유롭게 내 생각을 적어 보자!';
    if (s.mode === 'add') {
      var week = maxWeekNo() + 1;
      var topic = { week_no: week, title: title, subtitle: subtitle, hints_json: hints, active: true };
      state.topics.push(topic);
      state.topics.sort(function (x, y) { return x.week_no - y.week_no; });
      applyTopicResult(null, { action: 'addTopic', topic: { week_no: week, title: title, subtitle: subtitle, hints_json: hints, active: true } });
      toast('새 주제를 추가했어요! (' + week + '주차)');
    } else {
      var slot = s.slot;
      var t = getTopic(slot);
      if (t) {
        t.title = title; t.subtitle = subtitle; t.hints_json = hints; t.active = true;
      } else {
        t = { week_no: slot, title: title, subtitle: subtitle, hints_json: hints, active: true };
        state.topics.push(t);
        state.topics.sort(function (x, y) { return x.week_no - y.week_no; });
      }
      applyTopicResult(null, { action: 'setTopic', topic: { week_no: slot, title: title, subtitle: subtitle, hints_json: hints, active: true } });
      toast(slot + '주차 주제를 바꿨어요!');
    }
  }
  function changeWeek(delta) {
    var cur = curWeek();
    var next = cur + delta;
    if (next < 1 || next > maxWeekNo()) return;
    state.config.current_week = String(next);
    saveLocal();
    loadDraftForCurrentWeek();
    renderAttachment();
    renderAll();
    if (isSync()) postAction({ action: 'updateConfig', key: 'current_week', value: String(next) });
    toast(next + '주차로 옮겼어요');
  }

  /* 설정 */
  function saveGasUrl() {
    var input = $('#gasUrlInput'), err = $('#gasError');
    var url = String(input.value || '').trim();
    if (err) err.classList.add('hidden');
    if (!/^https:\/\/script\.google\.com\/macros\/s\/[A-Za-z0-9_-]+\/exec(\?.*)?$/.test(url)) {
      if (err) { err.textContent = '주소가 올바르지 않아요. https://script.google.com/macros/s/…/exec 형식으로 넣어 주세요.'; err.classList.remove('hidden'); }
      return;
    }
    var btn = $('#saveGasBtn'); if (btn) { btn.disabled = true; btn.textContent = '연결 확인 중…'; }
    fetchJSON(url + (url.indexOf('?') >= 0 ? '&' : '?') + 'action=sync&t=' + Date.now(), { redirect: 'follow', cache: 'no-store' }).then(function (d) {
      if (!d || !d.ok) throw new Error('SYNC_FAIL');
      gasUrl = url;
      mode = 'sync';
      online = true;
      try { localStorage.setItem(LS.gas, url); } catch (e) {}
      applyServerSettings(d.state);
      state = normalizeState(d.state);
      saveLocal();
      ui.selectedEntryId = null; ui.draftEntryId = null; ui.draftText = '';
      closeSheet();
      renderAll();
      toast('연결됐어요! 이제 3명이 실시간으로 함께 써요 🎉');
      return true;
    }).catch(function () {
      if (btn) { btn.disabled = false; btn.textContent = '연결 저장'; }
      if (err) { err.textContent = '연결하지 못했어요. 배포가 「모든 사용자」인지, 주소가 /exec로 끝나는지 확인해 주세요.'; err.classList.remove('hidden'); }
    });
  }
  function clearGasUrl() {
    gasUrl = '';
    mode = 'local';
    try { localStorage.removeItem(LS.gas); } catch (e) {}
    var local = loadJSON(LS.state, null);
    state = local ? normalizeState(local) : localSeedState();
    saveLocal();
    ui.selectedEntryId = null; ui.draftEntryId = null; ui.draftText = '';
    closeSheet();
    renderAll();
    toast('연결을 해제했어요 (로컬 데모 모드)');
  }
  function changePin() {
    var p1 = $('#newPinInput'), p2 = $('#newPin2Input'), err = $('#pinChangeError');
    var a = String(p1.value || '').replace(/\D/g, ''), b = String(p2.value || '').replace(/\D/g, '');
    if (err) err.classList.add('hidden');
    if (!/^\d{4}$/.test(a)) { if (err) { err.textContent = '새 PIN은 숫자 4자리로 정해 주세요.'; err.classList.remove('hidden'); } return; }
    if (a !== b) { if (err) { err.textContent = '두 번 입력한 PIN이 서로 달라요.'; err.classList.remove('hidden'); } return; }
    state.config.pin = a;
    saveLocal();
    if (isSync()) postAction({ action: 'updatePin', pin: a });
    closeSheet();
    toast('PIN을 바꿨어요! 다음부터 새 PIN으로 열려요');
  }
  function copyShareLink() {
    var url = location.href.split('#')[0];
    function fallback() {
      try {
        var ta = document.createElement('textarea'); ta.value = url; ta.style.position = 'fixed'; ta.style.opacity = '0';
        document.body.appendChild(ta); ta.select(); document.execCommand('copy'); document.body.removeChild(ta); return true;
      } catch (e) { return false; }
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(url).then(function () { toast('공유 링크를 복사했어요! 🔗'); }, function () { toast(fallback() ? '공유 링크를 복사했어요! 🔗' : '복사가 안 돼요. 주소창의 링크를 길게 눌러 복사해 주세요.'); });
    } else {
      toast(fallback() ? '공유 링크를 복사했어요! 🔗' : '주소창의 링크를 길게 눌러 복사해 주세요.');
    }
  }

  /* 답장 열기 · 하트 */
  function openReply(id) {
    var e = getEntry(id); if (!e) return;
    if (!e.kid_read) {
      e.kid_read = true;
      saveLocal();
      renderReplies();
      renderMailbox();
      if (isSync()) postAction({ action: 'markRead', id: e.id });
    }
  }
  function toggleHeart(id, btn) {
    hearts[id] = !hearts[id];
    try { localStorage.setItem(LS.hearts, JSON.stringify(hearts)); } catch (e) {}
    if (btn) {
      btn.textContent = hearts[id] ? '❤️' : '🤍';
      btn.classList.remove('pop'); void btn.offsetWidth; btn.classList.add('pop');
    }
  }

  /* ────────────────────────── 8. 이벤트 ────────────────────────── */
  function handleAction(action, el, ev) {
    switch (action) {
      case 'open-avatar': openSheet({ type: 'avatar' }); break;
      case 'pick-avatar': $('#avatarInput').click(); break;
      case 'reset-avatar': resetAvatar(); break;
      case 'pick-image': $('#fileInput').click(); break;
      case 'toggle-speech': toggleSpeech(); break;
      case 'remove-image': ui.pendingAttachment = null; renderAttachment(); saveDraftLocal(); break;
      case 'submit-entry': submitEntry(false); break;
      case 'submit-force': submitEntry(true); break;
      case 'open-entry': openSheet({ type: 'entry', id: el.getAttribute('data-id') }); break;
      case 'open-print': openPrint(); break;
      case 'close-print': closePrint(); break;
      case 'do-print': window.print(); break;
      case 'open-reply': openReply(el.getAttribute('data-id')); break;
      case 'toggle-heart': if (ev) ev.stopPropagation(); toggleHeart(el.getAttribute('data-id'), el); break;
      case 'lock-mailbox': lockMailbox(); break;
      case 'open-settings': openSheet({ type: 'settings' }); break;
      case 'close-sheet': closeSheet(); break;
      case 'select-pending':
        if (ui.selectedEntryId !== el.getAttribute('data-id')) {
          ui.selectedEntryId = el.getAttribute('data-id');
          var pe = getEntry(ui.selectedEntryId); if (pe) selectEntryDraft(pe, false);
          renderMailbox();
        }
        break;
      case 'toggle-kid-text': ui.kidExpanded = !ui.kidExpanded; renderMailbox(); break;
      case 'regen-draft': regenDraft(); break;
      case 'pick-sender': pickSender(el.getAttribute('data-sender')); break;
      case 'send-reply': sendReply(); break;
      case 'change-topic': openTopicSheet('replace', el.getAttribute('data-target')); break;
      case 'add-topic': openTopicSheet('add', null); break;
      case 'pick-topic': pickTopic(Number(el.getAttribute('data-week'))); break;
      case 'apply-custom-topic': applyCustomTopic(); break;
      case 'week-prev': changeWeek(-1); break;
      case 'week-next': changeWeek(1); break;
      case 'save-gas': saveGasUrl(); break;
      case 'clear-gas': clearGasUrl(); break;
      case 'sync-now':
        syncNow({}).then(function (ok) { toast(ok ? '동기화했어요! 🔄' : '지금은 연결이 안 돼요. 잠시 뒤 다시 시도해 주세요.'); if (ui.sheet && ui.sheet.type === 'settings') renderSheet(); });
        break;
      case 'change-pin': changePin(); break;
      case 'change-gate-pin': changeGatePin(); break;
      case 'save-gifts': saveGiftMessages(); break;
      case 'mission-half': ui.missionHalf = el.getAttribute('data-half') === 'second' ? 'second' : 'first'; renderMission(); break;
      case 'mission-week': missionOpenWeek(Number(el.getAttribute('data-week'))); break;
      case 'raffle-pick': pickRaffle(Number(el.getAttribute('data-tile'))); break;
      case 'raffle-use': useRaffleReward(el.getAttribute('data-id')); break;
      case 'copy-link': copyShareLink(); break;
      case 'install-app': if (deferredInstall) { deferredInstall.prompt(); deferredInstall = null; } break;
      default: break;
    }
  }

  function bindEvents() {
    document.addEventListener('click', function (ev) {
      var tabBtn = ev.target.closest ? ev.target.closest('[data-tab]') : null;
      if (tabBtn) { switchTab(tabBtn.getAttribute('data-tab')); return; }
      var actEl = ev.target.closest ? ev.target.closest('[data-action]') : null;
      if (actEl) {
        ev.preventDefault();
        handleAction(actEl.getAttribute('data-action'), actEl, ev);
        return;
      }
      if (ev.target && ev.target.id === 'sheetBackdrop') closeSheet();
    });

    document.addEventListener('input', function (ev) {
      var t = ev.target;
      if (!t) return;
      if (t.id === 'bodyInput') {
        updateMeter();
        saveDraftLocal();
      } else if (t.id === 'draftEditor') {
        ui.draftText = readDraftText(t);
        ui.draftDirty = true;
      } else if (t.id === 'pinInput') {
        var v = String(t.value || '').replace(/\D/g, '').slice(0, 4);
        if (v !== t.value) t.value = v;
        if (v.length === 4) tryUnlock();
      } else if (t.id === 'gateInput') {
        var gv = String(t.value || '').replace(/\D/g, '').slice(0, 4);
        if (gv !== t.value) t.value = gv;
        if (gv.length === 4) tryGate();
      } else if (t.id === 'gatePinNew') {
        var gpv = String(t.value || '').replace(/\D/g, '').slice(0, 4);
        if (gpv !== t.value) t.value = gpv;
      } else if (t.id === 'newPinInput' || t.id === 'newPin2Input') {
        var nv = String(t.value || '').replace(/\D/g, '').slice(0, 4);
        if (nv !== t.value) t.value = nv;
      }
    });

    var pinForm = $('#pinForm');
    if (pinForm) pinForm.addEventListener('submit', function (ev) { ev.preventDefault(); tryUnlock(); });
    var gateForm = $('#gateForm');
    if (gateForm) gateForm.addEventListener('submit', function (ev) { ev.preventDefault(); tryGate(); });

    var fi = $('#fileInput'); if (fi) fi.addEventListener('change', onImagePicked);
    var ai = $('#avatarInput'); if (ai) ai.addEventListener('change', onAvatarPicked);

    document.addEventListener('keydown', function (ev) {
      if (ev.key === 'Escape') { if (ui.sheet) closeSheet(); }
    });

    window.addEventListener('beforeinstallprompt', function (ev) { ev.preventDefault(); deferredInstall = ev; });

    document.addEventListener('visibilitychange', function () {
      if (document.visibilityState === 'visible' && isSync()) syncNow({ silent: true });
    });
    window.addEventListener('focus', function () { if (isSync()) syncNow({ silent: true }); });
  }

  /* ────────────────────────── 9. 시작 ────────────────────────── */
  function boot() {
    hearts = loadJSON(LS.hearts, {}) || {};
    queue = loadJSON(LS.queue, []) || [];
    var savedUrl = '';
    try { savedUrl = localStorage.getItem(LS.gas) || ''; } catch (e) {}
    if (savedUrl) {
      gasUrl = savedUrl;
      mode = 'sync';
      var cached = loadJSON(LS.cache, null);
      state = cached ? normalizeState(cached) : emptyState();
    } else {
      mode = 'local';
      var local = loadJSON(LS.state, null);
      state = local ? normalizeState(local) : localSeedState();
      saveLocal();
    }
    bindEvents();
    loadDraftForCurrentWeek();
    if (!isGateAuthed()) {
      /* 가족 최초 접속 잠금 — 비밀번호를 맞히기 전에는 본문을 그리지 않는다 */
      setGateLocked(true);
      var gi = $('#gateInput'); if (gi) setTimeout(function () { try { gi.focus({ preventScroll: true }); } catch (e) {} }, 80);
    } else {
      setGateLocked(false);
      renderAll();
    }
    if (isSync()) {
      syncNow({ silent: true });
      setInterval(function () {
        if (document.visibilityState === 'visible' && !ui.sheet && !ui.busy) syncNow({ silent: true });
      }, 15000);
    }
    if ('serviceWorker' in navigator && /^https?:$/.test(location.protocol)) {
      window.addEventListener('load', function () {
        navigator.serviceWorker.register('sw.js').catch(function () {});
      });
    }
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();

  /* 테스트에서 내부 상태를 확인할 수 있게 최소한만 노출 (읽기 전용 목적) */
  window.__taeho = {
    getState: function () { return state; },
    getMode: function () { return mode; },
    generateDraft: generateDraft,
    DEFAULT_TOPICS: DEFAULT_TOPICS,
    splitSentences: splitSentences,
    missionStats: function () { var s = missionStats(); return { total: s.total, current: s.current, best: s.best, weeks: s.weeks, points: s.totalPoints, basePoints: s.basePoints, bonusPoints: s.bonusPoints, hiddenCount: s.hiddenCount, hiddenUnlocked: s.hiddenUnlocked, hiddenWeeks: s.hiddenWeeks, lineBonus: s.lineBonus, earlyBonus: s.earlyBonus, artBonus: s.artBonus, line: s.line, early: s.early, art: s.art }; },
    isHiddenBody: isHiddenBody,
    gatePin: gatePin,
    reminderInfo: reminderInfo,
    speechSupported: function () { return !!speechSR(); },
    isSpeechListening: function () { return speechListening; },
    raffleShuffle: raffleShuffle,
    raffleWeek: function (w) { var st = raffleWeekState(w == null ? curWeek() : w); return JSON.parse(JSON.stringify(st)); },
    raffleRewards: function () { return raffleRewards(); },
    RAFFLE_PRIZES: RAFFLE_PRIZE_LIST,
    RAFFLE_TILES: RAFFLE_TILES,
    RAFFLE_CHANCES: RAFFLE_CHANCES
  };
})();
