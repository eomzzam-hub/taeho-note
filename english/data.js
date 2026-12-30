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

    /* ── 🤖 AI 프리토킹 · 상황별 프리토킹 8가지 ── */
    aiScenarios: [
      {
        id: 'woods', label: '🌲 숲 탐험',
        partnerName: '레오 Leo', partnerInitial: '레',
        partnerRole: 'friendly English buddy Leo who loves exploring the village and the woods',
        opening: 'Hi, Taeho! Ready to explore the woods? Where do you want to go first?',
        openingKo: '안녕, 태호! 숲에 갈 준비 됐어? 어디부터 가고 싶어?',
        topic: 'Exploring the New Village! — a cozy village and the woods',
        starters: [
          { text: 'Do you want to ...?', say: 'Do you want to go to the woods?', ko: '우리 숲에 갈래?' },
          { text: "Let's ...!", say: "Let's check the map first!", ko: '지도부터 먼저 보자!' },
          { text: 'What should we ...?', say: 'What should we bring today?', ko: '오늘 뭐 챙길까?' },
          { text: 'We should ... before ...', say: 'We should go home before five.', ko: '5시 전에 집에 가야 해.' }
        ]
      },
      {
        id: 'airport', label: '✈️ 공항에서',
        partnerName: '직원 Staff', partnerInitial: '직',
        partnerRole: 'friendly airport staff member at the check-in counter',
        opening: 'Hello! May I see your passport and ticket, please?',
        openingKo: '안녕하세요! 여권과 항공권을 보여 주시겠어요?',
        topic: 'At the Airport — check-in, passport, gate and the airplane',
        starters: [
          { text: 'Here you are.', ko: '여기 있습니다.' },
          { text: 'Where is gate five?', ko: '5번 게이트가 어디예요?' },
          { text: 'Can I get a window seat?', ko: '창가 좌석으로 받을 수 있어요?' },
          { text: 'Thank you!', ko: '감사합니다!' }
        ]
      },
      {
        id: 'burger', label: '🍔 햄버거 가게',
        partnerName: '점원 Cashier', partnerInitial: '점',
        partnerRole: 'cheerful cashier at Burger Town, a burger restaurant',
        opening: 'Hi! Welcome to Burger Town! What would you like to order?',
        openingKo: '안녕! 버거 타운에 오신 걸 환영해요! 뭘 주문하시겠어요?',
        topic: 'At a Burger Shop — ordering a burger, fries, drinks and asking about spicy food',
        starters: [
          { text: 'Can I get a cheeseburger, please?', ko: '치즈버거 하나 주세요.' },
          { text: 'With fries and Coke, please.', ko: '감자튀김과 콜라랑 같이 주세요.' },
          { text: 'For here, please.', ko: '여기서 먹을게요.' },
          { text: 'No spicy, please!', ko: '안 매운 걸로 주세요!' }
        ]
      },
      {
        id: 'cafe', label: '☕ 카페에서',
        partnerName: '바리스타 Barista', partnerInitial: '바',
        partnerRole: 'friendly barista at a cozy cafe',
        opening: 'Hello! What can I get for you today?',
        openingKo: '안녕하세요! 오늘 뭐 드릴까요?',
        topic: 'At a Cafe — ordering drinks, to go, less ice and paying',
        starters: [
          { text: 'Can I get an iced chocolate?', ko: '아이스 초콜릿 하나 주세요.' },
          { text: 'To go, please.', ko: '포장해 주세요.' },
          { text: 'Less ice, please.', ko: '얼음은 적게 주세요.' },
          { text: 'How much is it?', ko: '얼마예요?' }
        ]
      },
      {
        id: 'hotel', label: '🏨 호텔에서',
        partnerName: '프런트 Front Desk', partnerInitial: '프',
        partnerRole: 'polite hotel front desk staff member',
        opening: 'Welcome! Do you have a reservation?',
        openingKo: '환영합니다! 예약하셨나요?',
        topic: 'At a Hotel — check-in, more towels, Wi-Fi and the pool',
        starters: [
          { text: 'Yes, check-in, please.', ko: '네, 체크인할게요.' },
          { text: 'Can we get more towels?', ko: '수건 좀 더 주실 수 있어요?' },
          { text: 'What is the Wi-Fi password?', ko: '와이파이 비밀번호가 뭐예요?' },
          { text: 'Where is the pool?', ko: '수영장이 어디예요?' }
        ]
      },
      {
        id: 'shop', label: '🛍️ 가게·시장',
        partnerName: '주인 Shopkeeper', partnerInitial: '주',
        partnerRole: 'friendly shopkeeper at a small shop or market stall',
        opening: 'Hi there! Are you looking for anything?',
        openingKo: '안녕하세요! 뭐 찾으시는 게 있어요?',
        topic: 'At a Shop or Market — prices, sizes, trying things and buying',
        starters: [
          { text: 'How much is this?', ko: '이거 얼마예요?' },
          { text: 'Do you have a smaller size?', ko: '더 작은 사이즈 있어요?' },
          { text: 'Can I try this?', ko: '이거 입어 봐도 돼요?' },
          { text: 'I will take this!', ko: '이거 살게요!' }
        ]
      },
      {
        id: 'taxi', label: '🚕 택시·길찾기',
        partnerName: '기사님 Driver', partnerInitial: '기',
        partnerRole: 'friendly taxi driver who also knows the neighborhood well',
        opening: 'Hello! Where would you like to go today?',
        openingKo: '안녕하세요! 오늘 어디로 가실래요?',
        topic: 'In a Taxi and Asking the Way — the beach, travel time, restroom and stopping',
        starters: [
          { text: 'To the beach, please.', ko: '해변으로 가 주세요.' },
          { text: 'How long does it take?', ko: '얼마나 걸려요?' },
          { text: 'Excuse me, where is the restroom?', ko: '실례지만 화장실이 어디예요?' },
          { text: 'Stop here, please.', ko: '여기서 세워 주세요.' }
        ]
      },
      {
        id: 'school', label: '🎮 학교·친구',
        partnerName: '레오 Leo', partnerInitial: '레',
        partnerRole: 'friendly friend Leo talking about school, games and food',
        opening: 'Hey, Taeho! How was school today? What do you want to play?',
        openingKo: '안녕, 태호! 오늘 학교 어땠어? 뭐 하고 놀고 싶어?',
        topic: 'At School with Friends — school day, playing games, going to the park and pizza',
        starters: [
          { text: 'I want to play a game!', ko: '게임 하고 싶어!' },
          { text: 'What did you do today?', ko: '오늘 뭐 했어?' },
          { text: "Let's go to the park!", ko: '공원에 가자!' },
          { text: 'Do you like pizza?', ko: '피자 좋아해?' }
        ]
      }
    ],

    nextWeek: {
      label: 'Next Week · Week 02 (1/11)',
      title: 'At the Airport!',
      sub: '나트랑 여행 실전 영어'
    }
  };
})();
