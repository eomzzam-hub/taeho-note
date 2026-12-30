/* Taeho's English Quest — Week 01 content data (2027.01.04 - 01.10) · 초4~6 쉬운 버전 */
(function () {
  'use strict';

  window.QUEST_DATA = {
    week: {
      no: 'WEEK 01',
      dates: '2027.01.04 - 01.10',
      title: "Taeho's English Quest",
      subtitle: 'Exploring the New Village!',
      level: '초4~6'
    },

    /* ── 핵심 패턴 4개 (초4~6 쉬운 버전) ── */
    expressions: [
      {
        id: 'e1',
        no: '01',
        patternHtml: '<mark>Do you want to</mark> [동사]?',
        patternKo: '~하고 싶어? / ~할래?',
        nuance: "친구한테 '같이 ~할래?'라고 물어볼 때 제일 많이 써요!",
        sentence: 'Do you want to go to the woods?',
        sentenceKo: '우리 숲에 갈래?',
        tip: 'want to → 워너',
        tipDetail: '부드럽게 이어 말해요!'
      },
      {
        id: 'e2',
        no: '02',
        patternHtml: "<mark>Let's</mark> [동사]!",
        patternKo: '우리 ~하자!',
        nuance: "같이 할 일을 신나게 제안할 때 써요. Let's 뒤에는 동사원형!",
        sentence: "Let's check the map first!",
        sentenceKo: '지도부터 먼저 보자!',
        tip: "Let's → 레츠",
        tipDetail: '짧고 가볍게 말해요!'
      },
      {
        id: 'e3',
        no: '03',
        patternHtml: '<mark>What should we</mark> [동사]?',
        patternKo: '우리 뭐 ~할까?',
        nuance: '뭘 챙길지, 뭘 할지 같이 정할 때 써요.',
        sentence: 'What should we bring today?',
        sentenceKo: '오늘 뭐 챙길까?',
        tip: 'should → 슈드',
        tipDetail: 'l 소리는 안 나요!'
      },
      {
        id: 'e4',
        no: '04',
        patternHtml: '<mark>We should</mark> [동사] before [시간].',
        patternKo: '~ 전에 ~해야 해.',
        nuance: '돌아올 시간을 약속할 때 딱 좋아요.',
        sentence: 'We should go home before five.',
        sentenceKo: '5시 전에 집에 가야 해.',
        tip: 'go home → 고 홈',
        tipDetail: '자연스럽게 이어 말해요!'
      }
    ],

    /* ── 실전 대화 8줄 (태호 ↔ 레오) ── */
    dialogue: [
      { who: 'taeho', en: 'Hi, Leo! Do you want to go to the woods?', ko: '안녕, 레오! 숲에 갈래?' },
      { who: 'leo',   en: 'Yes! That sounds fun!', ko: '응! 재밌겠다!' },
      { who: 'taeho', en: "Let's check the map first!", ko: '지도부터 먼저 보자!' },
      { who: 'leo',   en: 'Good idea! What should we bring today?', ko: '좋은 생각이야! 오늘 뭐 챙길까?' },
      { who: 'taeho', en: "Let's bring water and snacks in our bag.", ko: '가방에 물이랑 간식 챙기자.' },
      { who: 'leo',   en: 'Okay! And a flashlight too.', ko: '좋아! 손전등도 챙기자.' },
      { who: 'taeho', en: 'We should go home before five.', ko: '5시 전에 집에 가야 해.' },
      { who: 'leo',   en: "Got it! Are you ready? Let's go!", ko: '알았어! 준비됐어? 출발!' }
    ],

    /* ── 자유 질문 3개 (생각 말하기) ── */
    questions: [
      {
        id: 'q1',
        no: '1',
        en: 'Where do you want to go first? Why?',
        ko: '어디에 먼저 가고 싶어? 왜?',
        start: 'I want to go to ... because ...',
        sample: 'I want to go to the park because it is fun.',
        keywords: ['go', 'first', 'want', 'park', 'woods', 'beach', 'zoo', 'sea', 'play', 'home', 'school', 'store', 'shop', 'friend', 'grandma', 'mountain', 'camp', 'river']
      },
      {
        id: 'q2',
        no: '2',
        en: 'What do you want to bring in your bag?',
        ko: '가방에 뭐 챙기고 싶어?',
        start: 'I want to bring ... because ...',
        sample: 'I want to bring water and snacks because I get hungry.',
        keywords: ['bring', 'bag', 'want', 'water', 'snack', 'snacks', 'food', 'juice', 'fruit', 'apple', 'banana', 'milk', 'candy', 'sandwich', 'book', 'toy', 'hat', 'jacket', 'umbrella', 'camera', 'flashlight', 'map']
      },
      {
        id: 'q3',
        no: '3',
        en: 'What should we do if it rains?',
        ko: '비가 오면 우리 뭐 할까?',
        start: 'We should ... because ...',
        sample: "We should go home because we don't want to get wet.",
        keywords: ['go', 'home', 'should', 'rain', 'rains', 'umbrella', 'stay', 'inside', 'play', 'read', 'book', 'game', 'watch', 'movie', 'dry', 'wet', 'wait', 'sleep', 'cook']
      }
    ],

    nextWeek: {
      label: 'Next Week · Week 02 (1/11)',
      title: 'At the Airport!',
      sub: '나트랑 여행 실전 영어'
    }
  };
})();
