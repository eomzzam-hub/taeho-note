/* Taeho's English Quest — Week 01 content data (2027.01.04 - 01.10) */
(function () {
  'use strict';

  window.QUEST_DATA = {
    week: {
      no: 'WEEK 01',
      dates: '2027.01.04 - 01.10',
      title: "Taeho's English Quest",
      subtitle: 'Exploring the New Village!',
      level: '초6+'
    },

    /* ── 핵심 패턴 4개 (PDF 1쪽 KEY EXPRESSIONS) ── */
    expressions: [
      {
        id: 'e1',
        no: '01',
        patternHtml: '<mark>Are you up for</mark> [~ing / noun]?',
        patternKo: '~할 생각 있어? / 같이 ~할래?',
        nuance: "친구에게 부담 없이 '같이 ~할래?'라고 물을 때. up for 뒤에는 명사나 동명사(-ing)가 와요!",
        sentence: 'Are you up for checking out the old trail?',
        sentenceKo: '오늘 낯선 숲 길을 같이 탐험할 생각 있어?',
        tip: 'up for → 업퍼',
        tipDetail: 'f 소리는 살짝 부드럽게'
      },
      {
        id: 'e2',
        no: '02',
        patternHtml: "<mark>Why don't we</mark> [verb]?",
        patternKo: '우리 ~하는 게 어때?',
        nuance: '둘 다 함께 할 일을 부드럽게 제안할 때. Why don\'t we 뒤에는 꼭 동사원형!',
        sentence: "Why don't we check the old map first?",
        sentenceKo: '그럼 지도부터 먼저 볼까?',
        tip: "Why don't we → 와이돈위",
        tipDetail: "don't의 t는 거의 목음"
      },
      {
        id: 'e3',
        no: '03',
        patternHtml: "<mark>Let's bring</mark> ... just in case.",
        patternKo: '혹시 모르니 ... 챙기자.',
        nuance: "'혹시 모르니, 만약을 대비해서'. 챙길 물건 뒤에 붙여서 말해요.",
        sentence: "Let's bring a flashlight and water just in case.",
        sentenceKo: '혹시 모르니 손전등과 물을 챙기자.',
        tip: 'just in case → 저스틴 케이스',
        tipDetail: '빠르게 이어서 한 번에'
      },
      {
        id: 'e4',
        no: '04',
        patternHtml: "<mark>We'd better head back before</mark> ...",
        patternKo: '... 전에 돌아오는 게 좋겠어.',
        nuance: "We'd better = We had better. '슬슬 ~해야 해'라고 조심스럽게 말할 때 써요.",
        sentence: "We'd better head back before the sun goes down.",
        sentenceKo: '해가 지기 전에 돌아가는 게 좋겠어.',
        tip: "We'd better → 윌 베러",
        tipDetail: 'd 와 b 를 붙여 / head back → 핸 백'
      }
    ],

    /* ── 실전 대화 8줄 (PDF 1쪽 REAL DIALOGUE) ── */
    dialogue: [
      { who: 'taeho', en: 'Hey, Leo! Are you up for exploring the hillside woods today?', ko: '오늘 뒷산 숲 같이 탐험할 생각 있어?' },
      { who: 'leo',   en: "Count me in! It's worth checking out. I saw something shiny.", ko: '당연히 좋지! 가 볼 만해. 반짝이는 걸 봤거든.' },
      { who: 'taeho', en: "Then why don't we leave now? We have one hour before sunset.", ko: '그럼 지금 출발하는 게 어때? 해 지기까지 한 시간 있어.' },
      { who: 'leo',   en: 'Sounds awesome! Wait, what should we bring with us?', ko: '좋아! 근데 뭐 챙겨 가야 하지?' },
      { who: 'taeho', en: "Let's bring flashlights and water just in case. And a rope!", ko: '혹시 모르니 손전등이랑 물 챙기자. 밧줄도!' },
      { who: 'leo',   en: "Good call! I'll grab my backpack and meet you at the old sign.", ko: '좋은 생각이야! 가방 챙겨서 옛 안내판에서 만나자.' },
      { who: 'taeho', en: "We'd better head back before it gets dark. My mom will worry.", ko: '어두워지기 전에 돌아오는 게 좋겠어. 엄마가 걱정하실 거야.' },
      { who: 'leo',   en: "Deal! Let's go find those glowing stones!", ko: '좋아, 가자! 빛나는 돌을 찾으러!' }
    ],

    /* ── 자유 질문 3개 (PDF 2쪽 Speaking Mission STEP 2) ── */
    questions: [
      {
        id: 'q1',
        no: '1',
        en: 'Which spot on a new island would you explore first, and why?',
        ko: '새 섬에서 어디를 먼저 탐험하고 싶어? 왜?',
        start: "I'd explore ... first because ...",
        sample: "I'd explore the waterfall first because I want to see the shiny stones there.",
        keywords: ['island', 'spot', 'explore', 'first', 'trail', 'waterfall', 'beach', 'woods', 'cave', 'hill', 'forest', 'tree', 'river', 'lake', 'park', 'village', 'market', 'mountain', 'stone', 'shiny']
      },
      {
        id: 'q2',
        no: '2',
        en: 'What three items would you definitely pack in your backpack?',
        ko: '배낭에 꼭 챙길 세 가지는 뭐야?',
        start: "I'd pack ..., ... and ... because ...",
        sample: "I'd pack a flashlight, a map and some water because we might get lost.",
        keywords: ['pack', 'backpack', 'bring', 'take', 'three', 'item', 'flashlight', 'water', 'rope', 'map', 'snack', 'jacket', 'shoes', 'food', 'camera', 'hat']
      },
      {
        id: 'q3',
        no: '3',
        en: 'What would you do if you met a shy creature in the woods?',
        ko: '숲에서 수줍은 생물을 만나면 어떻게 할 거야?',
        start: 'I would ... because ...',
        sample: 'I would smile and wave slowly because I do not want to scare it.',
        keywords: ['creature', 'woods', 'shy', 'friend', 'help', 'smile', 'quiet', 'quietly', 'kind', 'wave', 'hello', 'share', 'treat', 'food', 'slowly', 'careful', 'scared', 'scare']
      }
    ],

    nextWeek: {
      label: 'Next Week · Week 02 (1/11)',
      title: 'At the Airport!',
      sub: '나트랑 여행 실전 영어'
    }
  };
})();
