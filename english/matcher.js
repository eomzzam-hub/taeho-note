/* Taeho's English Quest — English sentence matcher / scorer (no dependencies)
 * Works in the browser (window.EnglishMatcher) and in CommonJS.
 *
 *   EnglishMatcher.scoreSentence(target, spoken, { threshold: 0.8 })
 *   EnglishMatcher.evaluateFreeAnswer(question, text)
 *   EnglishMatcher.normalizeKeys(text)
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.EnglishMatcher = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  /* Contractions → expanded words (with and without apostrophes, as STT often drops them). */
  var CONTRACTIONS = {
    "i'm": 'i am', "i'd": 'i would', "i'll": 'i will', "i've": 'i have',
    "you're": 'you are', "you'd": 'you would', "you'll": 'you will', "you've": 'you have',
    "we're": 'we are', "we'd": 'we would', "we'll": 'we will', "we've": 'we have',
    "they're": 'they are', "they'd": 'they would', "they'll": 'they will', "they've": 'they have',
    "he's": 'he is', "he'd": 'he would', "he'll": 'he will',
    "she's": 'she is', "she'd": 'she would', "she'll": 'she will',
    "it's": 'it is', "that's": 'that is', "what's": 'what is', "there's": 'there is',
    "who's": 'who is', "here's": 'here is', "where's": 'where is',
    "let's": 'let us',
    "don't": 'do not', "doesn't": 'does not', "didn't": 'did not',
    "can't": 'can not', 'cannot': 'can not', "won't": 'will not',
    "isn't": 'is not', "aren't": 'are not', "wasn't": 'was not', "weren't": 'were not',
    "haven't": 'have not', "hasn't": 'has not', "hadn't": 'had not',
    "wouldn't": 'would not', "shouldn't": 'should not', "couldn't": 'could not', "mustn't": 'must not',
    'gonna': 'going to', 'wanna': 'want to', 'gotta': 'got to',

    /* apostrophe-less STT forms */
    'im': 'i am', 'ive': 'i have', 'youre': 'you are', 'youd': 'you would', 'youll': 'you will', 'youve': 'you have',
    'weve': 'we have', 'wed': 'we would',
    'theyre': 'they are', 'theyd': 'they would', 'theyll': 'they will', 'theyve': 'they have',
    'hes': 'he is', 'shes': 'she is', 'its': 'it is', 'thats': 'that is', 'whats': 'what is', 'theres': 'there is',
    'lets': 'let us',
    'dont': 'do not', 'doesnt': 'does not', 'didnt': 'did not', 'cant': 'can not', 'wont': 'will not',
    'isnt': 'is not', 'arent': 'are not', 'wasnt': 'was not', 'werent': 'were not',
    'havent': 'have not', 'hasnt': 'has not', 'hadnt': 'had not',
    'wouldnt': 'would not', 'shouldnt': 'should not', 'couldnt': 'could not', 'mustnt': 'must not'
  };

  /* Number / ordinal words → digits so "5" matches "five" and "first" matches "1st". */
  var NUMBERS = {
    zero: '0', one: '1', two: '2', three: '3', four: '4', five: '5', six: '6', seven: '7',
    eight: '8', nine: '9', ten: '10', eleven: '11', twelve: '12', thirteen: '13', fourteen: '14',
    fifteen: '15', sixteen: '16', seventeen: '17', eighteen: '18', nineteen: '19', twenty: '20',
    thirty: '30', forty: '40', fifty: '50', sixty: '60', seventy: '70', eighty: '80', ninety: '90',
    hundred: '100', first: '1st', third: '3rd'
  };

  /* Common STT homophones → one shared key. */
  var SOUND_ALIKE = {
    to: '2', too: '2',
    for: '4',
    won: '1',
    sun: 'sun', son: 'sun',
    hour: 'hour', our: 'hour',
    see: 'see', sea: 'see',
    hear: 'hear', here: 'hear',
    meet: 'meet', meat: 'meet',
    right: 'right', write: 'right',
    wait: 'wait', weight: 'wait',
    buy: 'buy', by: 'buy', bye: 'buy',
    wood: 'would', would: 'would',
    hi: 'hi', high: 'hi',
    which: 'which', witch: 'which',
    know: 'know', no: 'know',
    new: 'new', knew: 'new',
    night: 'night', knight: 'night',
    piece: 'piece', peace: 'piece',
    plain: 'plain', plane: 'plain',
    blue: 'blue', blew: 'blue',
    dear: 'dear', deer: 'dear',
    way: 'way', weigh: 'way',
    week: 'week', weak: 'week',
    whole: 'whole', hole: 'whole',
    break: 'break', brake: 'break'
  };

  /* Filler sounds dropped from speech. */
  var FILLERS = ['uh', 'um', 'uhh', 'umm', 'er', 'ah', 'eh', 'hmm', 'mm', 'mhm', 'huh'];

  function canonToken(tok) {
    if (Object.prototype.hasOwnProperty.call(NUMBERS, tok)) return NUMBERS[tok];
    if (Object.prototype.hasOwnProperty.call(SOUND_ALIKE, tok)) return SOUND_ALIKE[tok];
    return tok;
  }

  /* Split text into display units (original word spelling) each with canonical keys. */
  function parseUnits(text) {
    var orig = String(text == null ? '' : text).replace(/[\u2018\u2019\u02bc`]/g, "'");
    var words = orig.match(/[A-Za-z0-9]+(?:'[A-Za-z0-9]+)*/g) || [];
    var units = [];
    for (var i = 0; i < words.length; i++) {
      var w = words[i];
      var low = w.toLowerCase();
      var expanded;
      if (Object.prototype.hasOwnProperty.call(CONTRACTIONS, low)) {
        expanded = CONTRACTIONS[low].split(' ');
      } else if (low.indexOf("'") > 0) {
        expanded = [low.replace(/'/g, '')];
      } else {
        expanded = [low];
      }
      var keys = [];
      for (var j = 0; j < expanded.length; j++) {
        var k = canonToken(expanded[j]);
        if (FILLERS.indexOf(k) < 0) keys.push(k);
      }
      if (!keys.length) continue;
      units.push({ display: w, keys: keys });
    }
    return units;
  }

  function normalizeKeys(text) {
    var units = parseUnits(text);
    var out = [];
    for (var i = 0; i < units.length; i++) out = out.concat(units[i].keys);
    return out;
  }

  /* Levenshtein distance (small strings). */
  function lev(a, b) {
    var n = a.length, m = b.length;
    if (n === 0) return m;
    if (m === 0) return n;
    var prev = new Array(m + 1), cur = new Array(m + 1), i, j;
    for (j = 0; j <= m; j++) prev[j] = j;
    for (i = 1; i <= n; i++) {
      cur[0] = i;
      for (j = 1; j <= m; j++) {
        var cost = a.charAt(i - 1) === b.charAt(j - 1) ? 0 : 1;
        cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost);
      }
      var tmp = prev; prev = cur; cur = tmp;
    }
    return prev[m];
  }

  function keysMatch(a, b) {
    if (a === b) return true;
    var minLen = Math.min(a.length, b.length);
    if (minLen < 4) return false;
    var d = lev(a, b);
    var maxD = minLen >= 8 ? 2 : 1;
    return d <= maxD;
  }

  /* Align target keys to spoken keys.
   * Returns per-target status: 'ok' | 'missed' (not spoken) | 'wrong' (a different word was spoken in its place)
   * plus the number of extra spoken words. */
  function align(targetKeys, spokenKeys) {
    var n = targetKeys.length, m = spokenKeys.length;
    var dp = [];
    var i, j;
    for (i = 0; i <= n; i++) {
      dp.push(new Array(m + 1).fill(0));
    }
    for (i = n - 1; i >= 0; i--) {
      for (j = m - 1; j >= 0; j--) {
        if (keysMatch(targetKeys[i], spokenKeys[j])) {
          dp[i][j] = dp[i + 1][j + 1] + 2;
        } else {
          dp[i][j] = Math.max(dp[i + 1][j] - 1, dp[i][j + 1] - 1, dp[i + 1][j + 1] - 1);
        }
      }
    }
    var status = new Array(n).fill('missed');
    var extras = 0;
    i = 0; j = 0;
    while (i < n && j < m) {
      if (keysMatch(targetKeys[i], spokenKeys[j]) && dp[i][j] === dp[i + 1][j + 1] + 2) {
        status[i] = 'ok';
        i++; j++;
      } else if (dp[i][j] === dp[i + 1][j + 1] - 1) {
        status[i] = 'wrong';
        i++; j++;
      } else if (dp[i][j] === dp[i + 1][j] - 1) {
        status[i] = 'missed';
        i++;
      } else {
        extras++;
        j++;
      }
    }
    while (i < n) { status[i] = 'missed'; i++; }
    while (j < m) { extras++; j++; }
    return { status: status, extras: extras };
  }

  /* Score one spoken attempt against the target sentence. */
  function scoreSentence(target, spoken, opts) {
    opts = opts || {};
    var threshold = typeof opts.threshold === 'number' ? opts.threshold : 0.8;
    var targetUnits = parseUnits(target);
    var spokenUnits = parseUnits(spoken);
    var targetKeys = [];
    var keyUnit = [];
    var u, k, i;
    for (u = 0; u < targetUnits.length; u++) {
      for (k = 0; k < targetUnits[u].keys.length; k++) {
        targetKeys.push(targetUnits[u].keys[k]);
        keyUnit.push(u);
      }
    }
    var spokenKeys = [];
    for (u = 0; u < spokenUnits.length; u++) spokenKeys = spokenKeys.concat(spokenUnits[u].keys);

    var total = targetKeys.length;
    var transcript = String(spoken == null ? '' : spoken).trim();
    if (!total || !spokenKeys.length) {
      return {
        score: 0,
        passed: false,
        threshold: threshold,
        units: targetUnits.map(function (un) { return { display: un.display, status: 'missed' }; }),
        matched: 0,
        total: total,
        extras: 0,
        transcript: transcript
      };
    }

    var res = align(targetKeys, spokenKeys);
    var matched = 0;
    for (i = 0; i < res.status.length; i++) if (res.status[i] === 'ok') matched++;

    /* Fold per-key status back into display words. */
    var perUnit = [];
    for (u = 0; u < targetUnits.length; u++) perUnit.push([]);
    for (i = 0; i < res.status.length; i++) perUnit[keyUnit[i]].push(res.status[i]);
    var units = targetUnits.map(function (un, idx) {
      var st = perUnit[idx];
      var okCount = st.filter(function (s) { return s === 'ok'; }).length;
      var status;
      if (okCount === st.length) status = 'ok';
      else if (st.indexOf('wrong') >= 0) status = 'wrong';
      else status = 'missed';
      return { display: un.display, status: status };
    });

    var ratio = matched / total;
    var extraPenalty = Math.min(0.2, 0.05 * res.extras);
    var score = Math.round(100 * Math.max(0, ratio * (1 - extraPenalty)));
    score = Math.max(0, Math.min(100, score));

    return {
      score: score,
      passed: score >= Math.round(threshold * 100),
      threshold: threshold,
      units: units,
      matched: matched,
      total: total,
      extras: res.extras,
      transcript: transcript
    };
  }

  /* Rule-based evaluation of a free answer (Page 2 Speaking Mission). */
  function evaluateFreeAnswer(question, text) {
    var raw = String(text == null ? '' : text).trim();
    var low = raw.toLowerCase().replace(/[\u2018\u2019]/g, "'").replace(/[^a-z0-9' ]+/g, ' ').replace(/\s+/g, ' ').trim();
    var words = low ? low.split(' ') : [];
    var wordCount = words.length;
    var hasBecause = /\b(because|coz|cuz|cause|cos)\b/.test(' ' + low + ' ');
    var hasBecauseSpelled = /\bbecause\b/.test(' ' + low + ' ');
    var keywords = (question && question.keywords ? question.keywords : []).map(function (x) { return String(x).toLowerCase(); });
    var hits = [];
    for (var i = 0; i < keywords.length; i++) {
      var kw = keywords[i];
      var hit = false;
      for (var j = 0; j < words.length; j++) {
        var t = words[j];
        if (t === kw) { hit = true; break; }
        if (kw.length >= 4 && t.length >= 4 && (t.indexOf(kw) === 0 || kw.indexOf(t) === 0)) { hit = true; break; }
      }
      if (hit && hits.indexOf(kw) < 0) hits.push(kw);
    }
    var enoughWords = wordCount >= 5;
    var cleared = enoughWords && hasBecause;
    var level, headline, tip;
    if (cleared && hits.length >= 1) {
      level = 'gold';
      headline = '완벽해요! because로 이유도 말하고, 질문 낱말도 콕 집었어요 🌟';
      tip = '이제 자연스럽게 말하는 속도만 올려 보자!';
    } else if (cleared) {
      level = 'green';
      headline = '통과! because로 이유까지 말했어요 🎉';
      tip = '질문에 나온 낱말(' + (keywords[0] || '') + ' 처럼)도 넣어 주면 더 멋져요!';
    } else if (wordCount >= 3 && !hasBecause) {
      level = 'amber';
      headline = '좋은 시작이에요! 왜 그런지 because를 붙여 말해 보세요 💡';
      tip = '예: I would ... because ...';
    } else if (hasBecause && !enoughWords) {
      level = 'amber';
      headline = 'because는 좋아요! 문장을 5낱말 이상으로 조금 더 길게 말해 볼까요?';
      tip = '주어 + 동사 + because + 이유 순서로 이어 말해 봐요.';
    } else {
      level = 'red';
      headline = '조금만 더! 내 생각을 5낱말 이상, because로 이유까지 말해 보세요 🌱';
      tip = '힌트: ' + (question && question.start ? question.start : 'I would ... because ...');
    }
    return {
      transcript: raw,
      wordCount: wordCount,
      hasBecause: hasBecause,
      hasBecauseSpelled: hasBecauseSpelled,
      keywordHits: hits,
      chips: { words: enoughWords, because: hasBecause, keyword: hits.length >= 1 },
      cleared: cleared,
      level: level,
      headline: headline,
      tip: tip
    };
  }

  return {
    scoreSentence: scoreSentence,
    evaluateFreeAnswer: evaluateFreeAnswer,
    normalizeKeys: normalizeKeys,
    keysMatch: keysMatch,
    _contract: CONTRACTIONS
  };
});
