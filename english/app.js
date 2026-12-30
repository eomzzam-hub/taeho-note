/* Taeho's English Quest — Week 01 interactive voice PWA */
(function () {
  'use strict';

  var DATA = window.QUEST_DATA;
  var M = window.EnglishMatcher;
  var STORAGE_KEY = 'taeho-english-week01-v2';
  var SR = window.SpeechRecognition || window.webkitSpeechRecognition || null;
  var HAS_TTS = typeof window.speechSynthesis !== 'undefined' && typeof window.SpeechSynthesisUtterance !== 'undefined';
  var PASS_THRESHOLD = 0.8;
  var RP_THRESHOLD = 0.65;
  /* ── v5 · v6 저장 열쇠들 ── */
  var SAVED_KEY = 'taeho-english-saved-exprs';        // ⭐ 나만의 표현 저장장
  var AI_RATE_KEY = 'taeho-english-ai-rate';          // 🐢 AI 음성 속도 (0.75 / 0.95)
  var FAMILY_KEY = 'taeho-english-family-stats';      // 🏆 가족 이번 주 기록판
  var BUDDY_KEY = 'taeho-english-buddy';              // 🐾 움직이는 말랑이 친구
  var SHADOW_LINKS_KEY = 'taeho-english-shadow-links'; // 🎬 내 유튜브 링크

  /* ──────────────────────────── helpers ──────────────────────────── */
  function $(sel, root) { return (root || document).querySelector(sel); }
  function $all(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function pad2(n) { return (n < 10 ? '0' : '') + n; }
  function fmtSec(sec) {
    sec = Math.max(0, Math.round(Number(sec) || 0));
    var m = Math.floor(sec / 60), s = sec % 60;
    return m + ':' + (s < 10 ? '0' : '') + s;
  }
  function fmtDate(iso) {
    var d = new Date(iso);
    if (isNaN(d.getTime())) return '';
    return d.getFullYear() + '.' + pad2(d.getMonth() + 1) + '.' + pad2(d.getDate());
  }
  function exprById(id) {
    for (var i = 0; i < DATA.expressions.length; i++) if (DATA.expressions[i].id === id) return DATA.expressions[i];
    return null;
  }
  function questionById(id) {
    for (var i = 0; i < DATA.questions.length; i++) if (DATA.questions[i].id === id) return DATA.questions[i];
    return null;
  }

  function islandSVG(sfx) {
    return '<svg viewBox="0 0 120 84" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">' +
      '<defs>' +
      '<linearGradient id="qSky' + sfx + '" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#F4FAF0"/><stop offset="1" stop-color="#DCEFE1"/></linearGradient>' +
      '<linearGradient id="qHill' + sfx + '" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#A9D4B4"/><stop offset="1" stop-color="#7FB991"/></linearGradient>' +
      '</defs>' +
      '<rect x="1" y="1" width="118" height="82" rx="16" fill="url(#qSky' + sfx + ')" stroke="#D6E8DA" stroke-width="1.5"/>' +
      '<circle cx="96" cy="20" r="12" fill="#E5A33A" opacity=".25"/>' +
      '<circle cx="96" cy="20" r="8.5" fill="#E5A33A"/>' +
      '<path d="M20 22 q3 -5 8 -3 q3 -4 8 -1 q4 0 5 3 q-1 3 -6 3 h-12 q-4 0 -3 -2z" fill="#FFFFFF" opacity=".95"/>' +
      '<path d="M0 60 Q20 40 44 54 Q70 68 92 48 Q108 36 120 46 V83 H0 Z" fill="url(#qHill' + sfx + ')"/>' +
      '<path d="M0 72 Q28 58 58 68 Q88 78 120 64 V83 H0 Z" fill="#5E9E79"/>' +
      '<path d="M18 78 Q36 66 52 72 Q70 79 86 63" fill="none" stroke="#F6E3B8" stroke-width="4.5" stroke-linecap="round" stroke-dasharray="0.5 7.5"/>' +
      '<rect x="30" y="42" width="4.5" height="24" rx="2.2" fill="#8B6A45"/>' +
      '<rect x="20" y="38" width="26" height="12" rx="3.5" fill="#F0D29A" stroke="#C99A5B" stroke-width="1.5"/>' +
      '<path d="M25 44 h12 M33 41 l4 3 l-4 3" fill="none" stroke="#8B6A45" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>' +
      '<path d="M74 50 V38" stroke="#7A5A3C" stroke-width="2" stroke-linecap="round"/>' +
      '<path d="M74 38 l9 3.5 l-9 3.5 z" fill="#E5A33A"/>' +
      '<rect x="93" y="44" width="5" height="18" rx="2.4" fill="#7A5A3C"/>' +
      '<circle cx="95.5" cy="38" r="11" fill="#2E5D45"/>' +
      '<circle cx="88" cy="43" r="7" fill="#3F7A5B"/>' +
      '<circle cx="103" cy="44" r="7.5" fill="#3F7A5B"/>' +
      '<circle cx="62" cy="67" r="3.2" fill="#F6D792"/>' +
      '<circle cx="70" cy="72" r="2.4" fill="#F2C56B"/>' +
      '<circle cx="54" cy="74" r="2" fill="#F6D792"/>' +
      '</svg>';
  }

  /* ──────────────────────────── state ──────────────────────────── */
  function defaultState() {
    return {
      v: 1,
      pass: {},
      roleplay: {
        taeho: { done: false, avg: 0, at: null },
        leo: { done: false, avg: 0, at: null }
      },
      free: {},
      days: { mon: false, tue: false, wed: false, thu: false, fri: false },
      rating: null,
      parentStamp: null,
      tab: 'pass',
      speed: 1.0,
      rpMode: 'roleplay',
      rpRole: 'taeho'
    };
  }

  function loadState() {
    var d = defaultState();
    try {
      var raw = window.localStorage.getItem(STORAGE_KEY);
      if (!raw) return d;
      var s = JSON.parse(raw);
      if (!s || typeof s !== 'object') return d;
      var out = d;
      if (s.pass && typeof s.pass === 'object') out.pass = s.pass;
      if (s.roleplay && typeof s.roleplay === 'object') {
        ['taeho', 'leo'].forEach(function (k) {
          if (s.roleplay[k] && typeof s.roleplay[k] === 'object') {
            out.roleplay[k] = {
              done: !!s.roleplay[k].done,
              avg: Number(s.roleplay[k].avg) || 0,
              at: s.roleplay[k].at || null
            };
          }
        });
      }
      if (s.free && typeof s.free === 'object') out.free = s.free;
      if (s.days && typeof s.days === 'object') {
        ['mon', 'tue', 'wed', 'thu', 'fri'].forEach(function (k) { out.days[k] = !!s.days[k]; });
      }
      if (s.rating === 'easy' || s.rating === 'good' || s.rating === 'tricky') out.rating = s.rating;
      if (typeof s.parentStamp === 'string') out.parentStamp = s.parentStamp;
      if (s.tab === 'pass' || s.tab === 'chat' || s.tab === 'stamp' || s.tab === 'shadow') out.tab = s.tab;
      if (s.speed === 0.8 || s.speed === 1.0) out.speed = s.speed;
      if (s.rpMode === 'roleplay' || s.rpMode === 'free' || s.rpMode === 'ai') out.rpMode = s.rpMode;
      if (s.rpRole === 'taeho' || s.rpRole === 'leo') out.rpRole = s.rpRole;
      return out;
    } catch (e) {
      return d;
    }
  }

  var state = loadState();

  function save() {
    try { window.localStorage.setItem(STORAGE_KEY, JSON.stringify(state)); } catch (e) {}
  }

  function counts() {
    var pass = 0, i;
    for (i = 0; i < DATA.expressions.length; i++) if (state.pass[DATA.expressions[i].id]) pass++;
    var rp = (state.roleplay.taeho.done ? 1 : 0) + (state.roleplay.leo.done ? 1 : 0);
    var free = 0;
    for (i = 0; i < DATA.questions.length; i++) if (state.free[DATA.questions[i].id]) free++;
    return {
      pass: pass, rp: rp, free: free,
      chat: rp + free,
      total: pass + rp + free,
      maxPass: DATA.expressions.length,
      maxRp: 2,
      maxFree: DATA.questions.length,
      maxChat: 2 + DATA.questions.length,
      max: DATA.expressions.length + 2 + DATA.questions.length
    };
  }

  /* ──────────────────────────── toast ──────────────────────────── */
  var toastTimer = null;
  function showToast(msg) {
    var t = document.getElementById('toast');
    if (!t) return;
    t.textContent = msg;
    t.classList.add('show');
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { t.classList.remove('show'); }, 2200);
  }

  /* ──────────────────────────── text-to-speech ──────────────────────────── */
  var tts = { speaking: false, label: '', seq: 0, timer: null, voice: null };

  function pickVoice() {
    if (!HAS_TTS || typeof window.speechSynthesis.getVoices !== 'function') return null;
    var vs = [];
    try { vs = window.speechSynthesis.getVoices() || []; } catch (e) {}
    if (!vs.length) return null;
    var i;
    var prefer = ['Google US English', 'Microsoft Aria Online (Natural) - English (United States)', 'Samantha', 'Microsoft Zira - English (United States)'];
    for (var p = 0; p < prefer.length; p++) {
      for (i = 0; i < vs.length; i++) if (vs[i].name && vs[i].name.indexOf(prefer[p]) >= 0) return vs[i];
    }
    for (i = 0; i < vs.length; i++) if (/^en[-_]US/i.test(vs[i].lang || '')) return vs[i];
    for (i = 0; i < vs.length; i++) if (/^en/i.test(vs[i].lang || '')) return vs[i];
    return null;
  }

  if (HAS_TTS) {
    try {
      tts.voice = pickVoice();
      if (typeof window.speechSynthesis.addEventListener === 'function') {
        window.speechSynthesis.addEventListener('voiceschanged', function () { tts.voice = pickVoice(); });
      }
    } catch (e) {}
  }

  function applySpeakingClasses() {
    document.body.classList.toggle('tts-on', !!(tts.speaking && tts.label));
    var nodes = $all('[data-speak].speaking');
    for (var i = 0; i < nodes.length; i++) nodes[i].classList.remove('speaking');
    if (tts.speaking && tts.label) {
      var els = $all('[data-speak="' + tts.label + '"]');
      for (var j = 0; j < els.length; j++) els[j].classList.add('speaking');
    }
    var ind = document.getElementById('rpSpeaking');
    if (ind) ind.classList.toggle('on', !!(tts.speaking && tts.label === 'rp'));
    syncBuddy();
  }

  function stopSpeaking() {
    tts.seq++;
    if (tts.timer) { clearTimeout(tts.timer); tts.timer = null; }
    try { if (HAS_TTS) window.speechSynthesis.cancel(); } catch (e) {}
    tts.speaking = false;
    tts.label = '';
    applySpeakingClasses();
  }

  function speak(text, opts) {
    opts = opts || {};
    stopSpeaking();
    var seq = ++tts.seq;
    var rate = opts.rate || 1;
    var pitch = opts.pitch || 1;
    var label = opts.label || '';
    var done = false;
    function finish() {
      if (done || seq !== tts.seq) return;
      done = true;
      if (tts.timer) { clearTimeout(tts.timer); tts.timer = null; }
      tts.speaking = false;
      tts.label = '';
      applySpeakingClasses();
      if (typeof opts.onend === 'function') opts.onend();
    }
    tts.speaking = true;
    tts.label = label;
    applySpeakingClasses();

    if (!HAS_TTS) {
      tts.timer = setTimeout(finish, 450);
      return;
    }
    try {
      var u = new window.SpeechSynthesisUtterance(text);
      u.lang = 'en-US';
      u.rate = rate;
      u.pitch = pitch;
      if (opts.voice) u.voice = opts.voice;
      else if (opts.voice !== null && tts.voice) u.voice = tts.voice;
      u.onstart = function () {
        if (seq !== tts.seq) return;
        tts.speaking = true; tts.label = label;
        applySpeakingClasses();
      };
      u.onend = finish;
      u.onerror = finish;
      window.speechSynthesis.speak(u);
      var ms = Math.max(1500, Math.round(text.length * 85 / rate) + 1200);
      tts.timer = setTimeout(finish, ms);
    } catch (err) {
      tts.timer = setTimeout(finish, 400);
    }
  }

  /* ──────────────────────────── speech-to-text ──────────────────────────── */
  var ERR_MSG = {
    'not-allowed': '마이크 권한이 필요해요. 주소창의 자물쇠(사이트 설정)에서 마이크를 허용해 주세요.',
    'service-not-allowed': '마이크 권한이 필요해요. 브라우저 설정에서 마이크를 허용해 주세요.',
    'no-speech': '소리가 잘 안 들렸어요. 조금 더 크게, 한 번 더 말해 볼까요?',
    'audio-capture': '마이크를 찾을 수 없어요. 기기 마이크를 확인해 주세요.',
    'network': '음성 인식 서버에 연결이 안 돼요. 인터넷을 확인하거나 직접 입력으로 해 보세요.',
    'language-not-supported': '이 브라우저에서는 영어 음성 인식을 지원하지 않아요.',
    'start-failed': '음성 인식을 시작하지 못했어요. 잠시 뒤에 다시 눌러 주세요.'
  };
  function errMessage(code) {
    return ERR_MSG[code] || ('음성 인식에 문제가 생겼어요 (' + code + '). 한 번 더 눌러 보세요.');
  }

  function listen(opts) {
    if (!SR) {
      if (opts.onError) opts.onError('unsupported');
      return { abort: function () {} };
    }
    var rec;
    try { rec = new SR(); } catch (e) {
      if (opts.onError) opts.onError('unsupported');
      return { abort: function () {} };
    }
    try {
      rec.lang = 'en-US';
      rec.interimResults = true;
      rec.continuous = false;
      rec.maxAlternatives = 1;
    } catch (e) {}

    var finalText = '';
    var interimText = '';
    var finished = false;
    var timeout = null;

    function cleanup() {
      if (timeout) { clearTimeout(timeout); timeout = null; }
    }

    rec.onresult = function (ev) {
      var interim = '';
      try {
        var results = ev.results || [];
        var start = ev.resultIndex || 0;
        for (var i = start; i < results.length; i++) {
          var res = results[i];
          var txt = res && res[0] ? (res[0].transcript || '') : '';
          if (res && res.isFinal) finalText += txt + ' ';
          else interim += txt;
        }
      } catch (e) {}
      interimText = interim;
      if (opts.onInterim) opts.onInterim((finalText + interim).trim());
    };
    rec.onerror = function (ev) {
      if (finished) return;
      finished = true;
      cleanup();
      var code = (ev && ev.error) || 'error';
      if (opts.onError) opts.onError(code);
      if (opts.onEnd) opts.onEnd();
    };
    rec.onend = function () {
      if (finished) return;
      finished = true;
      cleanup();
      var text = (finalText || interimText).trim();
      if (opts.onFinal) opts.onFinal(text);
      if (opts.onEnd) opts.onEnd();
    };
    try { rec.start(); } catch (e) {
      if (opts.onError) opts.onError('start-failed');
      return { abort: function () {} };
    }
    timeout = setTimeout(function () {
      if (finished) return;
      try { rec.stop(); } catch (e) {}
      setTimeout(function () {
        if (finished) return;
        finished = true;
        var text = (finalText || interimText).trim();
        if (opts.onFinal) opts.onFinal(text);
        if (opts.onEnd) opts.onEnd();
      }, 400);
    }, opts.maxMs || 9000);

    try { rec.onstart = function () { if (opts.onStart) opts.onStart(); }; } catch (e) {}

    return {
      abort: function () {
        if (finished) return;
        finished = true;
        cleanup();
        try { rec.abort(); } catch (e) {}
        if (opts.onEnd) opts.onEnd();
      }
    };
  }

  var activeListen = {};
  function abortListen(key) {
    if (activeListen[key]) {
      try { activeListen[key].abort(); } catch (e) {}
      delete activeListen[key];
    }
  }

  /* ──────────────────────────── header ──────────────────────────── */
  function updateHeader() {
    var c = counts();
    var pp = document.getElementById('pillPassNum');
    var pc = document.getElementById('pillChatNum');
    if (pp) pp.textContent = c.pass + '/' + c.maxPass;
    if (pc) pc.textContent = c.chat + '/' + c.maxChat;
    var pPass = document.getElementById('pillPass');
    var pChat = document.getElementById('pillChat');
    if (pPass) {
      pPass.classList.toggle('done', c.pass >= c.maxPass);
      pPass.classList.toggle('has', c.pass > 0 && c.pass < c.maxPass);
    }
    if (pChat) {
      pChat.classList.toggle('done', c.chat >= c.maxChat);
      pChat.classList.toggle('has', c.chat > 0 && c.chat < c.maxChat);
    }
    setBadge('tabPassBadge', c.pass + '/' + c.maxPass, c.pass >= c.maxPass);
    setBadge('tabChatBadge', c.chat + '/' + c.maxChat, c.chat >= c.maxChat);
    setBadge('tabStampBadge', c.total + '/' + c.max, c.total >= c.max);
  }
  function setBadge(id, text, done) {
    var el = document.getElementById(id);
    if (!el) return;
    el.textContent = text;
    el.classList.toggle('done', !!done);
  }

  /* ──────────────────────────── tab 1 · 발음 PASS ──────────────────────────── */
  var passRuntime = {}; // id -> {listening, interim, result, error, textOpen, textVal}
  function pr(id) {
    if (!passRuntime[id]) {
      passRuntime[id] = { listening: false, interim: '', result: null, error: '', textOpen: false, textVal: '', justPassed: false };
    }
    return passRuntime[id];
  }

  function renderUnits(units, small) {
    return units.map(function (u) {
      return '<span class="w ' + u.status + '">' + esc(u.display) + '</span>';
    }).join('');
  }

  function legendHTML() {
    return '<div class="legend"><span class="w ok">맞은 단어</span><span class="w missed">빠진 단어</span><span class="w wrong">바뀐 단어</span></div>';
  }

  function passMessage(res) {
    if (res.passed) {
      return res.score >= 95 ? '완벽해요! 원어민처럼 또박또박! 🌟' : '통과! PASS 도장 획득! 🎉';
    }
    var missed = res.units.filter(function (u) { return u.status !== 'ok'; }).map(function (u) { return u.display; });
    if (res.score >= 60) {
      return '거의 다 왔어요! ' + missed.slice(0, 4).map(function (w) { return '<b class="hl">' + esc(w) + '</b>'; }).join(' ') + ' 부분을 더 또박또박 말해 보세요.';
    }
    return '조금만 더! 색으로 표시된 단어를 천천히 따라 말해 보세요.';
  }

  function exprCardHTML(e) {
    var rt = pr(e.id);
    var saved = state.pass[e.id];
    var passed = !!saved;
    var res = rt.result;
    var h = '';
    h += '<article class="card expr' + (passed ? ' passed' : '') + (rt.listening ? ' listening' : '') + '" data-expr="' + e.id + '">';
    h += '<div class="expr-top">';
    h += '<span class="num">' + e.no + '</span>';
    h += '<div class="expr-title"><div class="pattern">' + e.patternHtml + '</div><div class="pattern-ko">' + esc(e.patternKo) + '</div></div>';
    h += '</div>';
    h += '<p class="nuance">' + esc(e.nuance) + '</p>';
    h += '<div class="say-box">';
    h += '<p class="sentence">' + esc(e.sentence) + '</p>';
    h += '<p class="sentence-ko">' + esc(e.sentenceKo) + '</p>';
    h += '<div class="tip-line"><span class="tip-key">🗣️ ' + esc(e.tip) + '</span><span class="tip-note">' + esc(e.tipDetail) + '</span></div>';
    h += '</div>';

    if (passed) {
      var showScore = res ? res.score : (saved && saved.score) || 100;
      h += '<div class="pass-stamp show' + (rt.justPassed ? ' pop' : '') + '" role="img" aria-label="PASS"><span class="st-star">★</span><b>PASS!</b><span class="st-score">' + showScore + '%</span></div>';
    }

    h += '<div class="ctrl-row">';
    h += '<button type="button" class="btn ghost" data-action="listen-expr" data-id="' + e.id + '" data-speak="expr-' + e.id + '"><span class="ico">🔊</span> 듣기</button>';
    h += '<div class="speed" role="group" aria-label="듣기 속도">';
    h += '<button type="button" data-action="speed" data-rate="1" class="' + (state.speed === 1.0 ? 'on' : '') + '">1.0x</button>';
    h += '<button type="button" data-action="speed" data-rate="0.8" class="' + (state.speed === 0.8 ? 'on' : '') + '">0.8x</button>';
    h += '</div>';
    h += '</div>';

    h += '<button type="button" class="btn primary mic-full' + (rt.listening ? ' listening' : '') + '" data-action="mic-expr" data-id="' + e.id + '">' +
      (rt.listening ? '<span class="pulse-dot"></span>듣는 중... 다시 누르면 멈춰요' : '🎙️ 말해서 PASS') + '</button>';

    if (rt.listening) {
      h += '<div class="live-box"><span class="wave"><i></i><i></i><i></i><i></i></span><span class="live-text">' + (rt.interim ? esc(rt.interim) : '영어로 말해 보세요...') + '</span></div>';
    }
    if (rt.error) {
      h += '<div class="error-box">⚠️ ' + esc(rt.error) + '</div>';
    }

    h += '<div class="sub-row"><button type="button" class="link-btn" data-action="toggle-text" data-id="' + e.id + '">⌨️ 직접 입력 테스트</button>' +
      (passed && !res ? '<span class="saved-note">이미 통과! 다시 말해도 좋아요 😊</span>' : '') + '</div>';
    if (rt.textOpen) {
      h += '<div class="text-box"><input class="text-input" data-kind="expr" data-id="' + e.id + '" type="text" inputmode="text" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="들은 대로 영어로 적어 보세요" value="' + esc(rt.textVal) + '"><button type="button" class="btn small primary" data-action="submit-text" data-id="' + e.id + '">확인</button></div>';
    }

    if (res) {
      h += '<div class="feedback ' + (res.passed ? 'ok' : 'retry') + '">';
      h += '<div class="fb-label">🎧 내가 말한 문장</div>';
      h += '<p class="transcript">' + (res.transcript ? esc(res.transcript) : '(인식된 말이 없어요)') + '</p>';
      h += '<div class="fb-label">단어별 체크</div>';
      h += '<div class="word-view">' + renderUnits(res.units, false) + '</div>';
      h += legendHTML();
      h += '<div class="score-row"><div class="score-bar"><i style="width:' + res.score + '%"></i></div><span class="score-num">' + res.score + '%</span></div>';
      h += '<p class="fb-msg">' + passMessage(res) + '</p>';
      h += '</div>';
    }
    h += '</article>';
    return h;
  }

  function renderPass() {
    var root = document.getElementById('view-pass');
    if (!root) return;
    var h = '';
    h += '<div class="hero-card">';
    h += '<div class="hero-copy"><span class="eyebrow">QUEST 01 · MISSION</span><p>오늘 배운 <b>핵심 패턴 4개</b>를 직접 소리 내어 말하고 <b>PASS 도장</b>을 모아 보자!</p></div>';
    h += '<div class="hero-art">' + islandSVG('h') + '</div>';
    h += '</div>';
    if (!SR) {
      h += '<div class="compat"><span>🎙️</span><div><b>이 브라우저에서는 마이크 음성 인식을 쓸 수 없어요.</b><br>안드로이드 Chrome 앱이나 HTTPS 주소(GitHub Pages 등)에서 열면 말해서 PASS 할 수 있어요! 지금은 <b>⌨️ 직접 입력 테스트</b>로 연습해 보세요.</div></div>';
    }
    for (var i = 0; i < DATA.expressions.length; i++) h += exprCardHTML(DATA.expressions[i]);
    h += '<div class="foot-note">💡 조용한 곳에서 천천히 또박또박! 80% 이상이면 PASS 도장을 받아요 🏅</div>';
    root.innerHTML = h;
    applySpeakingClasses();
  }

  function updateLive(selector, text, placeholder) {
    var el = $(selector);
    if (el) el.textContent = text || placeholder;
  }

  function evaluateExpr(id, text) {
    var e = exprById(id);
    if (!e) return;
    var rt = pr(id);
    var res = M.scoreSentence(e.sentence, text, { threshold: PASS_THRESHOLD });
    rt.result = res;
    rt.listening = false;
    rt.error = '';
    rt.textOpen = false;
    rt.textVal = '';
    if (res.passed) {
      var prev = state.pass[id];
      state.pass[id] = {
        score: prev ? Math.max(prev.score || 0, res.score) : res.score,
        at: new Date().toISOString()
      };
      save();
      rt.justPassed = true;
      updateHeader();
    }
    renderPass();
    if (res.passed) setTimeout(function () { rt.justPassed = false; }, 1000);
  }

  function onMicExpr(id) {
    var rt = pr(id);
    if (!SR) {
      rt.textOpen = true;
      rt.error = '이 브라우저에서는 마이크를 쓸 수 없어요. 아래에 직접 적어 주세요!';
      renderPass();
      return;
    }
    if (rt.listening) {
      abortListen('expr:' + id);
      rt.listening = false;
      rt.interim = '';
      renderPass();
      return;
    }
    stopSpeaking();
    rt.listening = true;
    rt.interim = '';
    rt.error = '';
    rt.result = null;
    renderPass();
    activeListen['expr:' + id] = listen({
      onInterim: function (text) {
        rt.interim = text;
        updateLive('[data-expr="' + id + '"] .live-text', text, '영어로 말해 보세요...');
      },
      onFinal: function (text) {
        delete activeListen['expr:' + id];
        rt.listening = false;
        rt.interim = '';
        if (!text) {
          rt.error = '아무 말도 들리지 않았어요. 한 번 더 말해 볼까요?';
          renderPass();
          return;
        }
        evaluateExpr(id, text);
      },
      onError: function (code) {
        delete activeListen['expr:' + id];
        if (code === 'aborted') return;
        rt.listening = false;
        rt.error = errMessage(code);
        renderPass();
      }
    });
  }

  function submitExprText(id) {
    var rt = pr(id);
    var val = (rt.textVal || '').trim();
    if (!val) {
      rt.error = '영어 문장을 먼저 적어 주세요.';
      renderPass();
      return;
    }
    evaluateExpr(id, val);
  }

  /* ──────────────────────────── tab 2 · 대화 주고받기 ──────────────────────────── */
  var rp = {
    role: state.rpRole,
    idx: 0,
    resByLine: {},
    fail: null,
    hintOpen: false,
    listening: false,
    interim: '',
    error: '',
    textOpen: false,
    textVal: '',
    spokenIdx: -1,
    finished: false,
    locked: false,
    speaking: false,
    timer: null,
    avg: 0
  };
  var freeRuntime = {}; // qid -> {listening, interim, error, textOpen, textVal, result, sampleOpen}
  function frt(qid) {
    if (!freeRuntime[qid]) {
      freeRuntime[qid] = { listening: false, interim: '', error: '', textOpen: false, textVal: '', result: null, sampleOpen: false, better: null, betterSeq: 0 };
    }
    return freeRuntime[qid];
  }

  /* 💡 더 나은 표현 카드 (AI 프리토킹 · 자유 질문 3개 공용) + ⭐ 저장 버튼 */
  function betterCardHTML(b, listenAction, listenAttrs, star) {
    if (!b || !b.better) return '';
    var saved = !!(star && star.saved);
    var h = '';
    h += '<div class="ai-better">';
    h += '<div class="ai-better-top"><span class="ai-better-label">💡 더 나은 표현</span><span class="ai-better-btns">';
    h += '<button type="button" class="ai-star-btn' + (saved ? ' on' : '') + '" data-action="star-expr"' + ((star && star.attrs) || '') + ' aria-pressed="' + saved + '" aria-label="표현 저장하기" title="표현 저장">⭐</button>';
    h += '<button type="button" class="mini-btn ai-better-btn" data-action="' + listenAction + '"' + (listenAttrs || '') + '>🔊 따라 듣기</button></span></div>';
    h += '<p class="ai-better-en">' + esc(b.better) + '</p>';
    if (b.betterKo) h += '<p class="ai-better-ko">' + esc(b.betterKo) + '</p>';
    if (b.tip) h += '<p class="ai-better-tip">💬 ' + esc(b.tip) + '</p>';
    h += '</div>';
    return h;
  }

  function clearRPTimer() {
    if (rp.timer) { clearTimeout(rp.timer); rp.timer = null; }
  }

  function whoName(who) { return who === 'leo' ? '레오 Leo' : '태호'; }
  function whoInitial(who) { return who === 'leo' ? '레' : '태'; }

  function partnerBubbleHTML(ln, i, isCurrent) {
    var who = ln.who;
    var isLeo = who === 'leo';
    var h = '';
    h += '<div class="bubble-row partner' + (isCurrent ? ' current' : '') + '" data-line="' + i + '">';
    h += '<span class="ava ' + (isLeo ? 'ava-leo' : 'ava-tae') + '">' + whoInitial(who) + '</span>';
    h += '<div class="bubble partner ' + (isLeo ? 'leo' : 'tae') + '">';
    h += '<div class="bubble-top"><span class="who">' + whoName(who) + '</span>';
    if (isCurrent) h += '<span class="speak-ind" id="rpSpeaking" aria-label="말하는 중"><i></i><i></i><i></i><i></i></span>';
    h += '</div>';
    h += '<p class="b-en">' + esc(ln.en) + '</p>';
    h += '<p class="b-ko">' + esc(ln.ko) + '</p>';
    if (isCurrent) h += '<button type="button" class="mini-btn" data-action="rp-replay" data-speak="rp">🔊 다시 듣기</button>';
    h += '</div></div>';
    return h;
  }

  function myBubbleHTML(ln, res, i, role) {
    var h = '';
    h += '<div class="bubble-row mine" data-line="' + i + '">';
    h += '<div class="bubble mine">';
    h += '<p class="b-en">' + esc(ln.en) + '</p>';
    if (res.skipped) {
      h += '<div class="mine-foot"><span class="badge skip">건너뜀</span></div>';
    } else {
      h += '<div class="word-view small">' + renderUnits(res.units || [], true) + '</div>';
      h += '<div class="mine-foot"><span class="badge cheer">' + esc(res.badge || 'Great!') + '</span><span class="score-mini">' + res.score + '%</span></div>';
    }
    h += '</div>';
    h += '<span class="ava ' + (role === 'leo' ? 'ava-leo' : 'ava-tae') + '">' + whoInitial(role) + '</span>';
    h += '</div>';
    return h;
  }

  function failBoxHTML(res, failMsg) {
    var h = '';
    h += '<div class="feedback retry">';
    h += '<div class="fb-label">🎧 내가 말한 문장</div>';
    h += '<p class="transcript">' + (res.transcript ? esc(res.transcript) : '(인식된 말이 없어요)') + '</p>';
    h += '<div class="fb-label">단어별 체크</div>';
    h += '<div class="word-view">' + renderUnits(res.units) + '</div>';
    h += legendHTML();
    h += '<div class="score-row"><div class="score-bar"><i style="width:' + res.score + '%"></i></div><span class="score-num">' + res.score + '%</span></div>';
    h += '<p class="fb-msg">' + failMsg + '</p>';
    h += '</div>';
    return h;
  }

  function roleplayHTML() {
    var lines = DATA.dialogue;
    var myRole = rp.role;
    var h = '';
    h += '<div class="card rp-card">';

    h += '<div class="role-row"><span class="role-label">내 역할</span>';
    h += '<div class="role-seg" role="group" aria-label="역할 선택">';
    h += '<button type="button" data-action="rp-role" data-role="taeho" class="' + (myRole === 'taeho' ? 'on' : '') + '"><span class="ava ava-tae">태</span>태호 역할</button>';
    h += '<button type="button" data-action="rp-role" data-role="leo" class="' + (myRole === 'leo' ? 'on' : '') + '"><span class="ava ava-leo">레</span>레오 역할</button>';
    h += '</div></div>';

    if (rp.finished) {
      var doneRole = myRole === 'taeho' ? '태호 역할' : '레오 역할';
      var skippedCount = 0;
      for (var k = 0; k < lines.length; k++) if (lines[k].who === myRole && rp.resByLine[k] && rp.resByLine[k].skipped) skippedCount++;
      h += '<div class="done-screen">';
      h += '<div class="done-medal">🏆</div>';
      h += '<h2 class="done-title">MISSION CLEAR!</h2>';
      h += '<p class="done-sub">' + doneRole + ' · 8줄 대화 완주!' + (skippedCount ? ' (건너뛴 줄 ' + skippedCount + '개)' : '') + '</p>';
      h += '<div class="done-stats">';
      h += '<div class="stat-box"><b>' + rp.avg + '%</b><span>평균 정확도</span></div>';
      h += '<div class="stat-box"><b>' + (4 - skippedCount) + '/4</b><span>직접 말한 줄</span></div>';
      h += '<div class="stat-box"><b>🎖️</b><span>도장 획득</span></div>';
      h += '</div>';
      h += '<div class="btn-row"><button type="button" class="btn ghost" data-action="rp-retry">🔄 다시 하기</button><button type="button" class="btn primary" data-action="rp-swap">🔁 역할 바꾸기</button></div>';
      h += '<button type="button" class="link-btn done-link" data-action="rp-goto-stamp">🏅 도장판에 저장됐어요 — 도장·기록 보기</button>';
      h += '</div>';
      h += '</div>';
      return h;
    }

    h += '<div class="chat" id="rpChat">';
    for (var i = 0; i <= Math.min(rp.idx, lines.length - 1); i++) {
      var ln = lines[i];
      var mine = ln.who === myRole;
      var isCurrent = i === rp.idx;
      if (mine) {
        if (rp.resByLine[i]) h += myBubbleHTML(ln, rp.resByLine[i], i, myRole);
      } else {
        h += partnerBubbleHTML(ln, i, isCurrent);
      }
    }
    h += '</div>';

    var cur = lines[rp.idx];
    if (cur && cur.who === myRole && !rp.resByLine[rp.idx]) {
      h += '<div class="turn-card' + (rp.listening ? ' listening' : '') + '">';
      h += '<div class="turn-head"><span class="turn-step">내 차례 · ' + (rp.idx + 1) + ' / ' + lines.length + '</span><span class="turn-hint-ko">' + esc(cur.ko) + '</span></div>';
      h += '<div class="turn-en-box ' + (rp.hintOpen ? 'open' : 'closed') + '">';
      if (rp.hintOpen) h += '<p class="turn-en">' + esc(cur.en) + '</p>';
      else h += '<span>영어 문장은 숨겨져 있어요 🙈 힌트를 보면 확인할 수 있어요</span>';
      h += '</div>';

      h += '<div class="sub-row">';
      h += '<button type="button" class="btn small ghost" data-action="rp-toggle-hint">' + (rp.hintOpen ? '🙈 힌트 숨기기' : '👀 힌트 보기') + '</button>';
      h += '<button type="button" class="btn small ghost" data-action="rp-hint-listen" data-speak="rp-hint">🔊 힌트 듣기</button>';
      h += '</div>';

      h += '<button type="button" class="btn primary mic-full' + (rp.listening ? ' listening' : '') + '" data-action="rp-mic">' +
        (rp.listening ? '<span class="pulse-dot"></span>듣는 중... 다시 누르면 멈춰요' : (rp.fail ? '🎙️ 다시 말하기' : '🎙️ 말하기')) + '</button>';

      if (rp.listening) {
        h += '<div class="live-box"><span class="wave"><i></i><i></i><i></i><i></i></span><span class="live-text" id="rpLive">' + (rp.interim ? esc(rp.interim) : '영어로 말해 보세요...') + '</span></div>';
      }
      if (rp.error) h += '<div class="error-box">⚠️ ' + esc(rp.error) + '</div>';
      if (rp.fail && rp.fail.idx === rp.idx) {
        h += failBoxHTML(rp.fail.result, '조금만 더! <b>65%</b> 이상이면 통과예요. 주황·빨강 단어를 또박또박 다시 말해 봐요.');
      }

      h += '<div class="sub-row rp-sub">';
      h += '<button type="button" class="link-btn" data-action="rp-toggle-text">⌨️ 텍스트 입력</button>';
      h += '<button type="button" class="link-btn" data-action="rp-skip">건너뛰기 →</button>';
      h += '</div>';
      if (rp.textOpen) {
        h += '<div class="text-box"><input class="text-input" data-kind="rp" id="rpTextInput" type="text" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="영어로 적어 보세요" value="' + esc(rp.textVal) + '"><button type="button" class="btn small primary" data-action="rp-submit-text">확인</button></div>';
      }
      h += '</div>';
    } else if (cur && cur.who === myRole) {
      h += '<div class="partner-wait"><span class="wave"><i></i><i></i><i></i><i></i></span>잘했어요! 다음 차례로 넘어가는 중...</div>';
    } else if (cur) {
      h += '<div class="partner-wait"><span class="wave"><i></i><i></i><i></i><i></i></span>' + whoName(cur.who) + '가 말하는 중... 잠시 뒤 내 차례가 돼요</div>';
    }

    h += '</div>';
    return h;
  }

  function freeHTML() {
    var h = '';
    h += '<div class="free-head"><span class="eyebrow">STEP 2 · 생각 말하기</span><p>질문을 듣고 <b>because</b>로 이유를 붙여 <b>5낱말 이상</b> 완전한 문장으로 대답해 보자!</p></div>';
    for (var i = 0; i < DATA.questions.length; i++) {
      var q = DATA.questions[i];
      var fr = frt(q.id);
      var saved = state.free[q.id];
      var cleared = !!saved;
      var res = fr.result;
      h += '<article class="card q-card' + (cleared ? ' cleared' : '') + '" data-q="' + q.id + '">';
      h += '<div class="q-head"><span class="num qnum">' + q.no + '</span><div class="q-title"><p class="q-en">' + esc(q.en) + '</p><p class="q-ko">' + esc(q.ko) + '</p></div>' +
        (cleared ? '<span class="clear-badge">✓ CLEAR!</span>' : '') + '</div>';
      h += '<div class="q-hint"><span>💡 문장 시작</span> <b>' + esc(q.start) + '</b></div>';

      h += '<div class="ctrl-row">';
      h += '<button type="button" class="btn ghost" data-action="free-listen" data-id="' + q.id + '" data-speak="q-' + q.id + '">🔊 질문 듣기</button>';
      h += '<button type="button" class="btn primary' + (fr.listening ? ' listening' : '') + ' free-mic" data-action="free-mic" data-id="' + q.id + '">' +
        (fr.listening ? '<span class="pulse-dot"></span>듣는 중...' : '🎙️ 대답하기') + '</button>';
      h += '</div>';

      h += '<div class="sub-row">';
      h += '<button type="button" class="link-btn" data-action="free-toggle-text" data-id="' + q.id + '">⌨️ 텍스트로 답하기</button>';
      h += '<button type="button" class="link-btn" data-action="free-sample" data-id="' + q.id + '">' + (fr.sampleOpen ? '모범 답안 숨기기' : '✨ 모범 답안 보기') + '</button>';
      h += '</div>';

      if (fr.sampleOpen) {
        h += '<div class="sample-box"><div class="fb-label">모범 답안</div><p>' + esc(q.sample) + '</p><button type="button" class="mini-btn" data-action="free-sample-listen" data-id="' + q.id + '" data-speak="sample-' + q.id + '">🔊 들어 보기</button></div>';
      }

      if (fr.listening) {
        h += '<div class="live-box"><span class="wave"><i></i><i></i><i></i><i></i></span><span class="live-text" id="freeLive-' + q.id + '">' + (fr.interim ? esc(fr.interim) : '영어로 대답해 보세요...') + '</span></div>';
      }
      if (fr.error) h += '<div class="error-box">⚠️ ' + esc(fr.error) + '</div>';

      if (fr.textOpen) {
        h += '<div class="text-box"><input class="text-input" data-kind="free" data-id="' + q.id + '" type="text" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="영어로 대답을 적어 보세요" value="' + esc(fr.textVal) + '"><button type="button" class="btn small primary" data-action="free-submit-text" data-id="' + q.id + '">확인</button></div>';
      }

      if (res) {
        h += '<div class="feedback ' + (res.cleared ? 'ok' : 'retry') + '">';
        h += '<div class="fb-label">🎧 내 대답</div><p class="transcript">' + esc(res.transcript) + '</p>';
        h += '<div class="check-row">';
        h += '<span class="chk ' + (res.chips.words ? 'ok' : 'no') + '">' + (res.chips.words ? '✓' : '·') + ' 5낱말 이상 (' + res.wordCount + ')</span>';
        h += '<span class="chk ' + (res.chips.because ? 'ok' : 'no') + '">' + (res.chips.because ? '✓' : '·') + ' because</span>';
        h += '<span class="chk ' + (res.chips.keyword ? 'ok' : 'no') + '">' + (res.chips.keyword ? '✓' : '·') + ' 질문 낱말' + (res.keywordHits.length ? ' (' + esc(res.keywordHits[0]) + ')' : '') + '</span>';
        h += '</div>';
        h += '<p class="fb-msg">' + esc(res.headline) + '</p>';
        h += '<p class="fb-tip">💡 ' + esc(res.tip) + '</p>';
        h += '</div>';
        if (fr.better) h += betterCardHTML(fr.better, 'free-better-listen', ' data-id="' + q.id + '" data-speak="free-better-' + q.id + '"', { saved: isExprSaved(fr.better.better, ai.speaker), attrs: ' data-src="free" data-id="' + q.id + '"' });
      } else if (cleared) {
        h += '<div class="cleared-note">✅ 이미 클리어! “' + esc(saved.text || '') + '”</div>';
      }

      h += '</article>';
    }
    h += '<div class="foot-note">🌟 완벽한 문장이 아니어도 괜찮아! 내 생각을 영어로 말하는 게 제일 중요해!</div>';
    return h;
  }

  function renderChat() {
    var root = document.getElementById('view-chat');
    if (!root) return;
    var h = '';
    h += '<div class="seg-toggle" role="tablist" aria-label="대화 모드">';
    h += '<button type="button" role="tab" data-action="rp-mode" data-mode="roleplay" class="' + (state.rpMode === 'roleplay' ? 'on' : '') + '" aria-selected="' + (state.rpMode === 'roleplay') + '">💬 롤플레이 8줄</button>';
    h += '<button type="button" role="tab" data-action="rp-mode" data-mode="free" class="' + (state.rpMode === 'free' ? 'on' : '') + '" aria-selected="' + (state.rpMode === 'free') + '">✨ 자유 질문 3개</button>';
    h += '<button type="button" role="tab" data-action="rp-mode" data-mode="ai" class="' + (state.rpMode === 'ai' ? 'on' : '') + '" aria-selected="' + (state.rpMode === 'ai') + '">🤖 AI 프리토킹</button>';
    h += '</div>';
    if (state.rpMode === 'free') h += freeHTML();
    else if (state.rpMode === 'ai') h += (readGasUrl() ? aiHTML() : aiSetupHTML());
    else h += roleplayHTML();
    root.innerHTML = h;
    applySpeakingClasses();
  }

  function rpReset(role) {
    stopSpeaking();
    clearRPTimer();
    abortListen('rp');
    rp.role = role || state.rpRole;
    rp.idx = 0;
    rp.resByLine = {};
    rp.fail = null;
    rp.hintOpen = false;
    rp.listening = false;
    rp.interim = '';
    rp.error = '';
    rp.textOpen = false;
    rp.textVal = '';
    rp.spokenIdx = -1;
    rp.finished = false;
    rp.locked = false;
    rp.speaking = false;
    rp.avg = 0;
    renderChat();
    if (state.tab === 'chat' && state.rpMode === 'roleplay') maybeAutoSpeak();
  }

  function maybeAutoSpeak() {
    if (state.tab !== 'chat' || state.rpMode !== 'roleplay' || rp.finished) return;
    var cur = DATA.dialogue[rp.idx];
    if (!cur) return;
    if (cur.who === rp.role) return;
    if (rp.spokenIdx === rp.idx) return;
    rp.spokenIdx = rp.idx;
    speakPartner();
  }

  function speakPartner() {
    var cur = DATA.dialogue[rp.idx];
    if (!cur) return;
    clearRPTimer();
    var pitch = cur.who === 'leo' ? 1.0 : 1.22;
    rp.speaking = true;
    speak(cur.en, {
      rate: 0.92,
      pitch: pitch,
      label: 'rp',
      onend: function () {
        rp.speaking = false;
        clearRPTimer();
        rp.timer = setTimeout(function () {
          rp.timer = null;
          advanceLine();
        }, 650);
      }
    });
  }

  function advanceLine() {
    clearRPTimer();
    rp.idx++;
    rp.hintOpen = false;
    rp.textOpen = false;
    rp.textVal = '';
    rp.fail = null;
    rp.error = '';
    rp.interim = '';
    rp.listening = false;
    rp.locked = false;
    if (rp.idx >= DATA.dialogue.length) {
      finishRoleplay();
      return;
    }
    renderChat();
    maybeAutoSpeak();
  }

  function finishRoleplay() {
    rp.finished = true;
    rp.idx = DATA.dialogue.length;
    var scores = [];
    for (var i = 0; i < DATA.dialogue.length; i++) {
      var ln = DATA.dialogue[i];
      if (ln.who !== rp.role) continue;
      var res = rp.resByLine[i];
      if (res && !res.skipped) scores.push(res.score);
    }
    var avg = scores.length ? Math.round(scores.reduce(function (a, b) { return a + b; }, 0) / scores.length) : 0;
    rp.avg = avg;
    var prev = state.roleplay[rp.role] || { done: false, avg: 0, at: null };
    state.roleplay[rp.role] = {
      done: true,
      avg: prev.done ? Math.max(prev.avg || 0, avg) : avg,
      at: new Date().toISOString()
    };
    save();
    updateHeader();
    renderChat();
    showToast('롤플레이 완주! 도장을 받았어요 🎖️');
  }

  function evaluateRoleplay(text) {
    var cur = DATA.dialogue[rp.idx];
    if (!cur) return;
    var res = M.scoreSentence(cur.en, text, { threshold: RP_THRESHOLD });
    rp.listening = false;
    rp.interim = '';
    rp.error = '';
    if (res.passed) {
      res.badge = res.score >= 90 ? 'Awesome!' : res.score >= 78 ? 'Natural!' : 'Great!';
      rp.resByLine[rp.idx] = res;
      rp.fail = null;
      rp.locked = true;
      rp.textOpen = false;
      rp.textVal = '';
      renderChat();
      clearRPTimer();
      rp.timer = setTimeout(function () {
        rp.timer = null;
        advanceLine();
      }, 1100);
    } else {
      rp.fail = { idx: rp.idx, result: res };
      renderChat();
    }
  }

  function onRPMic() {
    if (rp.locked) return;
    if (!SR) {
      rp.textOpen = true;
      rp.error = '이 브라우저에서는 마이크를 쓸 수 없어요. 아래에 직접 적어 주세요!';
      renderChat();
      return;
    }
    if (rp.listening) {
      abortListen('rp');
      rp.listening = false;
      rp.interim = '';
      renderChat();
      return;
    }
    stopSpeaking();
    clearRPTimer();
    rp.listening = true;
    rp.interim = '';
    rp.error = '';
    rp.fail = null;
    renderChat();
    activeListen['rp'] = listen({
      onInterim: function (text) {
        rp.interim = text;
        updateLive('#rpLive', text, '영어로 말해 보세요...');
      },
      onFinal: function (text) {
        delete activeListen['rp'];
        rp.listening = false;
        rp.interim = '';
        if (!text) {
          rp.error = '아무 말도 들리지 않았어요. 한 번 더 말해 볼까요?';
          renderChat();
          return;
        }
        evaluateRoleplay(text);
      },
      onError: function (code) {
        delete activeListen['rp'];
        if (code === 'aborted') return;
        rp.listening = false;
        rp.error = errMessage(code);
        renderChat();
      }
    });
  }

  function submitRPText() {
    if (rp.locked) return;
    var val = (rp.textVal || '').trim();
    if (!val) {
      rp.error = '영어 문장을 먼저 적어 주세요.';
      renderChat();
      return;
    }
    evaluateRoleplay(val);
  }

  function skipRoleplay() {
    if (rp.locked) return;
    var cur = DATA.dialogue[rp.idx];
    if (!cur) return;
    abortListen('rp');
    rp.listening = false;
    var skipped = M.scoreSentence(cur.en, '', { threshold: RP_THRESHOLD });
    skipped.skipped = true;
    rp.resByLine[rp.idx] = skipped;
    rp.fail = null;
    advanceLine();
  }

  /* free question handlers */
  function onFreeListen(qid) {
    var q = questionById(qid);
    if (!q) return;
    stopSpeaking();
    speak(q.en, { rate: 0.95, pitch: 1.08, label: 'q-' + qid });
  }

  function evaluateFree(qid, text) {
    var q = questionById(qid);
    var fr = frt(qid);
    fr.listening = false;
    fr.interim = '';
    fr.error = '';
    if (!text) {
      fr.error = '아무 말도 들리지 않았어요. 한 번 더 대답해 볼까요?';
      renderChat();
      return;
    }
    var ev = M.evaluateFreeAnswer(q, text);
    fr.result = ev;
    fr.textOpen = false;
    fr.textVal = '';
    fr.better = null;
    fr.betterSeq = (fr.betterSeq || 0) + 1;
    if (ev.cleared) {
      var prev = state.free[qid];
      if (!prev) {
        state.free[qid] = { text: ev.transcript, words: ev.wordCount, at: new Date().toISOString() };
        save();
        updateHeader();
        showToast('자유 질문 ' + q.no + '번 클리어! ✨');
      }
    }
    renderChat();
    requestBetterExpr(q, ev.transcript || text, fr);
  }

  /* 자유 질문 3개: /exec 가 연결돼 있으면 Gemini 로 '더 나은 표현'을 조용히 받아 온다.
     연결이 없거나 실패하면 아무 일도 없던 것처럼 기존 피드백만 남긴다 (오류 표시·콘솔 오류 없음). */
  function requestBetterExpr(q, answer, fr) {
    var url = readGasUrl();
    if (!url) return;
    var seq = fr.betterSeq;
    var body = JSON.stringify({ action: 'better_expr', question: q.en, answer: String(answer || '').trim() });
    aiPost(url, body).then(function (d) {
      if (fr.betterSeq !== seq) return;
      if (!d || d.ok !== true) return;
      var b = String(d.better || '').trim();
      if (!b) return;
      fr.better = { better: b, betterKo: String(d.better_ko || '').trim(), tip: String(d.tip || '').trim() };
      if (state.tab === 'chat' && state.rpMode === 'free') renderChat();
    }).catch(function () {});
  }

  function onFreeMic(qid) {
    var fr = frt(qid);
    if (!SR) {
      fr.textOpen = true;
      fr.error = '이 브라우저에서는 마이크를 쓸 수 없어요. 아래에 직접 적어 주세요!';
      renderChat();
      return;
    }
    if (fr.listening) {
      abortListen('free:' + qid);
      fr.listening = false;
      fr.interim = '';
      renderChat();
      return;
    }
    stopSpeaking();
    fr.listening = true;
    fr.interim = '';
    fr.error = '';
    fr.result = null;
    renderChat();
    activeListen['free:' + qid] = listen({
      onInterim: function (text) {
        fr.interim = text;
        updateLive('#freeLive-' + qid, text, '영어로 대답해 보세요...');
      },
      onFinal: function (text) {
        delete activeListen['free:' + qid];
        evaluateFree(qid, text);
      },
      onError: function (code) {
        delete activeListen['free:' + qid];
        if (code === 'aborted') return;
        fr.listening = false;
        fr.error = errMessage(code);
        renderChat();
      },
      maxMs: 12000
    });
  }

  function submitFreeText(qid) {
    var fr = frt(qid);
    var val = (fr.textVal || '').trim();
    if (!val) {
      fr.error = '영어로 대답을 먼저 적어 주세요.';
      renderChat();
      return;
    }
    evaluateFree(qid, val);
  }

  /* ──────────────────────────── AI 프리토킹 (Gemini · Apps Script 경유) ──────────────────────────── */
  var GAS_KEY_SHARED = 'taeho_gas_url';        // 생각노트(app.js)와 같은 열쇠 — 한 번 연결하면 둘 다 씀
  var GAS_KEY_LOCAL = 'taeho_english_gas_url';
  var GAS_URL_RE = /^https:\/\/script\.google\.com\/macros\/s\/[A-Za-z0-9_-]+\/exec(\?.*)?$/;
  var GAS_URL_ERR = '주소가 올바르지 않아요. https://script.google.com/macros/s/…/exec 형식으로 넣어 주세요.';
  var AI_GREETING = 'Hi, Taeho! Ready to explore the woods? Where do you want to go first?';
  var AI_GREETING_KO = '안녕, 태호! 숲에 갈 준비 됐어? 어디부터 가고 싶어?';
  var AI_TOPIC = 'Exploring the New Village! — a cozy village and the woods';
  var AI_TIMEOUT_MS = 30000;
  var AI_SCENARIO_DEFAULT = 'woods';
  var SPEAKER_KEY = 'taeho-english-speaker';
  var CUSTOM_SCENARIOS_KEY = 'taeho-english-custom-scenarios';
  var CUSTOM_SCENARIO_MAX = 10;
  var SPEAKERS = [
    { id: 'taeho', label: '태호', initial: '태' },
    { id: 'mom', label: '엄마', initial: '엄' },
    { id: 'dad', label: '아빠', initial: '아' }
  ];
  var AI_PATTERNS = [
    { label: 'Do you want to ...?', sentence: 'Do you want to go to the woods?', ko: '우리 숲에 갈래?' },
    { label: "Let's ...!", sentence: "Let's check the map first!", ko: '지도부터 먼저 보자!' },
    { label: 'What should we ...?', sentence: 'What should we bring today?', ko: '오늘 뭐 챙길까?' },
    { label: 'We should ... before ...', sentence: 'We should go home before five.', ko: '5시 전에 집에 가야 해.' }
  ];

  /* ──────────────────────────── v5 · ⭐ 나만의 표현 저장장 ──────────────────────────── */
  function readSavedExprs() {
    try {
      var raw = window.localStorage.getItem(SAVED_KEY);
      if (!raw) return [];
      var arr = JSON.parse(raw);
      if (!Array.isArray(arr)) return [];
      var out = [];
      for (var i = 0; i < arr.length; i++) {
        var it = arr[i] || {};
        var en = String(it.en || '').trim();
        if (!en) continue;
        out.push({
          id: String(it.id || ('sx_' + i)),
          en: en,
          ko: String(it.ko || '').trim(),
          who: (it.who === 'mom' || it.who === 'dad' || it.who === 'taeho') ? it.who : 'taeho',
          src: String(it.src || '').trim(),
          at: it.at || null
        });
      }
      return out;
    } catch (e) { return []; }
  }
  var savedExprs = readSavedExprs();
  var savedFilter = 'all';

  function saveSavedExprs() {
    try { window.localStorage.setItem(SAVED_KEY, JSON.stringify(savedExprs)); } catch (e) {}
  }
  function isExprSaved(en, who) {
    var key = String(en || '').trim().toLowerCase();
    var w = (who === 'mom' || who === 'dad' || who === 'taeho') ? who : (ai.speaker || 'taeho');
    if (!key) return false;
    for (var i = 0; i < savedExprs.length; i++) {
      if (savedExprs[i].who === w && String(savedExprs[i].en || '').trim().toLowerCase() === key) return true;
    }
    return false;
  }
  function toggleSavedExpr(item) {
    var en = String(item && item.en || '').trim();
    if (!en) return;
    var who = (item.who === 'mom' || item.who === 'dad' || item.who === 'taeho') ? item.who : (ai.speaker || 'taeho');
    var key = en.toLowerCase();
    var hit = -1;
    for (var i = 0; i < savedExprs.length; i++) {
      if (savedExprs[i].who === who && String(savedExprs[i].en || '').trim().toLowerCase() === key) { hit = i; break; }
    }
    if (hit >= 0) {
      savedExprs.splice(hit, 1);
      saveSavedExprs();
      showToast('저장한 표현을 지웠어요');
    } else {
      savedExprs.unshift({
        id: 'sx_' + Date.now().toString(36) + Math.floor(Math.random() * 10000).toString(36),
        en: en,
        ko: String(item.ko || '').trim(),
        who: who,
        src: String(item.src || '').trim(),
        at: new Date().toISOString()
      });
      saveSavedExprs();
      showToast('⭐ 표현을 저장했어요! 도장·기록에서 다시 들어요');
    }
  }
  function savedFiltered() {
    if (savedFilter === 'all') return savedExprs;
    return savedExprs.filter(function (x) { return x.who === savedFilter; });
  }
  function savedBookHTML() {
    var list = savedFiltered();
    var h = '';
    h += '<div class="card saved-card" id="savedCard">';
    h += '<div class="prog-head"><span class="prog-ico">⭐</span><span class="prog-title">나만의 표현 저장장</span><span class="prog-count">' + savedExprs.length + '개</span></div>';
    h += '<div class="saved-filters" role="group" aria-label="누구의 표현인지 고르기">';
    var fs = [{ id: 'all', label: '전체' }, { id: 'taeho', label: '태호' }, { id: 'mom', label: '엄마' }, { id: 'dad', label: '아빠' }];
    for (var f = 0; f < fs.length; f++) {
      var on = savedFilter === fs[f].id;
      h += '<button type="button" class="saved-filter' + (on ? ' on' : '') + '" data-action="saved-filter" data-who="' + fs[f].id + '" aria-pressed="' + on + '">' + fs[f].label + '</button>';
    }
    h += '</div>';
    if (!savedExprs.length) {
      h += '<p class="saved-empty">아직 저장한 표현이 없어요.<br>💡 <b>더 나은 표현</b> 카드나 📊 피드백의 <b>⭐</b>를 눌러 모아 보세요!</p>';
    } else if (!list.length) {
      h += '<p class="saved-empty">' + esc(speakerLabel(savedFilter)) + '가 저장한 표현은 아직 없어요.</p>';
    } else {
      h += '<div class="saved-list">';
      for (var i = 0; i < list.length; i++) {
        var it = list[i];
        h += '<div class="saved-row" data-id="' + esc(it.id) + '">';
        h += '<div class="saved-text">';
        h += '<b class="saved-en">' + esc(it.en) + '</b>';
        if (it.ko) h += '<span class="saved-ko">' + esc(it.ko) + '</span>';
        h += '<span class="saved-meta"><em class="saved-who">' + esc(speakerLabel(it.who)) + '</em>' + (it.src ? ' · ' + esc(it.src) : '') + ' · 0.85x</span>';
        h += '</div>';
        h += '<div class="saved-btns">';
        h += '<button type="button" class="mini-btn saved-listen" data-action="saved-listen" data-id="' + esc(it.id) + '" data-speak="saved-' + esc(it.id) + '">🔊 듣기</button>';
        h += '<button type="button" class="saved-del" data-action="saved-del" data-id="' + esc(it.id) + '" aria-label="표현 삭제">✕</button>';
        h += '</div></div>';
      }
      h += '</div>';
    }
    h += '</div>';
    return h;
  }

  /* ──────────────────────────── v5 · 🐢 AI 음성 속도 ──────────────────────────── */
  function readAiRate() {
    try {
      var v = parseFloat(window.localStorage.getItem(AI_RATE_KEY));
      if (v === 0.75 || v === 0.95) return v;
    } catch (e) {}
    return 0.95;
  }
  var aiRate = readAiRate();
  function saveAiRate() {
    try { window.localStorage.setItem(AI_RATE_KEY, String(aiRate)); } catch (e) {}
  }

  /* ──────────────────────────── v5 · 🏆 가족 이번 주 기록판 (ISO 주차) ──────────────────────────── */
  function isoWeekInfo(d) {
    var t = new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()));
    var day = t.getUTCDay() || 7;
    t.setUTCDate(t.getUTCDate() + 4 - day);
    var yearStart = new Date(Date.UTC(t.getUTCFullYear(), 0, 1));
    var weekNo = Math.ceil((((t - yearStart) / 86400000) + 1) / 7);
    var key = t.getUTCFullYear() + '-W' + (weekNo < 10 ? '0' : '') + weekNo;
    var mon = new Date(d.getFullYear(), d.getMonth(), d.getDate());
    var dow = mon.getDay() || 7;
    mon.setDate(mon.getDate() - dow + 1);
    var sun = new Date(mon.getFullYear(), mon.getMonth(), mon.getDate() + 6);
    function md(x) { return (x.getMonth() + 1) + '.' + x.getDate(); }
    return { key: key, range: md(mon) + ' ~ ' + md(sun) };
  }
  function emptyFamilyStats() {
    return {
      taeho: { msgs: 0, scenarios: [], feedback: 0 },
      mom: { msgs: 0, scenarios: [], feedback: 0 },
      dad: { msgs: 0, scenarios: [], feedback: 0 }
    };
  }
  function readFamily() {
    var wk = isoWeekInfo(new Date()).key;
    try {
      var raw = window.localStorage.getItem(FAMILY_KEY);
      if (raw) {
        var f = JSON.parse(raw);
        if (f && f.week === wk && f.stats && typeof f.stats === 'object') {
          var out = { week: wk, stats: emptyFamilyStats() };
          ['taeho', 'mom', 'dad'].forEach(function (id) {
            var s = f.stats[id] || {};
            out.stats[id] = {
              msgs: Math.max(0, parseInt(s.msgs, 10) || 0),
              scenarios: Array.isArray(s.scenarios) ? s.scenarios.slice(0, 40) : [],
              feedback: Math.max(0, parseInt(s.feedback, 10) || 0)
            };
          });
          return out;
        }
      }
    } catch (e) {}
    return { week: wk, stats: emptyFamilyStats() };
  }
  var family = readFamily();
  function saveFamily() {
    try { window.localStorage.setItem(FAMILY_KEY, JSON.stringify(family)); } catch (e) {}
  }
  function familyBump(kind, extra, whoOpt) {
    var wk = isoWeekInfo(new Date()).key;
    if (!family || family.week !== wk) family = { week: wk, stats: emptyFamilyStats() };
    var who = (whoOpt === 'mom' || whoOpt === 'dad' || whoOpt === 'taeho') ? whoOpt : (ai.speaker || 'taeho');
    var st = family.stats[who] || (family.stats[who] = { msgs: 0, scenarios: [], feedback: 0 });
    if (kind === 'msg') st.msgs += 1;
    else if (kind === 'scenario' && extra) { if (st.scenarios.indexOf(extra) < 0) st.scenarios.push(String(extra)); }
    else if (kind === 'feedback') st.feedback += 1;
    saveFamily();
  }
  function familyCardHTML() {
    var info = isoWeekInfo(new Date());
    if (!family || family.week !== info.key) family = { week: info.key, stats: emptyFamilyStats() };
    var rows = SPEAKERS.map(function (sp) {
      var st = family.stats[sp.id] || { msgs: 0, scenarios: [], feedback: 0 };
      return { id: sp.id, label: sp.label, initial: sp.initial, msgs: st.msgs || 0, scenarios: (st.scenarios || []).length, feedback: st.feedback || 0 };
    });
    var total = 0, maxMsgs = 0;
    for (var i = 0; i < rows.length; i++) {
      total += rows[i].msgs + rows[i].scenarios + rows[i].feedback;
      if (rows[i].msgs > maxMsgs) maxMsgs = rows[i].msgs;
    }
    var ranked = rows.slice().sort(function (a, b) {
      return (b.msgs - a.msgs) || (b.scenarios - a.scenarios) || (b.feedback - a.feedback);
    });
    var h = '';
    h += '<div class="card family-card" id="familyCard">';
    h += '<div class="prog-head"><span class="prog-ico">🏆</span><span class="prog-title">가족 이번 주 기록판</span><span class="family-week">' + esc(info.key + ' · ' + info.range) + '</span></div>';
    if (total === 0) h += '<p class="family-empty">이번 주 첫 기록을 만들어 보자! 🤖 AI 프리토킹에서 영어로 한마디 하면 여기에 쌓여요.</p>';
    h += '<div class="family-rows">';
    for (var j = 0; j < ranked.length; j++) {
      var row = ranked[j];
      var rk = j + 1;
      var pct = maxMsgs > 0 ? Math.round(100 * row.msgs / maxMsgs) : 0;
      h += '<div class="family-row' + (rk === 1 && total > 0 ? ' lead' : '') + '" data-who="' + row.id + '">';
      h += '<span class="ava ' + (row.id === 'taeho' ? 'ava-tae' : 'ava-leo') + '">' + esc(row.initial) + '</span>';
      h += '<div class="family-main">';
      h += '<div class="family-top"><b class="family-name">' + esc(row.label) + '</b>' + (total > 0 ? '<span class="family-badge">' + (rk === 1 ? '🔥 1위!' : rk + '위') + '</span>' : '') + '</div>';
      h += '<div class="family-bar"><i style="width:' + pct + '%"></i></div>';
      h += '<div class="family-detail">AI 메시지 <b>' + row.msgs + '</b>개 · 상황 <b>' + row.scenarios + '</b>개 · 피드백 <b>' + row.feedback + '</b>회</div>';
      h += '</div></div>';
    }
    h += '</div>';
    h += '<p class="family-note">월요일~일요일 한 주 동안 태호·엄마·아빠가 AI 프리토킹에서 말한 기록이에요. 매주 월요일에 새로 시작!</p>';
    h += '</div>';
    return h;
  }

  /* ──────────────────────────── v6 · 🐾 움직이는 오리지널 말랑이 친구들 4종 ──────────────────────────── */
  var BUDDIES = [
    { id: 'jelly', name: '젤리', pitch: 1.22 },
    { id: 'mongle', name: '몽글', pitch: 1.18 },
    { id: 'minibot', name: '미니봇', pitch: 0.96 },
    { id: 'leo', name: '레오', pitch: 1.0 }
  ];
  function readBuddyId() {
    try {
      var v = window.localStorage.getItem(BUDDY_KEY);
      if (v === 'jelly' || v === 'mongle' || v === 'minibot' || v === 'leo') return v;
    } catch (e) {}
    return 'leo';
  }
  var buddyId = readBuddyId();
  function saveBuddyId() { try { window.localStorage.setItem(BUDDY_KEY, buddyId); } catch (e) {} }
  function currentBuddy() {
    for (var i = 0; i < BUDDIES.length; i++) if (BUDDIES[i].id === buddyId) return BUDDIES[i];
    return BUDDIES[3];
  }
  function buddyPitch() { return currentBuddy().pitch; }

  function buddySVG(id) {
    var open = '<svg class="buddy-svg" viewBox="0 0 110 110" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">';
    var defs = '', body = '';
    if (id === 'jelly') {
      defs = '<defs><radialGradient id="bdgJelly" cx="35%" cy="28%" r="80%"><stop offset="0" stop-color="#E4D2FF"/><stop offset=".55" stop-color="#B48CFF"/><stop offset="1" stop-color="#8455E8"/></radialGradient></defs>';
      body =
        '<path class="bd-body" d="M55 14 C79 14 95 34 95 60 C95 82 79 96 55 96 C31 96 15 82 15 60 C15 34 31 14 55 14 Z" fill="url(#bdgJelly)"/>' +
        '<ellipse cx="36" cy="36" rx="12" ry="7" fill="#FFFFFF" opacity=".42" transform="rotate(-24 36 36)"/>' +
        '<circle class="bd-cheek" cx="28" cy="69" r="6.5" fill="#FF9EC4" opacity=".65"/>' +
        '<circle class="bd-cheek" cx="82" cy="69" r="6.5" fill="#FF9EC4" opacity=".65"/>' +
        '<g class="bd-eye"><ellipse cx="42" cy="56" rx="8.5" ry="9.5" fill="#FFFFFF"/><circle class="bd-pupil" cx="43" cy="57" r="4.6" fill="#33205E"/><circle cx="44.5" cy="55" r="1.6" fill="#FFFFFF"/></g>' +
        '<g class="bd-eye"><ellipse cx="68" cy="56" rx="8.5" ry="9.5" fill="#FFFFFF"/><circle class="bd-pupil" cx="67" cy="57" r="4.6" fill="#33205E"/><circle cx="68.5" cy="55" r="1.6" fill="#FFFFFF"/></g>' +
        '<ellipse class="bd-mouth" cx="55" cy="74" rx="7.5" ry="5" fill="#4A2A7A"/>';
    } else if (id === 'mongle') {
      defs = '<defs><radialGradient id="bdgMongle" cx="38%" cy="30%" r="80%"><stop offset="0" stop-color="#FFE3EE"/><stop offset=".6" stop-color="#FFB4CE"/><stop offset="1" stop-color="#F883AE"/></radialGradient></defs>';
      body =
        '<path class="bd-body" d="M26 88 C12 88 8 74 16 66 C10 54 20 40 34 42 C38 28 56 22 66 32 C78 22 96 32 94 48 C104 56 102 76 88 82 C86 94 68 98 58 90 C48 96 34 96 26 88 Z" fill="url(#bdgMongle)"/>' +
        '<path class="bd-star" d="M55 8 L58.5 16.5 L67.5 17.3 L60.7 23.1 L62.7 31.8 L55 27.1 L47.3 31.8 L49.3 23.1 L42.5 17.3 L51.5 16.5 Z" fill="#FFD75E" stroke="#F2B93B" stroke-width="1.3" stroke-linejoin="round"/>' +
        '<circle class="bd-cheek" cx="27" cy="66" r="6" fill="#FF6F9E" opacity=".5"/>' +
        '<circle class="bd-cheek" cx="83" cy="66" r="6" fill="#FF6F9E" opacity=".5"/>' +
        '<g class="bd-eye"><ellipse cx="42" cy="56" rx="8" ry="9" fill="#FFFFFF"/><circle class="bd-pupil" cx="43" cy="57" r="4.3" fill="#7A2148"/><circle cx="44.5" cy="55" r="1.5" fill="#FFFFFF"/></g>' +
        '<g class="bd-eye"><ellipse cx="68" cy="56" rx="8" ry="9" fill="#FFFFFF"/><circle class="bd-pupil" cx="67" cy="57" r="4.3" fill="#7A2148"/><circle cx="68.5" cy="55" r="1.5" fill="#FFFFFF"/></g>' +
        '<ellipse class="bd-mouth" cx="55" cy="72" rx="6.5" ry="4.5" fill="#7A2148"/>';
    } else if (id === 'minibot') {
      defs = '<defs><linearGradient id="bdgBot" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#BDF7E1"/><stop offset="1" stop-color="#52CFA6"/></linearGradient></defs>';
      body =
        '<rect x="52.5" y="18" width="5" height="14" rx="2.5" fill="#3E9E82"/>' +
        '<circle class="bd-antenna" cx="55" cy="15" r="6" fill="#FFC84D" stroke="#E8A62E" stroke-width="1.5"/>' +
        '<rect x="8" y="50" width="8" height="20" rx="4" fill="#3E9E82"/>' +
        '<rect x="94" y="50" width="8" height="20" rx="4" fill="#3E9E82"/>' +
        '<rect class="bd-body" x="16" y="28" width="78" height="66" rx="20" fill="url(#bdgBot)" stroke="#2E8E73" stroke-width="2"/>' +
        '<rect x="26" y="40" width="58" height="42" rx="13" fill="#F4FFFA" stroke="#8FDCC3" stroke-width="1.5"/>' +
        '<circle class="bd-cheek" cx="34" cy="70" r="5" fill="#FF9FBE" opacity=".55"/>' +
        '<circle class="bd-cheek" cx="76" cy="70" r="5" fill="#FF9FBE" opacity=".55"/>' +
        '<g class="bd-eye"><circle cx="43" cy="56" r="6.2" fill="#1F6F5C"/><circle cx="45" cy="54" r="1.8" fill="#FFFFFF"/></g>' +
        '<g class="bd-eye"><circle cx="67" cy="56" r="6.2" fill="#1F6F5C"/><circle cx="69" cy="54" r="1.8" fill="#FFFFFF"/></g>' +
        '<ellipse class="bd-mouth" cx="55" cy="69" rx="8" ry="4.2" fill="#1F6F5C"/>';
    } else {
      defs = '<defs><radialGradient id="bdgLeo" cx="40%" cy="30%" r="80%"><stop offset="0" stop-color="#FFF6DE"/><stop offset=".65" stop-color="#FFE3AC"/><stop offset="1" stop-color="#F2C276"/></radialGradient></defs>';
      body =
        '<path d="M24 34 C16 24 20 10 34 12 C40 13 43 18 44 24 Z" fill="#4E8B68"/>' +
        '<path d="M86 34 C94 24 90 10 76 12 C70 13 67 18 66 24 Z" fill="#3F7A5B"/>' +
        '<path d="M50 22 C48 10 58 4 66 6 C64 14 68 18 72 22 Z" fill="#5E9E79"/>' +
        '<circle class="bd-body" cx="55" cy="60" r="35" fill="url(#bdgLeo)" stroke="#D8A85B" stroke-width="1.6"/>' +
        '<circle class="bd-cheek" cx="31" cy="68" r="6" fill="#FF8F8F" opacity=".45"/>' +
        '<circle class="bd-cheek" cx="79" cy="68" r="6" fill="#FF8F8F" opacity=".45"/>' +
        '<g class="bd-eye"><ellipse cx="43" cy="57" rx="7.5" ry="8.5" fill="#FFFFFF"/><circle class="bd-pupil" cx="44" cy="58" r="4.2" fill="#2A3A2E"/><circle cx="45.5" cy="56" r="1.5" fill="#FFFFFF"/></g>' +
        '<g class="bd-eye"><ellipse cx="67" cy="57" rx="7.5" ry="8.5" fill="#FFFFFF"/><circle class="bd-pupil" cx="66" cy="58" r="4.2" fill="#2A3A2E"/><circle cx="67.5" cy="56" r="1.5" fill="#FFFFFF"/></g>' +
        '<ellipse class="bd-mouth" cx="55" cy="72" rx="6.5" ry="4.5" fill="#6B4A2A"/>';
    }
    return open + defs + body + '</svg>';
  }

  function buddyStageHTML() {
    var b = currentBuddy();
    var h = '';
    h += '<div class="buddy-box">';
    h += '<button type="button" class="buddy buddy--' + b.id + '" data-action="buddy-replay" aria-label="' + esc(b.name) + ' — 마지막 대답 다시 듣기">';
    h += buddySVG(b.id);
    h += '<span class="buddy-dots" aria-hidden="true"><i></i><i></i><i></i></span>';
    h += '</button>';
    h += '<div class="buddy-side">';
    h += '<div class="buddy-name-row"><b class="buddy-name">' + esc(b.name) + '</b><span class="buddy-role">말랑이 친구</span></div>';
    h += '<div class="buddy-hint">누르면 마지막 대답을 다시 들려줘요 🐾</div>';
    h += '<div class="buddy-picker" role="group" aria-label="말랑이 친구 고르기">';
    for (var i = 0; i < BUDDIES.length; i++) {
      var x = BUDDIES[i];
      var on = x.id === b.id;
      h += '<button type="button" class="buddy-pick' + (on ? ' on' : '') + '" data-action="buddy-pick" data-id="' + x.id + '" aria-pressed="' + on + '">' + esc(x.name) + '</button>';
    }
    h += '</div></div></div>';
    h += '<div class="ai-rate-row">';
    h += '<span class="ai-rate-label">🐢 AI 목소리</span>';
    h += '<div class="ai-rate-seg" role="group" aria-label="AI 목소리 속도">';
    h += '<button type="button" class="ai-rate-btn' + (aiRate === 0.75 ? ' on' : '') + '" data-action="ai-rate" data-rate="0.75" aria-pressed="' + (aiRate === 0.75) + '">🐢 천천히 (0.75x)</button>';
    h += '<button type="button" class="ai-rate-btn' + (aiRate === 0.95 ? ' on' : '') + '" data-action="ai-rate" data-rate="0.95" aria-pressed="' + (aiRate === 0.95) + '">보통 (0.95x)</button>';
    h += '</div></div>';
    return h;
  }

  function syncBuddy() {
    var el = document.querySelector('.buddy');
    if (!el) return;
    el.classList.toggle('is-speaking', !!(tts.speaking && /^ai-/.test(tts.label)));
    el.classList.toggle('is-thinking', !!(ai.busy || ai.reviewLoading));
  }

  function readSpeaker() {
    try {
      var s = window.localStorage.getItem(SPEAKER_KEY);
      if (s === 'taeho' || s === 'mom' || s === 'dad') return s;
    } catch (e) {}
    return 'taeho';
  }
  function speakerInfo(id) {
    var sid = id || ai.speaker;
    for (var i = 0; i < SPEAKERS.length; i++) if (SPEAKERS[i].id === sid) return SPEAKERS[i];
    return SPEAKERS[0];
  }
  function speakerLabel(id) { return speakerInfo(id).label; }
  function speakerInitial(id) { return speakerInfo(id).initial; }

  var ai = {
    messages: [],
    scenario: AI_SCENARIO_DEFAULT,
    customList: [],
    customOpen: false,
    customSituation: '',
    customRole: '',
    customError: '',
    speaker: readSpeaker(),
    threads: {},
    hintIdx: -1,
    busy: false,
    listening: false,
    interim: '',
    error: '',
    textVal: '',
    reviewOpen: false,
    reviewLoading: false,
    review: null,
    reviewError: '',
    urlInput: '',
    connecting: false,
    connectError: '',
    hasKey: true,
    statusChecked: false,
    greetingSpoken: false
  };
  ai.customList = readCustomScenarios();

  function readCustomScenarios() {
    try {
      var raw = window.localStorage.getItem(CUSTOM_SCENARIOS_KEY);
      if (!raw) return [];
      var arr = JSON.parse(raw);
      if (!Array.isArray(arr)) return [];
      var out = [];
      for (var i = 0; i < arr.length; i++) {
        var c = arr[i] || {};
        if (!c.id || !c.label) continue;
        c.custom = true;
        out.push(c);
      }
      return out;
    } catch (e) { return []; }
  }
  function saveCustomScenarios() {
    try { window.localStorage.setItem(CUSTOM_SCENARIOS_KEY, JSON.stringify(ai.customList || [])); } catch (e) {}
  }
  function customInitial(role) {
    var r = String(role || '').trim();
    if (!r) return 'AI';
    return r.charAt(0).toUpperCase();
  }
  function makeCustomScenario(situation, role) {
    var sit = String(situation || '').trim();
    var rl = String(role || '').trim() || '친구';
    var id = 'custom_' + Date.now().toString(36) + Math.floor(Math.random() * 1000);
    return {
      id: id,
      custom: true,
      label: sit,
      situation: sit,
      partnerName: rl,
      partnerRole: rl,
      partnerInitial: customInitial(rl),
      opening: "Ready! Let's start our roleplay: " + sit + '!',
      openingKo: '준비됐어! 우리 역할극을 시작해 보자: ' + sit + '!',
      topic: sit,
      starters: []
    };
  }

  /* ── 상황별 프리토킹 (data.js → aiScenarios 8가지 + 직접 만든 상황) ── */
  function aiBuiltinScenarios() {
    return (DATA && DATA.aiScenarios && DATA.aiScenarios.length) ? DATA.aiScenarios : [];
  }
  function aiScenarioList() {
    var out = aiBuiltinScenarios().slice();
    var cs = ai.customList || [];
    for (var i = 0; i < cs.length; i++) out.push(cs[i]);
    return out;
  }
  function aiScenario() {
    var list = aiScenarioList();
    for (var i = 0; i < list.length; i++) if (list[i].id === ai.scenario) return list[i];
    var bi = aiBuiltinScenarios();
    return bi.length ? bi[0] : null;
  }
  function aiGreeting() { var sc = aiScenario(); return sc ? sc.opening : AI_GREETING; }
  function aiGreetingKo() { var sc = aiScenario(); return sc ? (sc.openingKo || '') : AI_GREETING_KO; }
  /* 엄마·아빠는 'Hi, Taeho!' 대신 'Hi!'로 시작하는 여행·실생활 영어 연습 */
  function speakerGreeting() {
    var g = aiGreeting();
    if (ai.speaker === 'taeho') return g;
    return g.replace(/^(Hi|Hey|Hello), Taeho!/, function (m, w) { return w + '!'; });
  }
  function speakerGreetingKo() {
    var ko = aiGreetingKo();
    if (ai.speaker === 'taeho') return ko;
    return ko.replace(/,?\s*태호!?/g, '').replace(/^\s+/, '').replace(/^안녕,/, '안녕하세요,');
  }
  function aiPartnerName() { var sc = aiScenario(); return sc ? (sc.partnerName || '레오 Leo') : '레오 Leo'; }
  function aiPartnerInitial() { var sc = aiScenario(); return sc ? (sc.partnerInitial || '레') : '레'; }
  function aiTopic() { var sc = aiScenario(); return sc ? (sc.topic || AI_TOPIC) : AI_TOPIC; }
  function aiTypingLabel() {
    var sc = aiScenario();
    if (!sc || sc.id === AI_SCENARIO_DEFAULT) return '레오가 생각하는 중...';
    return (sc.partnerName || '레오 Leo') + '가 생각하는 중...';
  }
  function aiStarters() {
    var sc = aiScenario();
    if (sc && sc.starters && sc.starters.length) {
      var out = [];
      for (var i = 0; i < sc.starters.length; i++) {
        var s = sc.starters[i] || {};
        var text = String(s.text || '').trim();
        if (!text) continue;
        out.push({ label: text, sentence: String(s.say || text).trim(), ko: String(s.ko || '').trim() });
      }
      if (out.length) return out;
    }
    return AI_PATTERNS;
  }

  function aiSeed() {
    ai.messages = [{ role: 'leo', text: speakerGreeting(), ko: speakerGreetingKo(), better: '', betterKo: '', tip: '', patterns: [], koOpen: false, greet: true }];
    ai.hintIdx = -1;
    ai.busy = false;
    ai.listening = false;
    ai.interim = '';
    ai.error = '';
    ai.textVal = '';
    ai.greetingSpoken = false;
    ai.reviewOpen = false;
    ai.reviewLoading = false;
    ai.review = null;
    ai.reviewError = '';
  }

  function aiUserCount() {
    var n = 0;
    for (var i = 0; i < ai.messages.length; i++) if (ai.messages[i].role !== 'leo') n++;
    return n;
  }

  function aiCustomStart() {
    var sit = String(ai.customSituation || '').trim();
    var role = String(ai.customRole || '').trim();
    if (!sit) {
      ai.customError = '어떤 상황인지 먼저 적어 주세요.';
      renderChat();
      return;
    }
    if (sit.length > 80) sit = sit.slice(0, 80);
    if (role.length > 40) role = role.slice(0, 40);
    var sc = makeCustomScenario(sit, role);
    ai.customList.push(sc);
    while (ai.customList.length > CUSTOM_SCENARIO_MAX) ai.customList.shift();
    saveCustomScenarios();
    ai.customOpen = false;
    ai.customError = '';
    ai.customSituation = '';
    ai.customRole = '';
    ai.scenario = sc.id;
    ai.threads = {};
    aiSeed();
    renderChat();
    aiGreetSpeak();
    showToast('직접 만든 상황으로 시작해요! ✨');
    familyBump('scenario', sc.id);
  }

  function aiCustomDelete(scId) {
    var next = [];
    var wasActive = (ai.scenario === scId);
    for (var i = 0; i < ai.customList.length; i++) if (ai.customList[i].id !== scId) next.push(ai.customList[i]);
    ai.customList = next;
    saveCustomScenarios();
    if (wasActive) {
      ai.scenario = AI_SCENARIO_DEFAULT;
      ai.threads = {};
      aiSeed();
    }
    renderChat();
    showToast(wasActive ? '상황을 지우고 숲 탐험으로 돌아왔어요!' : '상황을 지웠어요!');
  }

  function aiReviewErrorText(d) {
    var code = d && d.error ? String(d.error) : '';
    if (code === 'missing_api_key') {
      return 'GEMINI_API_KEY가 아직 없어요. 엄빠가 Apps Script → 프로젝트 설정 → 스크립트 속성에 GEMINI_API_KEY를 넣고 다시 배포해 주세요.';
    }
    if (code === 'gemini_http_error') {
      return 'AI가 피드백을 정리하지 못했어요 (HTTP ' + (d.status || '?') + '). 잠시 뒤 다시 눌러 볼까요?';
    }
    if (code === 'UNKNOWN_ACTION' || code === 'unknown_action') {
      return '지금 연결된 Apps Script가 예전 버전이에요. 새 Code.gs를 붙여넣고 다시 배포하면 피드백을 볼 수 있어요!';
    }
    if (code === 'history_required') return '아직 나눈 대화가 없어요. 먼저 한마디 해 볼까요?';
    if (code === 'review_empty') return '피드백을 정리하지 못했어요. 다시 한 번 눌러 볼까요?';
    if (d && d.message && code !== 'UNKNOWN_ACTION') return String(d.message);
    return '피드백을 받지 못했어요. 잠시 뒤 다시 눌러 볼까요?';
  }

  function aiOpenReview() {
    var url = readGasUrl();
    if (!url) { showToast('AI 피드백은 연결 후에 볼 수 있어요!'); return; }
    var sp = ai.speaker;
    var hist = [];
    for (var i = 0; i < ai.messages.length; i++) {
      var m = ai.messages[i];
      if (!m || !m.text || m.greet) continue;
      hist.push({ role: m.role === 'leo' ? 'leo' : 'taeho', text: String(m.text).slice(0, 400) });
    }
    hist = hist.slice(-24);
    var sc = aiScenario();
    var body = JSON.stringify({
      action: 'chat_review',
      history: hist,
      scenario_label: sc ? (sc.custom ? (sc.situation || sc.label) : sc.label) : '',
      partner_role: sc ? sc.partnerRole : '',
      speaker: speakerLabel(sp)
    });
    ai.reviewOpen = true;
    ai.reviewLoading = true;
    ai.review = null;
    ai.reviewError = '';
    renderChat();
    aiPost(url, body).then(function (d) {
      if (ai.speaker !== sp) return;
      ai.reviewLoading = false;
      if (!d || d.ok !== true) {
        ai.reviewError = aiReviewErrorText(d);
        renderChat();
        return;
      }
      var good = [], improve = [], recs = [];
      var k;
      if (Array.isArray(d.good)) for (k = 0; k < d.good.length; k++) if (String(d.good[k] || '').trim()) good.push(String(d.good[k]).trim());
      if (Array.isArray(d.improve)) for (k = 0; k < d.improve.length; k++) if (String(d.improve[k] || '').trim()) improve.push(String(d.improve[k]).trim());
      if (Array.isArray(d.recommended)) {
        for (k = 0; k < d.recommended.length; k++) {
          var it = d.recommended[k] || {};
          var en = String(it.en || '').trim();
          if (en) recs.push({ en: en, ko: String(it.ko || '').trim() });
        }
      }
      ai.review = { good: good, improve: improve, recommended: recs, summary: String(d.summary || '').trim(), who: sp };
      familyBump('feedback', null, sp);
      renderChat();
    }).catch(function (err) {
      if (ai.speaker !== sp) return;
      ai.reviewLoading = false;
      var em = err && err.message ? String(err.message) : '';
      if (em === 'TIMEOUT' || em === 'AbortError') {
        ai.reviewError = '피드백을 정리하는 시간이 너무 오래 걸려요. 잠시 뒤 다시 눌러 볼까요?';
      } else if (em.indexOf('HTTP_') === 0) {
        ai.reviewError = 'AI에게 연결하지 못했어요 (' + em.replace('HTTP_', 'HTTP ') + '). 잠시 뒤 다시 눌러 볼까요?';
      } else {
        ai.reviewError = '피드백을 받지 못했어요. 인터넷 연결을 확인하고 다시 눌러 볼까요.';
      }
      renderChat();
    });
  }

  function aiResetConversation() {
    stopSpeaking();
    abortListen('ai');
    clearListeningFlags();
    aiSeed();
    renderChat();
    aiGreetSpeak();
  }

  /* 사용자별 대화 보관: 태호 · 엄마 · 아빠가 서로 다른 대화를 이어 간다. */
  function aiSaveThread(sp) {
    ai.threads[sp] = { messages: ai.messages, hintIdx: ai.hintIdx, greetingSpoken: ai.greetingSpoken };
  }
  function aiSwitchSpeaker(sp) {
    if (sp === ai.speaker) return false;
    aiSaveThread(ai.speaker);
    ai.speaker = sp;
    try { window.localStorage.setItem(SPEAKER_KEY, sp); } catch (e) {}
    var t = ai.threads[sp];
    if (t) {
      ai.messages = t.messages;
      ai.hintIdx = t.hintIdx;
      ai.greetingSpoken = t.greetingSpoken;
      ai.textVal = '';
      ai.error = '';
      ai.busy = false;
      ai.reviewOpen = false;
      ai.reviewLoading = false;
      ai.review = null;
      ai.reviewError = '';
    } else {
      aiSeed();
    }
    return true;
  }

  function readGasUrl() {
    try {
      var shared = window.localStorage.getItem(GAS_KEY_SHARED);
      if (shared && shared.trim()) return shared.trim();
    } catch (e) {}
    try {
      var local = window.localStorage.getItem(GAS_KEY_LOCAL);
      if (local && local.trim()) return local.trim();
    } catch (e) {}
    return '';
  }
  function saveGasUrl(url) {
    try { window.localStorage.setItem(GAS_KEY_SHARED, url); } catch (e) {}
    try { window.localStorage.setItem(GAS_KEY_LOCAL, url); } catch (e) {}
  }

  function aiGreetSpeak() {
    if (state.tab !== 'chat' || state.rpMode !== 'ai') return;
    if (!readGasUrl()) return;
    aiCheckKey();
    if (ai.greetingSpoken) return;
    ai.greetingSpoken = true;
    speak(speakerGreeting(), { rate: aiRate, pitch: buddyPitch(), label: 'ai-0' });
  }

  function aiCheckKey() {
    if (ai.statusChecked) return;
    var url = readGasUrl();
    if (!url) return;
    ai.statusChecked = true;
    aiFetchStatus(url).then(function (d) {
      if (!d || !d.ok) return;
      var nowHas = !!d.hasKey;
      if (nowHas !== ai.hasKey) {
        ai.hasKey = nowHas;
        renderChat();
      }
    }).catch(function () {});
  }

  function aiFetchStatus(url) {
    var q = url + (url.indexOf('?') >= 0 ? '&' : '?') + 'action=ai_status&t=' + Date.now();
    return fetch(q, { method: 'GET', redirect: 'follow', cache: 'no-store' }).then(function (r) {
      if (!r.ok) throw new Error('HTTP_' + r.status);
      return r.json();
    });
  }

  function aiConnect() {
    var url = String(ai.urlInput || '').trim();
    ai.connectError = '';
    if (!GAS_URL_RE.test(url)) {
      ai.connectError = GAS_URL_ERR;
      renderChat();
      return;
    }
    ai.connecting = true;
    renderChat();
    aiFetchStatus(url).then(function (d) {
      ai.connecting = false;
      if (!d || !d.ok) throw new Error((d && d.error) || 'STATUS_FAIL');
      saveGasUrl(url);
      ai.hasKey = !!d.hasKey;
      ai.statusChecked = true;
      ai.error = '';
      ai.connectError = '';
      renderChat();
      aiGreetSpeak();
      showToast(ai.hasKey ? 'AI 프리토킹 연결 완료! 🤖' : '연결됐어요! GEMINI_API_KEY만 넣어 주세요 🔑');
    }).catch(function () {
      ai.connecting = false;
      ai.connectError = '연결하지 못했어요. 배포가 「모든 사용자」인지, 주소가 /exec로 끝나는지, 인터넷이 되는지 확인해 주세요.';
      renderChat();
    });
  }

  function aiPost(url, body) {
    return new Promise(function (resolve, reject) {
      var ctrl = (typeof AbortController !== 'undefined') ? new AbortController() : null;
      var done = false;
      var timer = setTimeout(function () {
        if (done) return;
        done = true;
        if (ctrl) { try { ctrl.abort(); } catch (e) {} }
        reject(new Error('TIMEOUT'));
      }, AI_TIMEOUT_MS);
      var opts = {
        method: 'POST',
        redirect: 'follow',
        headers: { 'Content-Type': 'text/plain;charset=utf-8' },
        body: body
      };
      if (ctrl) opts.signal = ctrl.signal;
      fetch(url, opts).then(function (r) {
        if (done) return;
        if (!r.ok) { done = true; clearTimeout(timer); reject(new Error('HTTP_' + r.status)); return; }
        return r.json().then(function (d) {
          if (done) return;
          done = true; clearTimeout(timer); resolve(d);
        }, function () {
          if (done) return;
          done = true; clearTimeout(timer); reject(new Error('BAD_JSON'));
        });
      }).catch(function (e) {
        if (done) return;
        done = true; clearTimeout(timer); reject(e);
      });
    });
  }

  function aiErrorText(d) {
    var code = d && d.error ? String(d.error) : '';
    if (code === 'missing_api_key') {
      return 'GEMINI_API_KEY가 아직 없어요. 엄빠가 Apps Script → 프로젝트 설정 → 스크립트 속성에 GEMINI_API_KEY를 넣고 다시 배포해 주세요.';
    }
    if (code === 'gemini_http_error') {
      return 'AI가 잠깐 대답을 못 했어요 (HTTP ' + (d.status || '?') + '). 조금 뒤에 다시 말해 볼까요?';
    }
    if (code === 'message_required') return '레오에게 하고 싶은 말을 먼저 적어 주세요.';
    if (d && d.message) return String(d.message);
    return '레오가 대답을 준비하지 못했어요. 한 번 더 말해 볼까요?';
  }

  function sendAiMessage(text) {
    var msg = String(text || '').trim();
    if (!msg || ai.busy) return;
    var url = readGasUrl();
    if (!url) return;
    var sp = ai.speaker;
    ai.error = '';
    ai.interim = '';
    ai.textVal = '';
    ai.listening = false;
    ai.messages.push({ role: 'taeho', text: msg });
    var hist = [];
    for (var i = 0; i < ai.messages.length - 1; i++) {
      var m = ai.messages[i];
      hist.push({ role: m.role === 'leo' ? 'leo' : 'taeho', text: m.text });
    }
    hist = hist.slice(-8);
    var sc = aiScenario();
    familyBump('msg', null, sp);
    if (sc) familyBump('scenario', sc.id, sp);
    var body = JSON.stringify({
      action: 'ai_chat',
      message: msg,
      history: hist,
      topic: aiTopic(),
      patterns: aiStarters().map(function (p) { return p.label; }),
      scenario_id: sc ? (sc.custom ? 'custom' : sc.id) : AI_SCENARIO_DEFAULT,
      scenario_label: sc ? (sc.custom ? (sc.situation || sc.label) : sc.label) : '',
      partner_name: sc ? sc.partnerName : '레오 Leo',
      partner_role: sc ? sc.partnerRole : '',
      custom_scenario: !!(sc && sc.custom),
      speaker: speakerLabel(sp)
    });
    function buildReplyMsg(d) {
      var reply = String(d.reply || '').trim();
      var pats = [];
      if (Array.isArray(d.patterns_used)) {
        for (var k = 0; k < d.patterns_used.length; k++) {
          if (String(d.patterns_used[k] || '').trim()) pats.push(String(d.patterns_used[k]).trim());
        }
      }
      // 예전 Code_v2 처럼 better/better_ko 가 없는 응답은 빈 문자열로 조용히 넘어간다.
      var better = String(d.better || '').trim();
      var betterKo = better ? String(d.better_ko || '').trim() : '';
      return {
        role: 'leo',
        who: sp,
        text: reply,
        ko: String(d.reply_ko || '').trim(),
        better: better,
        betterKo: betterKo,
        tip: String(d.tip || '').trim(),
        patterns: pats,
        koOpen: false
      };
    }
    ai.busy = true;
    renderChat();
    aiPost(url, body).then(function (d) {
      // 기다리는 사이에 다른 사용자로 바꿨으면 그 사용자의 대화방에 답장을 넣어 둔다.
      if (ai.speaker !== sp) {
        if (d && d.ok === true && String(d.reply || '').trim()) {
          var th = ai.threads[sp];
          if (th && th.messages) th.messages.push(buildReplyMsg(d));
        }
        return;
      }
      ai.busy = false;
      if (!d || d.ok !== true) {
        ai.error = aiErrorText(d);
        renderChat();
        return;
      }
      var reply = String(d.reply || '').trim();
      if (!reply) {
        ai.error = '레오의 대답이 비어 있어요. 한 번 더 말해 볼까요?';
        renderChat();
        return;
      }
      var leoMsg = buildReplyMsg(d);
      ai.messages.push(leoMsg);
      renderChat();
      speak(reply, { rate: aiRate, pitch: buddyPitch(), label: 'ai-' + (ai.messages.length - 1) });
    }).catch(function (err) {
      if (ai.speaker !== sp) return;
      ai.busy = false;
      var em = err && err.message ? String(err.message) : '';
      if (em === 'TIMEOUT' || em === 'AbortError') {
        ai.error = '레오가 생각을 너무 오래 하고 있어요(시간 초과). 잠시 뒤 다시 말해 볼까요?';
      } else if (em.indexOf('HTTP_') === 0) {
        ai.error = 'AI에게 연결하지 못했어요 (' + em.replace('HTTP_', 'HTTP ') + '). 잠시 뒤 다시 말해 볼까요?';
      } else {
        ai.error = '레오와 대화를 주고받지 못했어요. 인터넷 연결을 확인하고 한 번 더 말해 볼까요.';
      }
      renderChat();
    });
  }

  function submitAiText() {
    if (ai.busy) return;
    var val = String(ai.textVal || '').trim();
    if (!val) {
      ai.error = '영어로 하고 싶은 말을 먼저 적어 주세요.';
      renderChat();
      return;
    }
    sendAiMessage(val);
  }

  function onAiMic() {
    if (ai.busy) return;
    if (!SR) {
      ai.error = '이 브라우저에서는 마이크를 쓸 수 없어요. 아래에 영어로 직접 적어 주세요!';
      renderChat();
      return;
    }
    if (ai.listening) {
      abortListen('ai');
      ai.listening = false;
      ai.interim = '';
      renderChat();
      return;
    }
    stopSpeaking();
    ai.listening = true;
    ai.interim = '';
    ai.error = '';
    renderChat();
    activeListen['ai'] = listen({
      onInterim: function (text) {
        ai.interim = text;
        updateLive('#aiLive', text, '영어로 말해 보세요...');
      },
      onFinal: function (text) {
        delete activeListen['ai'];
        ai.listening = false;
        ai.interim = '';
        if (!text) {
          ai.error = '아무 말도 들리지 않았어요. 한 번 더 말해 볼까요?';
          renderChat();
          return;
        }
        sendAiMessage(text);
      },
      onError: function (code) {
        delete activeListen['ai'];
        if (code === 'aborted') return;
        ai.listening = false;
        ai.error = errMessage(code);
        renderChat();
      },
      maxMs: 12000
    });
  }

  function aiSetupHTML() {
    var h = '';
    h += '<div class="card ai-setup">';
    h += '<div class="ai-setup-head"><span class="ai-ico">🤖</span><div><span class="eyebrow">AI FREE TALKING · 연결</span><h3>레오와 진짜 AI로 이야기해요!</h3></div></div>';
    h += '<p class="ai-setup-desc">생각노트(<b>태호의 생각노트</b>)에 쓴 <b>Apps Script 웹앱 주소(/exec)</b>를 넣으면, 태호가 무슨 말을 해도 레오가 진짜 AI로 대답해 줘요!<br>주소는 생각노트 설정과 같은 칸에 저장돼서 한 번만 연결하면 돼요.</p>';
    h += '<div class="ai-url-field"><label for="aiGasUrlInput">Apps Script 웹앱 주소 (/exec)</label>';
    h += '<input id="aiGasUrlInput" class="ai-url-input" type="url" inputmode="url" autocomplete="off" spellcheck="false" placeholder="https://script.google.com/macros/s/.../exec" value="' + esc(ai.urlInput) + '"></div>';
    if (ai.connectError) h += '<div class="error-box">⚠️ ' + esc(ai.connectError) + '</div>';
    h += '<button type="button" class="btn primary mic-full" data-action="ai-connect"' + (ai.connecting ? ' disabled' : '') + '>' + (ai.connecting ? '연결 확인 중...' : '🔌 연결 확인') + '</button>';
    h += '<p class="ai-setup-hint">💡 API 키는 구글 Apps Script 안에만 숨어 있어서 이 화면·GitHub에는 보이지 않아요.</p>';
    h += '</div>';
    return h;
  }

  function aiMessagesHTML() {
    var h = '';
    h += '<div class="chat ai-chat" id="aiChat">';
    for (var i = 0; i < ai.messages.length; i++) {
      var m = ai.messages[i];
      if (m.role === 'leo') {
        var hasPats = m.patterns && m.patterns.length;
        h += '<div class="bubble-row partner ai-leo" data-idx="' + i + '">';
        h += '<span class="ava ava-leo">' + esc(aiPartnerInitial()) + '</span>';
        h += '<div class="bubble leo ai-bubble">';
        h += '<div class="bubble-top"><span class="who">' + esc(aiPartnerName()) + '</span>' + (hasPats ? '<span class="pat-badge">⭐ 패턴 성공!</span>' : '') + '</div>';
        h += '<p class="b-en ai-reply">' + esc(m.text) + '</p>';
        if (m.ko && m.koOpen) h += '<p class="b-ko ai-reply-ko">' + esc(m.ko) + '</p>';
        if (m.better) h += betterCardHTML({ better: m.better, betterKo: m.betterKo }, 'ai-better-listen', ' data-idx="' + i + '" data-speak="ai-better-' + i + '"', { saved: isExprSaved(m.better, m.who || ai.speaker), attrs: ' data-src="ai" data-idx="' + i + '"' });
        if (m.tip) h += '<div class="ai-tip">✨ <b>팁</b> ' + esc(m.tip) + '</div>';
        if (hasPats) h += '<div class="ai-patterns">' + esc(m.patterns.join(' · ')) + '</div>';
        h += '<div class="ai-bubble-btns">';
        h += '<button type="button" class="mini-btn" data-action="ai-replay" data-idx="' + i + '" data-speak="ai-' + i + '">🔊 다시 듣기</button>';
        if (m.ko) h += '<button type="button" class="mini-btn" data-action="ai-toggle-ko" data-idx="' + i + '">' + (m.koOpen ? '🙈 번역 숨기기' : '📖 번역 보기') + '</button>';
        h += '</div>';
        h += '</div></div>';
      } else {
        h += '<div class="bubble-row mine ai-mine" data-idx="' + i + '">';
        h += '<div class="bubble mine"><p class="b-en">' + esc(m.text) + '</p></div>';
        h += '<span class="ava ava-tae">' + esc(speakerInitial()) + '</span>';
        h += '</div>';
      }
    }
    if (ai.busy) {
      h += '<div class="bubble-row partner ai-leo ai-typing-row">';
      h += '<span class="ava ava-leo">' + esc(aiPartnerInitial()) + '</span>';
      h += '<div class="bubble leo ai-bubble ai-typing"><span class="wave"><i></i><i></i><i></i><i></i></span>' + esc(aiTypingLabel()) + '</div>';
      h += '</div>';
    }
    h += '</div>';
    return h;
  }

  function aiCustomFormHTML() {
    if (!ai.customOpen) return '';
    var h = '';
    h += '<div class="ai-custom-form" role="form" aria-label="직접 상황 만들기">';
    h += '<label class="ai-custom-label" for="aiCustomSituation">어떤 상황인가요?</label>';
    h += '<input id="aiCustomSituation" class="ai-custom-input" type="text" autocomplete="off" maxlength="80" placeholder="예: 커피숍에서 친구랑 수다, 학교에서 선생님이랑 상담" value="' + esc(ai.customSituation) + '">';
    h += '<label class="ai-custom-label" for="aiCustomRole">AI가 맡을 역할</label>';
    h += '<input id="aiCustomRole" class="ai-custom-input" type="text" autocomplete="off" maxlength="40" placeholder="예: 친구, 선생님, 의사, 식당 주인" value="' + esc(ai.customRole) + '">';
    if (ai.customError) h += '<div class="ai-custom-error">⚠️ ' + esc(ai.customError) + '</div>';
    h += '<div class="ai-custom-actions">';
    h += '<button type="button" class="btn small ghost" data-action="ai-custom-cancel">취소</button>';
    h += '<button type="button" class="btn small primary" data-action="ai-custom-start">시작하기</button>';
    h += '</div>';
    h += '</div>';
    return h;
  }

  function aiScenarioHTML() {
    var builtins = aiBuiltinScenarios();
    var customs = ai.customList || [];
    if (!builtins.length && !customs.length) return '';
    var cur = aiScenario();
    var curId = cur ? cur.id : AI_SCENARIO_DEFAULT;
    var h = '';
    h += '<div class="ai-scenarios-wrap">';
    h += '<div class="ai-scenarios-title">🗺️ 상황을 골라서 말해 봐요!</div>';
    h += '<div class="ai-scenarios" role="group" aria-label="상황별 프리토킹 고르기">';
    for (var i = 0; i < builtins.length; i++) {
      var sc = builtins[i];
      var on = sc.id === curId;
      h += '<button type="button" class="ai-scenario' + (on ? ' on' : '') + '" data-action="ai-scenario" data-id="' + esc(sc.id) + '" aria-pressed="' + on + '">' + esc(sc.label) + '</button>';
    }
    for (var j = 0; j < customs.length; j++) {
      var cs = customs[j];
      var con = cs.id === curId;
      h += '<span class="ai-scenario-pair">';
      h += '<button type="button" class="ai-scenario ai-scenario-custom' + (con ? ' on' : '') + '" data-action="ai-scenario" data-id="' + esc(cs.id) + '" aria-pressed="' + con + '" title="' + esc(cs.label) + '">⭐ ' + esc(cs.label) + '</button>';
      h += '<button type="button" class="ai-scenario-del" data-action="ai-scenario-del" data-id="' + esc(cs.id) + '" aria-label="' + esc(cs.label) + ' 지우기">✕</button>';
      h += '</span>';
    }
    h += '<button type="button" class="ai-scenario-add' + (ai.customOpen ? ' on' : '') + '" data-action="ai-custom-open">➕ 직접 만들기</button>';
    h += '</div>';
    h += aiCustomFormHTML();
    h += '</div>';
    return h;
  }

  function aiSpeakerHTML() {
    var cur = ai.speaker;
    var h = '';
    h += '<div class="ai-speaker-row">';
    h += '<span class="ai-speaker-label">👤 사용자</span>';
    h += '<div class="ai-speakers" role="group" aria-label="사용자 전환">';
    for (var i = 0; i < SPEAKERS.length; i++) {
      var sp = SPEAKERS[i];
      var on = sp.id === cur;
      h += '<button type="button" class="ai-speaker' + (on ? ' on' : '') + '" data-action="ai-speaker" data-id="' + sp.id + '" aria-pressed="' + on + '">' + esc(sp.label) + '</button>';
    }
    h += '</div>';
    h += '</div>';
    return h;
  }

  function aiReviewHTML() {
    if (!ai.reviewOpen) return '';
    var h = '';
    h += '<div class="ai-review" id="aiReview">';
    h += '<div class="ai-review-head"><span class="ai-review-title">📊 대화 피드백 리포트</span><button type="button" class="mini-btn ai-review-close" data-action="ai-review-close">닫기</button></div>';
    if (ai.reviewLoading) {
      h += '<div class="ai-review-loading"><span class="wave"><i></i><i></i><i></i><i></i></span>피드백 정리하는 중...</div>';
      h += '</div>';
      return h;
    }
    if (ai.reviewError) {
      h += '<div class="error-box ai-review-error">⚠️ ' + esc(ai.reviewError) + '</div>';
      h += '<div class="ai-review-actions"><button type="button" class="btn small ghost" data-action="ai-review-close">닫기</button><button type="button" class="btn small primary" data-action="ai-review">다시 시도</button></div>';
      h += '</div>';
      return h;
    }
    var rv = ai.review || { good: [], improve: [], recommended: [], summary: '' };
    if (rv.good.length) {
      h += '<div class="ai-review-sec ai-review-good"><div class="ai-review-label">👍 좋았던 점</div><ul class="ai-review-list">';
      for (var i = 0; i < rv.good.length; i++) h += '<li>' + esc(rv.good[i]) + '</li>';
      h += '</ul></div>';
    }
    if (rv.improve.length) {
      h += '<div class="ai-review-sec ai-review-improve"><div class="ai-review-label">💪 아쉬웠던 점</div><ul class="ai-review-list">';
      for (var j = 0; j < rv.improve.length; j++) h += '<li>' + esc(rv.improve[j]) + '</li>';
      h += '</ul></div>';
    }
    if (rv.recommended.length) {
      h += '<div class="ai-review-sec ai-review-rec"><div class="ai-review-label">💡 이 상황 추천 표현</div>';
      for (var k = 0; k < rv.recommended.length; k++) {
        var it = rv.recommended[k];
        var savedRec = isExprSaved(it.en, rv.who || ai.speaker);
        h += '<div class="ai-review-rec-row"><div class="ai-review-rec-text"><b class="ai-review-rec-en">' + esc(it.en) + '</b>' + (it.ko ? '<span class="ai-review-rec-ko">' + esc(it.ko) + '</span>' : '') + '</div>';
        h += '<span class="ai-review-rec-btns"><button type="button" class="ai-star-btn ai-star-sm' + (savedRec ? ' on' : '') + '" data-action="star-expr" data-src="review" data-idx="' + k + '" aria-pressed="' + savedRec + '" aria-label="표현 저장하기" title="표현 저장">⭐</button>';
        h += '<button type="button" class="mini-btn ai-review-listen" data-action="ai-review-listen" data-idx="' + k + '" data-speak="ai-review-' + k + '">🔊 듣기</button></span></div>';
      }
      h += '</div>';
    }
    if (rv.summary) h += '<div class="ai-review-summary">✨ ' + esc(rv.summary) + '</div>';
    h += '<div class="ai-review-actions"><button type="button" class="btn small ghost" data-action="ai-review-close">닫기</button><button type="button" class="btn small primary" data-action="ai-review-restart">새 대화 시작</button></div>';
    h += '</div>';
    return h;
  }

  function aiHTML() {
    var h = '';
    h += '<div class="card ai-card">';
    h += '<div class="ai-top-row"><span class="eyebrow">AI FREE TALKING</span><div class="ai-top-btns">';
    h += '<button type="button" class="mini-btn ai-review-btn' + (aiUserCount() ? '' : ' off') + '" data-action="ai-review">📊 피드백</button>';
    h += '<button type="button" class="mini-btn ai-reset-btn" data-action="ai-reset">🔄 대화 새로 시작</button>';
    h += '</div></div>';
    h += buddyStageHTML();
    h += aiSpeakerHTML();
    if (!ai.hasKey) {
      h += '<div class="ai-key-warn">⚠️ 연결은 됐는데 <b>GEMINI_API_KEY</b>가 아직 없어요. 엄빠가 Apps Script → 프로젝트 설정 → 스크립트 속성에 <b>GEMINI_API_KEY</b>를 넣고 다시 배포해 주세요.</div>';
    }
    h += aiScenarioHTML();
    if (ai.reviewOpen) h += aiReviewHTML();
    h += aiMessagesHTML();
    if (ai.error) h += '<div class="error-box ai-error">⚠️ ' + esc(ai.error) + '</div>';

    var starters = aiStarters();
    h += '<div class="ai-chips-wrap">';
    h += '<div class="ai-chips-title">💡 이런 말로 말을 걸어 볼까? (누르면 예시가 보여요)</div>';
    h += '<div class="ai-chips">';
    for (var c = 0; c < starters.length; c++) {
      var p = starters[c];
      h += '<button type="button" class="ai-chip' + (ai.hintIdx === c ? ' on' : '') + '" data-action="ai-chip" data-idx="' + c + '" aria-pressed="' + (ai.hintIdx === c) + '">' + esc(p.label) + '</button>';
    }
    h += '</div>';
    if (ai.hintIdx >= 0 && starters[ai.hintIdx]) {
      var hp = starters[ai.hintIdx];
      h += '<div class="ai-chip-example"><b>' + esc(hp.sentence) + '</b><span>' + esc(hp.ko) + '</span><button type="button" class="mini-btn" data-action="ai-chip-listen" data-idx="' + ai.hintIdx + '">🔊 들어 보기</button></div>';
    }
    h += '</div>';

    h += '<div class="ai-input-card">';
    h += '<button type="button" class="btn primary mic-full' + (ai.listening ? ' listening' : '') + '" data-action="ai-mic"' + (ai.busy ? ' disabled' : '') + '>' +
      (ai.listening ? '<span class="pulse-dot"></span>듣는 중... 다시 누르면 멈춰요' : '🎙️ 영어로 말하기') + '</button>';
    if (ai.listening) {
      h += '<div class="live-box"><span class="wave"><i></i><i></i><i></i><i></i></span><span class="live-text" id="aiLive">' + (ai.interim ? esc(ai.interim) : '영어로 말해 보세요...') + '</span></div>';
    }
    h += '<div class="text-box"><input class="text-input ai-text-input" data-kind="ai" id="aiTextInput" type="text" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="직접 입력: 영어로 적어도 돼요" value="' + esc(ai.textVal) + '"><button type="button" class="btn small primary" data-action="ai-send-text"' + (ai.busy ? ' disabled' : '') + '>보내기</button></div>';
    h += '</div>';
    h += '</div>';
    return h;
  }

  /* ──────────────────────────── tab 3 · 도장·기록 ──────────────────────────── */
  var DAYS = [
    { key: 'mon', label: 'MON' }, { key: 'tue', label: 'TUE' }, { key: 'wed', label: 'WED' },
    { key: 'thu', label: 'THU' }, { key: 'fri', label: 'FRI' }
  ];
  var RATINGS = [
    { key: 'easy', label: '😊 Easy 쉬움' }, { key: 'good', label: '👍 Good 적당' }, { key: 'tricky', label: '🧩 Tricky 어려움' }
  ];

  function stampHTML() {
    var c = counts();
    var pct = Math.round(100 * c.total / c.max);
    var h = '';
    var msg;
    if (c.total >= c.max) msg = '🏆 <b>QUEST CLEAR!</b> 이번 주 퀘스트를 모두 끝냈어요!';
    else if (c.total === 0) msg = '첫 도장을 모아 보자! 발음 PASS부터 시작해 봐요 🎙️';
    else msg = '9개 도장 중 <b>' + c.total + '개</b> 획득! 남은 도장 <b>' + (c.max - c.total) + '개</b>, 화이팅!';

    h += '<div class="card clear-hero">';
    h += '<div class="clear-top"><div><span class="eyebrow">QUEST CLEAR TRACKER</span><h2>나의 퀘스트 도장판</h2></div>';
    h += '<div class="ring" style="--p:' + pct + '"><b>' + c.total + '/' + c.max + '</b></div></div>';
    h += '<div class="clear-bar"><i style="width:' + pct + '%"></i></div>';
    h += '<p class="clear-msg">' + msg + '</p>';
    h += '</div>';

    /* 🏆 가족 이번 주 기록판 (v5) */
    h += familyCardHTML();

    /* ⭐ 나만의 표현 저장장 (v5) */
    h += savedBookHTML();

    /* 발음 PASS */
    h += '<div class="card prog-card">';
    h += '<div class="prog-head"><span class="prog-ico">🎙️</span><span class="prog-title">발음 PASS</span><span class="prog-count">' + c.pass + ' / ' + c.maxPass + '</span></div>';
    h += '<div class="dot-row">';
    for (var i = 0; i < DATA.expressions.length; i++) {
      var e = DATA.expressions[i];
      var saved = state.pass[e.id];
      h += '<div class="dot-item' + (saved ? ' done' : '') + '"><div class="dot-c">' + (saved ? '✓' : e.no) + '</div><span class="dot-l">' + (saved ? 'PASS ' + saved.score + '%' : '아직') + '</span></div>';
    }
    h += '</div></div>';

    /* 롤플레이 */
    h += '<div class="card prog-card">';
    h += '<div class="prog-head"><span class="prog-ico">💬</span><span class="prog-title">롤플레이 8줄</span><span class="prog-count">' + c.rp + ' / 2 역할</span></div>';
    h += '<div class="role-prog">';
    ['taeho', 'leo'].forEach(function (role) {
      var r = state.roleplay[role];
      var isT = role === 'taeho';
      h += '<div class="role-prog-row' + (r.done ? ' ok' : '') + '"><span class="ava ' + (isT ? 'ava-tae' : 'ava-leo') + '">' + (isT ? '태' : '레') + '</span><span>' + (isT ? '태호 역할' : '레오 역할') + '</span>' +
        '<b>' + (r.done ? '✓ 완주 · 평균 ' + r.avg + '%' : '아직') + '</b></div>';
    });
    h += '</div></div>';

    /* 자유 질문 */
    h += '<div class="card prog-card">';
    h += '<div class="prog-head"><span class="prog-ico">✨</span><span class="prog-title">자유 질문</span><span class="prog-count">' + c.free + ' / ' + c.maxFree + '</span></div>';
    h += '<div class="dot-row">';
    for (var j = 0; j < DATA.questions.length; j++) {
      var q = DATA.questions[j];
      var qsaved = state.free[q.id];
      h += '<div class="dot-item' + (qsaved ? ' done' : '') + '"><div class="dot-c">' + (qsaved ? '✓' : 'Q' + q.no) + '</div><span class="dot-l">' + (qsaved ? 'CLEAR!' : '아직') + '</span></div>';
    }
    h += '</div></div>';

    /* 5일 연습 */
    h += '<div class="card practice-card">';
    h += '<div class="prog-head"><span class="prog-ico">📅</span><span class="prog-title">5-DAY PRACTICE · 5일 연습 체크</span></div>';
    h += '<div class="day-row">';
    for (var d = 0; d < DAYS.length; d++) {
      var day = DAYS[d];
      var on = !!state.days[day.key];
      h += '<button type="button" class="day' + (on ? ' on' : '') + '" data-action="day-toggle" data-day="' + day.key + '" aria-pressed="' + on + '" aria-label="' + day.label + ' 연습 체크"><span class="day-circle">✓</span><span class="day-name">' + day.label + '</span></button>';
    }
    h += '</div><p class="day-note">매일 10분씩 5일을 채우면 이번 주 퀘스트 완료!</p>';
    h += '</div>';

    /* 스스로 평가 */
    h += '<div class="card rating-card">';
    h += '<div class="prog-head"><span class="prog-ico">📝</span><span class="prog-title">SELF-RATING · 스스로 평가</span></div>';
    h += '<div class="rating-row">';
    for (var r = 0; r < RATINGS.length; r++) {
      var rt = RATINGS[r];
      h += '<button type="button" class="chip' + (state.rating === rt.key ? ' on' : '') + '" data-action="rating" data-rating="' + rt.key + '" aria-pressed="' + (state.rating === rt.key) + '">' + rt.label + '</button>';
    }
    h += '</div></div>';

    /* 엄빠 확인 도장 */
    h += '<div class="card parent-card">';
    h += '<div class="prog-head"><span class="prog-ico">⭐</span><span class="prog-title">PARENTS\' CHECK · 엄빠 확인 도장</span></div>';
    if (state.parentStamp) {
      h += '<div class="parent-stamp"><div class="p-stamp" role="img" aria-label="엄빠 확인 도장"><span>엄빠 확인</span><em>' + fmtDate(state.parentStamp) + '</em></div><p class="stamp-note">도장 완료! 이번 주도 멋지게 해냈어요 🎉</p></div>';
    } else {
      h += '<button type="button" class="dashed-stamp" data-action="parent-stamp">⭐ 여기에 도장!</button>';
    }
    h += '</div>';

    /* 다음 주 예고 */
    var nw = DATA.nextWeek;
    h += '<div class="next-card"><div class="next-ico">✈️</div><div><span class="next-label">' + esc(nw.label) + '</span><b class="next-title">' + esc(nw.title) + '</b><p class="next-sub">' + esc(nw.sub) + '</p></div><span class="lock">다음 주</span></div>';

    h += '<div class="reset-wrap"><button type="button" class="reset-link" data-action="reset-open">🧹 기록 초기화</button></div>';

    return h;
  }

  function renderStamp() {
    var root = document.getElementById('view-stamp');
    if (!root) return;
    root.innerHTML = stampHTML();
    applySpeakingClasses();
  }

  /* ──────────────────────────── tab 4 · 🎬 유튜브 회화 클립 쉐도잉 ──────────────────────────── */
  var sh = {
    clipId: '',
    segIdx: 0,
    loop: false,
    speed: 1.0,
    sub: 'both',            // both | en | hide
    listening: false,
    interim: '',
    error: '',
    result: null,
    textOpen: false,
    textVal: '',
    urlInput: '',
    linkError: '',
    playerError: '',
    customLinks: readShadowLinks()
  };
  var yt = { player: null, loading: false, ready: false, creating: false, videoId: '', ticker: null, pending: [] };

  function readShadowLinks() {
    try {
      var raw = window.localStorage.getItem(SHADOW_LINKS_KEY);
      if (!raw) return [];
      var arr = JSON.parse(raw);
      if (!Array.isArray(arr)) return [];
      var out = [];
      for (var i = 0; i < arr.length; i++) {
        var x = arr[i] || {};
        var vid = String(x.videoId || '');
        if (!/^[A-Za-z0-9_-]{11}$/.test(vid)) continue;
        out.push({ id: String(x.id || ('my_' + i)), videoId: vid, url: String(x.url || ''), label: String(x.label || ('🔗 내 영상 ' + (out.length + 1))), custom: true });
      }
      return out;
    } catch (e) { return []; }
  }
  function saveShadowLinks() {
    try { window.localStorage.setItem(SHADOW_LINKS_KEY, JSON.stringify(sh.customLinks)); } catch (e) {}
  }
  function parseYouTubeId(input) {
    var s = String(input || '').trim();
    if (!s) return '';
    var m = s.match(/(?:youtube\.com\/(?:watch\?[^#\s]*v=|embed\/|shorts\/|live\/|v\/)|youtu\.be\/)([A-Za-z0-9_-]{11})/);
    if (m) return m[1];
    if (/^[A-Za-z0-9_-]{11}$/.test(s)) return s;
    return '';
  }
  function shadowClips() {
    var out = (DATA && DATA.shadowClips ? DATA.shadowClips : []).slice();
    for (var i = 0; i < (sh.customLinks || []).length; i++) out.push(sh.customLinks[i]);
    return out;
  }
  function shadowClip() {
    var list = shadowClips();
    for (var i = 0; i < list.length; i++) if (list[i].id === sh.clipId) return list[i];
    return list.length ? list[0] : null;
  }
  function shadowSeg(clip, idx) {
    if (!clip || !clip.segments || !clip.segments.length) return null;
    var i = (idx == null) ? sh.segIdx : idx;
    if (i < 0 || i >= clip.segments.length) return null;
    return clip.segments[i];
  }

  function shadowSkeletonHTML() {
    return '' +
      '<div class="shadow-intro"><span class="eyebrow">SHADOWING · 유튜브 따라 말하기</span><p>유튜브 회화 클립을 보고 <b>구간 반복</b>으로 한 문장씩 따라 말해 봐요!</p></div>' +
      '<div class="shadow-clips-wrap"><div class="shadow-clips" id="shadowClips" role="group" aria-label="쉐도잉 클립 고르기"></div></div>' +
      '<div class="shadow-speaker" id="shadowSpeaker"></div>' +
      '<div class="card shadow-player-card">' +
      '<div class="shadow-player-shell"><div class="shadow-player-ph" id="shadowPlayerPh">▶ 영상을 불러오는 중...</div><div id="shadowPlayer"></div></div>' +
      '<div class="shadow-now" id="shadowNow"></div>' +
      '<div class="shadow-controls" id="shadowControls"></div>' +
      '<div class="shadow-sub" id="shadowSub"></div>' +
      '<div class="shadow-feedback" id="shadowFeedback"></div>' +
      '</div>' +
      '<div class="shadow-segs" id="shadowSegs"></div>' +
      '<div class="shadow-links" id="shadowLinks"></div>';
  }

  function shadowResultHTML() {
    var r = sh.result;
    if (!r) return '';
    var h = '';
    h += '<div class="feedback ' + (r.passed ? 'ok' : 'retry') + '" id="shadowResult">';
    h += '<div class="fb-label">🎧 내가 따라 말한 문장 <span class="shadow-res-who">👤 ' + esc(speakerLabel(r.who)) + '</span></div>';
    h += '<p class="transcript">' + (r.transcript ? esc(r.transcript) : '(인식된 말이 없어요)') + '</p>';
    h += '<div class="fb-label">단어별 체크</div>';
    h += '<div class="word-view">' + renderUnits(r.units, false) + '</div>';
    h += legendHTML();
    h += '<div class="score-row"><div class="score-bar"><i style="width:' + r.score + '%"></i></div><span class="score-num">' + r.score + '%</span></div>';
    h += '<p class="fb-msg">' + (r.passed ? (r.score >= 95 ? '완벽해요! 원어민처럼 또박또박! 🌟' : '통과! 멋져요! 🎉') : '조금만 더! 80% 이상이면 통과예요. 색칠된 단어를 또박또박 따라 말해 봐요.') + '</p>';
    h += '</div>';
    return h;
  }

  function renderShadow() {
    var root = document.getElementById('view-shadow');
    if (!root) return;
    if (!document.getElementById('shadowClips')) root.innerHTML = shadowSkeletonHTML();
    var clip = shadowClip();
    if (clip && sh.clipId !== clip.id) sh.clipId = clip.id;
    var list = shadowClips();

    /* 1) 클립 고르기 */
    var ch = '';
    for (var i = 0; i < list.length; i++) {
      var c = list[i];
      var on = clip && c.id === clip.id;
      if (c.custom) {
        ch += '<span class="shadow-clip-pair"><button type="button" class="shadow-clip shadow-clip-custom' + (on ? ' on' : '') + '" data-action="shadow-clip" data-id="' + esc(c.id) + '" aria-pressed="' + on + '">' + esc(c.label) + '</button>';
        ch += '<button type="button" class="shadow-clip-del" data-action="shadow-link-del" data-id="' + esc(c.id) + '" aria-label="내 링크 지우기">✕</button></span>';
      } else {
        ch += '<button type="button" class="shadow-clip' + (on ? ' on' : '') + '" data-action="shadow-clip" data-id="' + esc(c.id) + '" aria-pressed="' + on + '">' + esc(c.label) + '</button>';
      }
    }
    var clipsEl = document.getElementById('shadowClips');
    if (clipsEl) clipsEl.innerHTML = ch;

    /* 1b) 누가 따라 말해요? (태호 · 엄마 · 아빠 — AI 프리토킹 사용자와 같은 값) */
    var spEl = document.getElementById('shadowSpeaker');
    if (spEl) {
      var sph = '<span class="shadow-who-label">👤 따라 말하는 사람</span><div class="ai-speakers" role="group" aria-label="사용자 전환">';
      for (var spi = 0; spi < SPEAKERS.length; spi++) {
        var spx = SPEAKERS[spi];
        var spon = spx.id === ai.speaker;
        sph += '<button type="button" class="ai-speaker' + (spon ? ' on' : '') + '" data-action="ai-speaker" data-id="' + spx.id + '" aria-pressed="' + spon + '">' + esc(spx.label) + '</button>';
      }
      sph += '</div>';
      spEl.innerHTML = sph;
    }

    /* 2) 지금 클립 정보 */
    var nowEl = document.getElementById('shadowNow');
    if (nowEl) {
      var nh = '';
      if (clip) {
        nh += '<div class="shadow-now-title"><b>' + esc(clip.title || 'YouTube') + '</b><span>' + esc(clip.channel || 'YouTube') + (clip.custom ? ' · 내가 넣은 링크' : '') + '</span></div>';
        nh += '<p class="shadow-note">' + (clip.approx ? '⏱ ' : '✅ ') + esc(clip.note || '') + '</p>';
        if (sh.playerError) {
          nh += '<div class="error-box shadow-player-error">⚠️ ' + esc(sh.playerError) + ' <a class="shadow-open-link" href="https://www.youtube.com/watch?v=' + esc(clip.videoId) + '" target="_blank" rel="noopener">YouTube에서 열기 ↗</a></div>';
        }
      }
      nowEl.innerHTML = nh;
    }

    /* 3) 조작 버튼 (속도 · 구간 반복 · 자막 · ±2초) */
    var ctlEl = document.getElementById('shadowControls');
    if (ctlEl) {
      var ctl = '';
      ctl += '<div class="shadow-ctl-row"><span class="shadow-ctl-label">속도</span><div class="shadow-speeds" role="group" aria-label="재생 속도">';
      [0.5, 0.75, 1.0].forEach(function (v) {
        var onv = Math.abs(sh.speed - v) < 0.001;
        ctl += '<button type="button" class="shadow-pill' + (onv ? ' on' : '') + '" data-action="shadow-speed" data-rate="' + v + '" aria-pressed="' + onv + '">' + (v === 1 ? '1.0x' : v + 'x') + '</button>';
      });
      ctl += '</div>';
      ctl += '<button type="button" class="shadow-pill shadow-loop' + (sh.loop ? ' on' : '') + '" data-action="shadow-loop" aria-pressed="' + sh.loop + '">🔁 구간 반복</button></div>';
      ctl += '<div class="shadow-ctl-row"><span class="shadow-ctl-label">자막</span><div class="shadow-subs" role="group" aria-label="자막 표시">';
      [{ id: 'both', label: '영+한' }, { id: 'en', label: '영어만' }, { id: 'hide', label: '숨기기' }].forEach(function (m) {
        var onm = sh.sub === m.id;
        ctl += '<button type="button" class="shadow-pill' + (onm ? ' on' : '') + '" data-action="shadow-sub" data-mode="' + m.id + '" aria-pressed="' + onm + '">' + m.label + '</button>';
      });
      ctl += '</div>';
      ctl += '<span class="shadow-nudge-wrap"><button type="button" class="shadow-nudge" data-action="shadow-nudge" data-d="-2" aria-label="구간 2초 앞으로">−2초</button><button type="button" class="shadow-nudge" data-action="shadow-nudge" data-d="2" aria-label="구간 2초 뒤로">+2초</button></span></div>';
      ctlEl.innerHTML = ctl;
    }

    /* 4) 지금 문장 자막 + 🎙️ 따라 말하기 */
    var seg = shadowSeg(clip, sh.segIdx);
    var subEl = document.getElementById('shadowSub');
    if (subEl) {
      var subh = '';
      if (seg) {
        subh += '<div class="shadow-sub-top"><span class="shadow-seg-time">' + fmtSec(seg.start) + ' – ' + fmtSec(seg.end) + '</span><span class="shadow-sub-mode">' + (sh.sub === 'both' ? '영어 + 한국어' : sh.sub === 'en' ? '영어만' : '자막 숨기기') + '</span></div>';
        if (sh.sub === 'hide') {
          subh += '<p class="shadow-sub-hidden">🙉 자막을 숨겼어요. 귀로만 잘 들어 보자!</p>';
        } else {
          subh += '<p class="shadow-sub-en">' + esc(seg.en) + '</p>';
          if (sh.sub === 'both') subh += '<p class="shadow-sub-ko">' + esc(seg.ko) + '</p>';
        }
        subh += '<div class="shadow-mic-row">';
        subh += '<button type="button" class="btn primary shadow-mic-btn' + (sh.listening ? ' listening' : '') + '" data-action="shadow-mic" data-idx="' + sh.segIdx + '">' + (sh.listening ? '<span class="pulse-dot"></span>듣는 중... 다시 누르면 멈춰요' : '🎙️ 따라 말하기') + '</button>';
        subh += '<button type="button" class="link-btn" data-action="shadow-toggle-text">⌨️ 직접 입력</button>';
        subh += '<span class="shadow-who">👤 ' + esc(speakerLabel()) + '</span>';
        subh += '</div>';
        if (sh.listening) subh += '<div class="live-box"><span class="wave"><i></i><i></i><i></i><i></i></span><span class="live-text" id="shadowLive">' + (sh.interim ? esc(sh.interim) : '화면의 문장을 따라 말해 보세요...') + '</span></div>';
        if (sh.error) subh += '<div class="error-box">⚠️ ' + esc(sh.error) + '</div>';
        if (sh.textOpen) subh += '<div class="text-box"><input class="text-input" data-kind="shadow" id="shadowTextInput" type="text" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="들은 대로 영어로 적어 보세요" value="' + esc(sh.textVal) + '"><button type="button" class="btn small primary" data-action="shadow-submit-text">확인</button></div>';
      } else if (clip) {
        subh += '<p class="shadow-sub-hidden">이 영상은 문장 구간이 없어요. 플레이어에서 재생하며 들리는 대로 따라 말해 보세요!</p>';
      }
      subEl.innerHTML = subh;
    }

    /* 5) 따라 말하기 채점 결과 */
    var fbe = document.getElementById('shadowFeedback');
    if (fbe) fbe.innerHTML = shadowResultHTML();

    /* 6) 문장 카드 목록 */
    var segsEl = document.getElementById('shadowSegs');
    if (segsEl) {
      var segs = '';
      if (clip && clip.segments && clip.segments.length) {
        segs += '<div class="shadow-segs-title">🎬 문장 카드 — 누르면 그 부분으로 이동해요!</div><div class="shadow-seg-list">';
        for (var k = 0; k < clip.segments.length; k++) {
          var sg = clip.segments[k];
          var onk = k === sh.segIdx;
          segs += '<div class="shadow-seg' + (onk ? ' on' : '') + '" data-idx="' + k + '">';
          segs += '<button type="button" class="shadow-seg-main" data-action="shadow-seg" data-idx="' + k + '" aria-pressed="' + onk + '">';
          segs += '<span class="shadow-seg-time">' + fmtSec(sg.start) + ' – ' + fmtSec(sg.end) + '</span>';
          if (sh.sub !== 'hide') {
            segs += '<b class="shadow-seg-en">' + esc(sg.en) + '</b>';
            if (sh.sub === 'both') segs += '<span class="shadow-seg-ko">' + esc(sg.ko) + '</span>';
          } else {
            segs += '<span class="shadow-seg-time-only">🙉 자막 숨김 — 눌러서 들어 보세요</span>';
          }
          segs += '</button>';
          segs += '<button type="button" class="mini-btn shadow-seg-mic" data-action="shadow-mic" data-idx="' + k + '" aria-label="이 문장 따라 말하기">🎙️ 따라 말하기</button>';
          segs += '</div>';
        }
        segs += '</div>';
      }
      segsEl.innerHTML = segs;
    }

    /* 7) + 내 유튜브 링크 넣기 */
    var linksEl = document.getElementById('shadowLinks');
    if (linksEl) {
      var lh = '';
      lh += '<div class="shadow-add">';
      lh += '<label class="shadow-add-label" for="shadowUrlInput">+ 내 유튜브 링크 넣기</label>';
      lh += '<div class="shadow-add-row"><input id="shadowUrlInput" class="shadow-url-input" type="text" inputmode="url" autocomplete="off" spellcheck="false" placeholder="+ 내 유튜브 링크 넣기 (https://youtu.be/...)" value="' + esc(sh.urlInput) + '"><button type="button" class="mini-btn shadow-add-btn" data-action="shadow-add-link">넣기</button></div>';
      if (sh.linkError) lh += '<div class="shadow-link-error">⚠️ ' + esc(sh.linkError) + '</div>';
      lh += '<p class="shadow-add-hint">가족이 보고 싶은 유튜브 영상을 붙여 넣으면 클립 목록에 추가돼요. (문장 카드는 기본 3개 클립에만 있어요)</p>';
      lh += '</div>';
      linksEl.innerHTML = lh;
    }

    /* 8) 플레이어 */
    if (clip) ensureShadowPlayer(clip);
    applySpeakingClasses();
  }

  function loadYouTubeAPI(cb) {
    if (window.YT && typeof window.YT.Player === 'function') { cb(); return; }
    yt.pending.push(cb);
    if (yt.loading) return;
    yt.loading = true;
    window.onYouTubeIframeAPIReady = function () {
      yt.loading = false;
      var cbs = (yt.pending || []).slice();
      yt.pending = [];
      for (var i = 0; i < cbs.length; i++) { try { cbs[i](); } catch (e) {} }
    };
    var s = document.createElement('script');
    s.src = 'https://www.youtube.com/iframe_api';
    s.async = true;
    s.onerror = function () {
      yt.loading = false;
      sh.playerError = '유튜브 플레이어를 불러오지 못했어요. 인터넷을 확인하거나 아래 「YouTube에서 열기」로 봐 주세요.';
      renderShadow();
    };
    document.head.appendChild(s);
  }

  function ensureShadowPlayer(clip) {
    if (!clip || sh.playerError) return;
    if (yt.player) {
      if (yt.videoId !== clip.videoId) {
        yt.videoId = clip.videoId;
        try {
          if (typeof yt.player.cueVideoById === 'function') yt.player.cueVideoById(clip.videoId);
          else if (typeof yt.player.loadVideoById === 'function') yt.player.loadVideoById(clip.videoId);
        } catch (e) {}
      }
      return;
    }
    if (yt.creating) return;
    loadYouTubeAPI(function () {
      var cur = shadowClip();
      if (!cur) return;
      if (yt.player) {
        if (yt.videoId !== cur.videoId) {
          yt.videoId = cur.videoId;
          try {
            if (typeof yt.player.cueVideoById === 'function') yt.player.cueVideoById(cur.videoId);
            else if (typeof yt.player.loadVideoById === 'function') yt.player.loadVideoById(cur.videoId);
          } catch (e) {}
        }
        return;
      }
      if (yt.creating) return;
      var host = document.getElementById('shadowPlayer');
      if (!host) return;
      var targetClip = cur;
      yt.creating = true;
      try {
        yt.videoId = targetClip.videoId;
        yt.player = new window.YT.Player('shadowPlayer', {
          videoId: targetClip.videoId,
          playerVars: { playsinline: 1, rel: 0, modestbranding: 1, controls: 1, iv_load_policy: 3 },
          events: {
            onReady: function () {
              yt.creating = false;
              yt.ready = true;
              try { if (yt.player && typeof yt.player.setPlaybackRate === 'function') yt.player.setPlaybackRate(sh.speed); } catch (e) {}
              var ph = document.getElementById('shadowPlayerPh');
              if (ph && ph.parentNode) ph.parentNode.removeChild(ph);
              setTimeout(function () { if (state.tab === 'shadow') renderShadow(); }, 0);
            },
            onStateChange: function (ev) { yt.state = ev && typeof ev.data === 'number' ? ev.data : -1; },
            onError: function () {
              yt.creating = false;
              sh.playerError = '이 영상은 여기에서 재생할 수 없어요. 「YouTube에서 열기」로 확인해 주세요.';
              renderShadow();
            }
          }
        });
        yt.creating = false;
        startShadowTicker();
      } catch (e) {
        yt.creating = false;
        sh.playerError = '유튜브 플레이어를 시작하지 못했어요. 「YouTube에서 열기」로 확인해 주세요.';
        renderShadow();
      }
    });
  }

  function startShadowTicker() {
    if (yt.ticker) return;
    yt.ticker = setInterval(function () {
      if (state.tab !== 'shadow' || !yt.player) return;
      var clip = shadowClip();
      var seg = shadowSeg(clip, sh.segIdx);
      if (!seg) return;
      if (typeof yt.player.getPlayerState !== 'function' || typeof yt.player.getCurrentTime !== 'function') return;
      var st = 1;
      try { st = yt.player.getPlayerState(); } catch (e) { return; }
      if (st !== 1) return;
      var t = 0;
      try { t = Number(yt.player.getCurrentTime()) || 0; } catch (e) { return; }
      if (sh.loop && t >= seg.end) {
        try { yt.player.seekTo(seg.start, true); } catch (e) {}
      }
    }, 200);
  }

  function stopShadowMedia() {
    abortListen('shadow');
    sh.listening = false;
    sh.interim = '';
    if (yt.player && typeof yt.player.pauseVideo === 'function') { try { yt.player.pauseVideo(); } catch (e) {} }
  }

  function playShadowSeg(idx) {
    var clip = shadowClip();
    var seg = shadowSeg(clip, idx);
    if (!seg) return;
    sh.segIdx = idx;
    sh.result = null;
    sh.error = '';
    sh.listening = false;
    abortListen('shadow');
    renderShadow();
    if (yt.player) {
      try { if (typeof yt.player.seekTo === 'function') yt.player.seekTo(seg.start, true); } catch (e) {}
      try { if (typeof yt.player.playVideo === 'function') yt.player.playVideo(); } catch (e) {}
    }
  }

  function setShadowSpeed(v) {
    sh.speed = (v === 0.5 || v === 0.75) ? v : 1.0;
    if (yt.player && typeof yt.player.setPlaybackRate === 'function') { try { yt.player.setPlaybackRate(sh.speed); } catch (e) {} }
    renderShadow();
  }

  function nudgeShadowSeg(d) {
    var clip = shadowClip();
    var seg = shadowSeg(clip, sh.segIdx);
    if (!seg) return;
    var start = Math.max(0, seg.start + d);
    var end = Math.max(start + 3, seg.end + d);
    seg.start = start;
    seg.end = end;
    sh.result = null;
    renderShadow();
    if (yt.player && typeof yt.player.seekTo === 'function') { try { yt.player.seekTo(start, true); } catch (e) {} }
    showToast('구간을 ' + (d > 0 ? '+' : '') + d + '초 옮겼어요 (' + fmtSec(start) + '–' + fmtSec(end) + ')');
  }

  function onShadowMic(idx) {
    var clip = shadowClip();
    var seg = shadowSeg(clip, idx);
    if (!seg) return;
    sh.segIdx = idx;
    if (!SR) {
      sh.textOpen = true;
      sh.error = '이 브라우저에서는 마이크를 쓸 수 없어요. 아래에 직접 입력해 보세요!';
      renderShadow();
      return;
    }
    if (sh.listening) {
      abortListen('shadow');
      sh.listening = false;
      sh.interim = '';
      renderShadow();
      return;
    }
    stopSpeaking();
    sh.listening = true;
    sh.interim = '';
    sh.error = '';
    sh.result = null;
    renderShadow();
    activeListen['shadow'] = listen({
      onInterim: function (text) { sh.interim = text; updateLive('#shadowLive', text, '화면의 문장을 따라 말해 보세요...'); },
      onFinal: function (text) {
        delete activeListen['shadow'];
        sh.listening = false;
        sh.interim = '';
        if (!text) { sh.error = '아무 말도 들리지 않았어요. 한 번 더 따라 말해 볼까요?'; renderShadow(); return; }
        evaluateShadow(idx, text);
      },
      onError: function (code) {
        delete activeListen['shadow'];
        if (code === 'aborted') return;
        sh.listening = false;
        sh.error = errMessage(code);
        renderShadow();
      }
    });
  }

  function evaluateShadow(idx, text) {
    var seg = shadowSeg(shadowClip(), idx);
    if (!seg) return;
    var res = M.scoreSentence(seg.en, text, { threshold: 0.8 });
    res.who = ai.speaker || 'taeho';
    sh.result = res;
    renderShadow();
  }

  function submitShadowText() {
    var val = String(sh.textVal || '').trim();
    if (!val) { sh.error = '영어 문장을 먼저 적어 주세요.'; renderShadow(); return; }
    sh.textOpen = false;
    sh.textVal = '';
    evaluateShadow(sh.segIdx, val);
  }

  function addShadowLink() {
    var raw = String(sh.urlInput || '').trim();
    var vid = parseYouTubeId(raw);
    if (!vid) {
      sh.linkError = '유튜브 주소를 찾지 못했어요. https://youtu.be/… 또는 youtube.com/watch?v=… 주소를 붙여 넣어 주세요.';
      renderShadow();
      return;
    }
    sh.linkError = '';
    for (var i = 0; i < sh.customLinks.length; i++) {
      if (sh.customLinks[i].videoId === vid) { sh.clipId = sh.customLinks[i].id; sh.urlInput = ''; renderShadow(); return; }
    }
    var idx = sh.customLinks.length + 1;
    var id = 'my_' + Date.now().toString(36) + idx;
    sh.customLinks.push({ id: id, videoId: vid, url: raw, label: '🔗 내 영상 ' + idx, custom: true });
    saveShadowLinks();
    sh.clipId = id;
    sh.segIdx = 0;
    sh.result = null;
    sh.error = '';
    sh.urlInput = '';
    renderShadow();
    showToast('내 유튜브 영상을 넣었어요! 🎬');
  }

  function deleteShadowLink(id) {
    var next = [];
    var wasActive = (sh.clipId === id);
    for (var i = 0; i < sh.customLinks.length; i++) if (sh.customLinks[i].id !== id) next.push(sh.customLinks[i]);
    sh.customLinks = next;
    saveShadowLinks();
    if (wasActive) { sh.clipId = ''; sh.segIdx = 0; sh.result = null; }
    renderShadow();
    showToast('내 링크를 지웠어요');
  }

  /* ──────────────────────────── tabs ──────────────────────────── */
  function clearListeningFlags() {
    Object.keys(passRuntime).forEach(function (k) { passRuntime[k].listening = false; passRuntime[k].interim = ''; });
    Object.keys(freeRuntime).forEach(function (k) { freeRuntime[k].listening = false; freeRuntime[k].interim = ''; });
    rp.listening = false;
    rp.interim = '';
    rp.locked = false;
    ai.listening = false;
    ai.interim = '';
  }

  function switchTab(tab) {
    if (tab !== 'pass' && tab !== 'chat' && tab !== 'stamp' && tab !== 'shadow') tab = 'pass';
    var prevTab = state.tab;
    stopSpeaking();
    clearRPTimer();
    rp.speaking = false;
    var keys = Object.keys(activeListen);
    for (var i = 0; i < keys.length; i++) abortListen(keys[i]);
    clearListeningFlags();
    if (prevTab === 'shadow' && tab !== 'shadow') stopShadowMedia();

    state.tab = tab;
    save();
    $all('.view').forEach(function (v) { v.classList.toggle('active', v.id === 'view-' + tab); });
    $all('.tabbar button').forEach(function (b) { b.classList.toggle('active', b.getAttribute('data-tab') === tab); });
    updateHeader();
    if (tab === 'pass') renderPass();
    else if (tab === 'chat') { renderChat(); if (state.rpMode === 'roleplay') maybeAutoSpeak(); else if (state.rpMode === 'ai') aiGreetSpeak(); }
    else if (tab === 'shadow') renderShadow();
    else renderStamp();
    try { window.scrollTo(0, 0); } catch (e) {}
  }

  /* ──────────────────────────── events ──────────────────────────── */
  function onInput(ev) {
    var t = ev.target;
    if (!t || !t.classList) return;
    if (t.id === 'aiGasUrlInput') { ai.urlInput = t.value; return; }
    if (t.id === 'aiCustomSituation') { ai.customSituation = t.value; return; }
    if (t.id === 'aiCustomRole') { ai.customRole = t.value; return; }
    if (t.id === 'shadowUrlInput') { sh.urlInput = t.value; return; }
    if (!t.classList.contains('text-input')) return;
    var kind = t.getAttribute('data-kind');
    if (kind === 'expr') pr(t.getAttribute('data-id')).textVal = t.value;
    else if (kind === 'rp') rp.textVal = t.value;
    else if (kind === 'free') frt(t.getAttribute('data-id')).textVal = t.value;
    else if (kind === 'ai') ai.textVal = t.value;
    else if (kind === 'shadow') sh.textVal = t.value;
  }

  function onKeydown(ev) {
    if (ev.key !== 'Enter') return;
    var t = ev.target;
    if (!t) return;
    if (t.id === 'aiGasUrlInput') {
      ev.preventDefault();
      aiConnect();
      return;
    }
    if (t.id === 'aiCustomSituation' || t.id === 'aiCustomRole') {
      ev.preventDefault();
      aiCustomStart();
      return;
    }
    if (t.id === 'shadowUrlInput') {
      ev.preventDefault();
      addShadowLink();
      return;
    }
    if (!t.classList || !t.classList.contains('text-input')) return;
    ev.preventDefault();
    var kind = t.getAttribute('data-kind');
    if (kind === 'expr') submitExprText(t.getAttribute('data-id'));
    else if (kind === 'rp') submitRPText();
    else if (kind === 'free') submitFreeText(t.getAttribute('data-id'));
    else if (kind === 'ai') submitAiText();
    else if (kind === 'shadow') submitShadowText();
  }

  function closeModal() {
    var m = document.getElementById('modalReset');
    if (m) m.classList.add('hidden');
  }

  function onClick(ev) {
    var t = ev.target && ev.target.closest ? ev.target.closest('[data-action]') : null;
    if (!t) return;
    var act = t.getAttribute('data-action');
    var id = t.getAttribute('data-id');

    switch (act) {
      case 'tab':
        switchTab(t.getAttribute('data-tab'));
        break;

      /* tab 1 */
      case 'listen-expr': {
        var e = exprById(id);
        if (e) speak(e.sentence, { rate: state.speed, pitch: 1.0, label: 'expr-' + id });
        break;
      }
      case 'speed':
        state.speed = parseFloat(t.getAttribute('data-rate')) === 0.8 ? 0.8 : 1.0;
        save();
        renderPass();
        break;
      case 'mic-expr':
        onMicExpr(id);
        break;
      case 'toggle-text': {
        var rt = pr(id);
        rt.textOpen = !rt.textOpen;
        rt.error = '';
        renderPass();
        if (rt.textOpen) {
          var inp = $('[data-expr="' + id + '"] .text-input');
          if (inp) { try { inp.focus(); } catch (err) {} }
        }
        break;
      }
      case 'submit-text':
        submitExprText(id);
        break;

      /* tab 2 · mode + role */
      case 'rp-mode': {
        var mv = t.getAttribute('data-mode');
        var mode = mv === 'free' ? 'free' : (mv === 'ai' ? 'ai' : 'roleplay');
        if (mode === state.rpMode) break;
        state.rpMode = mode;
        save();
        stopSpeaking();
        clearRPTimer();
        rp.speaking = false;
        rp.listening = false;
        var lkeys = Object.keys(activeListen);
        for (var li = 0; li < lkeys.length; li++) abortListen(lkeys[li]);
        clearListeningFlags();
        if (mode === 'roleplay') rpReset(state.rpRole);
        else {
          renderChat();
          if (mode === 'ai') aiGreetSpeak();
        }
        break;
      }
      case 'rp-role': {
        var role = t.getAttribute('data-role') === 'leo' ? 'leo' : 'taeho';
        state.rpRole = role;
        save();
        rpReset(role);
        break;
      }
      case 'rp-toggle-hint':
        rp.hintOpen = !rp.hintOpen;
        renderChat();
        break;
      case 'rp-hint-listen': {
        var cur = DATA.dialogue[rp.idx];
        if (cur) speak(cur.en, { rate: 0.85, pitch: rp.role === 'leo' ? 1.0 : 1.22, label: 'rp-hint' });
        break;
      }
      case 'rp-replay':
        speakPartner();
        break;
      case 'rp-mic':
        onRPMic();
        break;
      case 'rp-toggle-text':
        rp.textOpen = !rp.textOpen;
        rp.error = '';
        renderChat();
        if (rp.textOpen) {
          var rpinp = document.getElementById('rpTextInput');
          if (rpinp) { try { rpinp.focus(); } catch (err2) {} }
        }
        break;
      case 'rp-submit-text':
        submitRPText();
        break;
      case 'rp-skip':
        skipRoleplay();
        break;
      case 'rp-retry':
        rpReset(rp.role);
        break;
      case 'rp-swap': {
        var other = rp.role === 'taeho' ? 'leo' : 'taeho';
        state.rpRole = other;
        save();
        rpReset(other);
        break;
      }
      case 'rp-goto-stamp':
        switchTab('stamp');
        break;

      /* free questions */
      case 'free-listen':
        onFreeListen(id);
        break;
      case 'free-mic':
        onFreeMic(id);
        break;
      case 'free-toggle-text': {
        var fr = frt(id);
        fr.textOpen = !fr.textOpen;
        fr.error = '';
        renderChat();
        if (fr.textOpen) {
          var finp = $('[data-q="' + id + '"] .text-input');
          if (finp) { try { finp.focus(); } catch (err3) {} }
        }
        break;
      }
      case 'free-submit-text':
        submitFreeText(id);
        break;
      case 'free-sample': {
        var fs = frt(id);
        fs.sampleOpen = !fs.sampleOpen;
        renderChat();
        break;
      }
      case 'free-sample-listen': {
        var q = questionById(id);
        if (q) speak(q.sample, { rate: 0.95, pitch: 1.0, label: 'sample-' + id });
        break;
      }

      /* AI 프리토킹 */
      case 'ai-connect':
        aiConnect();
        break;
      case 'ai-chip': {
        var ci = parseInt(t.getAttribute('data-idx'), 10);
        ai.hintIdx = (ai.hintIdx === ci) ? -1 : ci;
        renderChat();
        break;
      }
      case 'ai-chip-listen': {
        var hpi = parseInt(t.getAttribute('data-idx'), 10);
        var chipList = aiStarters();
        if (chipList[hpi]) speak(chipList[hpi].sentence, { rate: 0.92, pitch: 1.0, label: 'ai-chip' });
        break;
      }
      case 'ai-speaker': {
        var newSp = t.getAttribute('data-id') || 'taeho';
        if (newSp === ai.speaker) break;
        if (newSp !== 'taeho' && newSp !== 'mom' && newSp !== 'dad') break;
        stopSpeaking();
        abortListen('ai');
        clearListeningFlags();
        ai.interim = '';
        ai.listening = false;
        aiSwitchSpeaker(newSp);
        renderChat();
        aiGreetSpeak();
        if (state.tab === 'shadow') renderShadow();
        showToast(speakerLabel() + '로 바꿨어요!');
        break;
      }
      case 'ai-scenario': {
        var sid = t.getAttribute('data-id') || AI_SCENARIO_DEFAULT;
        var curSc = aiScenario();
        if (curSc && curSc.id === sid) break;
        stopSpeaking();
        abortListen('ai');
        clearListeningFlags();
        ai.scenario = sid;
        familyBump('scenario', sid);
        ai.threads = {};
        aiSeed();
        var nextSc = aiScenario();
        renderChat();
        aiGreetSpeak();
        showToast((nextSc ? nextSc.label : '상황') + ' 으로 바꿨어요!');
        break;
      }
      case 'ai-scenario-del': {
        var delId = t.getAttribute('data-id');
        if (delId) aiCustomDelete(delId);
        break;
      }
      case 'ai-custom-open': {
        ai.customOpen = true;
        ai.customError = '';
        renderChat();
        var sitInp = document.getElementById('aiCustomSituation');
        if (sitInp) { try { sitInp.focus(); } catch (e) {} }
        break;
      }
      case 'ai-custom-cancel': {
        ai.customOpen = false;
        ai.customError = '';
        ai.customSituation = '';
        ai.customRole = '';
        renderChat();
        break;
      }
      case 'ai-custom-start': {
        aiCustomStart();
        break;
      }
      case 'ai-review': {
        if (ai.reviewLoading) break;
        if (!aiUserCount()) {
          showToast('먼저 한마디 말한 뒤에 피드백을 볼 수 있어요! 💬');
          break;
        }
        aiOpenReview();
        break;
      }
      case 'ai-review-close': {
        ai.reviewOpen = false;
        renderChat();
        break;
      }
      case 'ai-review-restart': {
        aiResetConversation();
        showToast('새 대화를 시작해요! 🤖');
        break;
      }
      case 'ai-review-listen': {
        var rvi = parseInt(t.getAttribute('data-idx'), 10);
        var rvv = ai.review && ai.review.recommended ? ai.review.recommended[rvi] : null;
        if (rvv && rvv.en) speak(rvv.en, { rate: 0.85, pitch: 1.0, label: 'ai-review-' + rvi });
        break;
      }
      case 'ai-replay': {
        var ri = parseInt(t.getAttribute('data-idx'), 10);
        var rm = ai.messages[ri];
        if (rm && rm.role === 'leo') speak(rm.text, { rate: aiRate, pitch: buddyPitch(), label: 'ai-' + ri });
        break;
      }
      case 'ai-better-listen': {
        var bi = parseInt(t.getAttribute('data-idx'), 10);
        var bm = ai.messages[bi];
        if (bm && bm.better) speak(bm.better, { rate: 0.85, pitch: 1.0, label: 'ai-better-' + bi });
        break;
      }
      case 'free-better-listen': {
        var fb = frt(id);
        if (fb.better && fb.better.better) speak(fb.better.better, { rate: 0.85, pitch: 1.0, label: 'free-better-' + id });
        break;
      }
      case 'ai-toggle-ko': {
        var ki = parseInt(t.getAttribute('data-idx'), 10);
        var km = ai.messages[ki];
        if (km) { km.koOpen = !km.koOpen; renderChat(); }
        break;
      }
      case 'ai-mic':
        onAiMic();
        break;
      case 'ai-send-text':
        submitAiText();
        break;
      case 'ai-reset':
        stopSpeaking();
        abortListen('ai');
        clearListeningFlags();
        aiSeed();
        renderChat();
        aiGreetSpeak();
        showToast('새 대화를 시작해요! 🤖');
        break;

      /* tab 3 */
      case 'day-toggle': {
        var dk = t.getAttribute('data-day');
        if (Object.prototype.hasOwnProperty.call(state.days, dk)) {
          state.days[dk] = !state.days[dk];
          save();
          renderStamp();
        }
        break;
      }
      case 'rating':
        state.rating = t.getAttribute('data-rating');
        save();
        renderStamp();
        break;
      case 'parent-stamp':
        state.parentStamp = new Date().toISOString();
        save();
        renderStamp();
        showToast('엄빠 확인 도장을 찍었어요! ⭐');
        break;
      case 'reset-open': {
        var modal = document.getElementById('modalReset');
        if (modal) modal.classList.remove('hidden');
        break;
      }
      case 'reset-cancel':
        closeModal();
        break;
      case 'reset-confirm': {
        closeModal();
        var keepTab = state.tab;
        passRuntime = {};
        freeRuntime = {};
        ai.threads = {};
        aiSeed();
        state = defaultState();
        state.tab = keepTab;
        rpReset(state.rpRole);
        save();
        updateHeader();
        if (state.tab === 'pass') renderPass();
        else if (state.tab === 'chat') renderChat();
        else if (state.tab === 'shadow') renderShadow();
        else renderStamp();
        showToast('기록을 모두 지웠어요 🧹');
        break;
      }
      /* 🌟 v5 · v6 — 저장장 · AI 속도 · 가족 기록판 · 말랑이 친구 · 쉐도잉 */
      case 'star-expr': {
        var ssrc = t.getAttribute('data-src');
        if (ssrc === 'ai') {
          var si = parseInt(t.getAttribute('data-idx'), 10);
          var sm = ai.messages[si];
          if (sm && sm.better) toggleSavedExpr({ en: sm.better, ko: sm.betterKo || '', who: sm.who || ai.speaker, src: 'AI 프리토킹' });
        } else if (ssrc === 'free') {
          var sfid = t.getAttribute('data-id');
          var sfb = frt(sfid).better;
          if (sfb && sfb.better) toggleSavedExpr({ en: sfb.better, ko: sfb.betterKo || '', who: ai.speaker, src: '자유 질문' });
        } else if (ssrc === 'review') {
          var sri = parseInt(t.getAttribute('data-idx'), 10);
          var srv = ai.review && ai.review.recommended ? ai.review.recommended[sri] : null;
          if (srv) toggleSavedExpr({ en: srv.en, ko: srv.ko || '', who: (ai.review && ai.review.who) || ai.speaker, src: '대화 피드백' });
        }
        if (state.tab === 'chat') renderChat();
        else if (state.tab === 'stamp') renderStamp();
        break;
      }
      case 'saved-filter': {
        var sw = t.getAttribute('data-who') || 'all';
        savedFilter = (sw === 'taeho' || sw === 'mom' || sw === 'dad') ? sw : 'all';
        renderStamp();
        break;
      }
      case 'saved-listen': {
        var slid = t.getAttribute('data-id');
        for (var sli = 0; sli < savedExprs.length; sli++) {
          if (savedExprs[sli].id === slid) { speak(savedExprs[sli].en, { rate: 0.85, pitch: 1.0, label: 'saved-' + slid }); break; }
        }
        break;
      }
      case 'saved-del': {
        var sdid = t.getAttribute('data-id');
        for (var sdi = 0; sdi < savedExprs.length; sdi++) {
          if (savedExprs[sdi].id === sdid) { savedExprs.splice(sdi, 1); saveSavedExprs(); showToast('저장한 표현을 지웠어요'); break; }
        }
        renderStamp();
        break;
      }
      case 'ai-rate': {
        var nr = parseFloat(t.getAttribute('data-rate')) === 0.75 ? 0.75 : 0.95;
        if (nr === aiRate) break;
        aiRate = nr;
        saveAiRate();
        renderChat();
        showToast(nr === 0.75 ? '🐢 천천히 (0.75x)로 바꿨어요' : '보통 (0.95x)로 바꿨어요');
        break;
      }
      case 'buddy-pick': {
        var bid = t.getAttribute('data-id') || 'leo';
        var bok = false;
        for (var bpi = 0; bpi < BUDDIES.length; bpi++) if (BUDDIES[bpi].id === bid) bok = true;
        if (!bok || bid === buddyId) break;
        buddyId = bid;
        saveBuddyId();
        renderChat();
        showToast(currentBuddy().name + ' 친구로 바꿨어요! 🐾');
        break;
      }
      case 'buddy-replay': {
        if (ai.busy) { showToast('조금만 기다려 줘! 🤖'); break; }
        var blIdx = -1;
        for (var bli = ai.messages.length - 1; bli >= 0; bli--) {
          if (ai.messages[bli].role === 'leo' && ai.messages[bli].text) { blIdx = bli; break; }
        }
        if (blIdx < 0) { showToast('아직 들려줄 대답이 없어요!'); break; }
        speak(ai.messages[blIdx].text, { rate: aiRate, pitch: buddyPitch(), label: 'ai-' + blIdx });
        break;
      }
      case 'shadow-clip': {
        var scid = t.getAttribute('data-id') || '';
        if (!scid || scid === sh.clipId) break;
        stopShadowMedia();
        sh.clipId = scid;
        sh.segIdx = 0;
        sh.result = null;
        sh.error = '';
        sh.textOpen = false;
        renderShadow();
        break;
      }
      case 'shadow-seg': {
        playShadowSeg(parseInt(t.getAttribute('data-idx'), 10) || 0);
        break;
      }
      case 'shadow-loop': {
        sh.loop = !sh.loop;
        renderShadow();
        if (sh.loop) {
          var lseg = shadowSeg(shadowClip(), sh.segIdx);
          if (lseg && yt.player && typeof yt.player.seekTo === 'function') { try { yt.player.seekTo(lseg.start, true); } catch (e) {} }
        }
        showToast(sh.loop ? '🔁 구간 반복 켜졌어요!' : '구간 반복을 껐어요');
        break;
      }
      case 'shadow-speed':
        setShadowSpeed(parseFloat(t.getAttribute('data-rate')));
        break;
      case 'shadow-sub': {
        var smode = t.getAttribute('data-mode');
        sh.sub = (smode === 'en' || smode === 'hide') ? smode : 'both';
        renderShadow();
        break;
      }
      case 'shadow-nudge':
        nudgeShadowSeg(parseInt(t.getAttribute('data-d'), 10) || 0);
        break;
      case 'shadow-mic':
        onShadowMic(parseInt(t.getAttribute('data-idx'), 10) || 0);
        break;
      case 'shadow-toggle-text':
        sh.textOpen = !sh.textOpen;
        sh.error = '';
        renderShadow();
        if (sh.textOpen) {
          var stinp = document.getElementById('shadowTextInput');
          if (stinp) { try { stinp.focus(); } catch (err4) {} }
        }
        break;
      case 'shadow-submit-text':
        submitShadowText();
        break;
      case 'shadow-add-link':
        addShadowLink();
        break;
      case 'shadow-link-del': {
        var dlid = t.getAttribute('data-id');
        if (dlid) deleteShadowLink(dlid);
        break;
      }
      default:
        break;
    }
  }

  /* ──────────────────────────── init ──────────────────────────── */
  function init() {
    if (!SR) document.body.classList.add('no-sr');
    aiSeed();
    var art = document.getElementById('titleArt');
    if (art) art.innerHTML = islandSVG('t');
    updateHeader();
    switchTab(state.tab || 'pass');
    document.addEventListener('click', onClick);
    document.addEventListener('input', onInput);
    document.addEventListener('keydown', onKeydown);
    var modal = document.getElementById('modalReset');
    if (modal) {
      modal.addEventListener('click', function (ev) {
        if (ev.target === modal) closeModal();
      });
    }
    if ('serviceWorker' in navigator) {
      window.addEventListener('load', function () {
        try { navigator.serviceWorker.register('sw.js').catch(function () {}); } catch (e) {}
      });
    }
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
