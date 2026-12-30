#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
태호의 생각노트 PWA — Playwright E2E 검증 (모바일 390×844)

  실행:
    LD_LIBRARY_PATH=/workspace/.local/sysroot/usr/lib/x86_64-linux-gnu:/workspace/tmp/chlibs/usr/lib/x86_64-linux-gnu \
      python3 work/taeho-writing-pwa/tests/e2e.py

  검증 범위
    A. 로컬 데모 모드: 아바타(기본 캐릭터) · 주제/힌트 · 5줄 게이지 · 임시 저장 · 사진 첨부 · 보내기 ·
       PIN 잠금(1728) · 감상평 초안 자동 생성(문장 인용) · 다시 초안 · 발송자 선택 · 답장 보내기 ·
       엄빠 답장 읽음/하트 · 지난 글 상세 · 책자 PDF 인쇄 뷰 · 주제 바꾸기(이번 주/다음 주/맞바꿈) ·
       새 주제 추가 · 주차 이동 · PIN 변경 · 프로필 사진 변경
    B. Apps Script mock 동기화: GET ?action=sync / POST submit·saveDraft·sendReply·setTopic·addTopic·
       markRead·updatePin·updateConfig payload 스키마 검증, 시트 draft_reply(탱 직접 초안) 1순위 표시.
    C. 오프라인 대기열(연결 중 통신 실패 → 다시 연결되면 자동 전송)
    D. 통합 허브(이번 주 헤더 🎧 영어 링크 → english/ 영어 퀘스트 로드 → ← 생각노트 복귀, 390px 넘침 없음)
  공통: 콘솔·페이지 오류 0건.
"""
import json
import os
import re
import socketserver
import sys
import threading
import time
import http.server
import functools

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(os.path.dirname(APP_DIR))
DOWN = os.path.join(ROOT, 'downloads')
TMP = os.path.join(ROOT, 'tmp')
FIXTURE = os.path.join(APP_DIR, 'tests', 'fixtures', 'taeho_drawing.jpg')
GAS_URL = 'https://script.google.com/macros/s/MOCKTEST/exec'

SAMPLE_BODY = (
    '나는 5학년이 되면 고학년이 되니까 더 멋있어질 것 같아서 기대된다. '
    '특히 수학이랑 사회가 새로 어려워진다고 들었는데, 그래도 내가 직접 해 보고 싶다.\n\n'
    '조금 걱정되는 건 숙제가 많아져서 포코피아 할 시간이 줄어들까 봐 걱정된다. '
    '그래서 집에 오면 먼저 30분만 집중해서 끝내는 연습을 해 보고 싶다.\n\n'
    '5학년 끝날 때쯤에는 지금보다 더 스스로 잘하는 내가 되어 있으면 좋겠다.'
)
CUSTOM_REPLY = ('태호야, 5학년이 되는 마음을 솔직하게 적어 줘서 고마워! '
                '엄마는 네가 멋진 5학년이 될 거라고 믿어. '
                '다음엔 5학년 때 꼭 해 보고 싶은 놀이도 알려 줄래? ❤️')
EXTERNAL_DRAFT = ('탱이 시트에 직접 적어 둔 초안이에요!\n\n'
                  '특히 “내가 직접 해 보고 싶다”고 쓴 부분이 멋져요.\n\n'
                  '다음엔 뭐가 제일 궁금한지 들려줄래? ❤️')
SYNC_REPLY = ('태호야, 아빠가 시트 초안을 보고 다듬었어. “내가 직접 해 보고 싶다”는 말이 참 좋다! '
              '아빠도 네가 5학년을 멋지게 시작할 수 있게 응원할게. '
              '다음엔 5학년 때 꼭 해 보고 싶은 놀이도 알려 줄래? ❤️')


# ──────────────────────────── 앱 기본 주제 읽기 / 패리티 ────────────────────────────
def load_app_topics():
    src = open(os.path.join(APP_DIR, 'app.js'), encoding='utf-8').read()
    m = re.search(r'var DEFAULT_TOPICS = \[\n(.*?)\n  \];', src, re.S)
    assert m, 'app.js DEFAULT_TOPICS block not found'
    return json.loads('[' + m.group(1) + ']')


def load_code_topics():
    src = open(os.path.join(APP_DIR, 'Code.gs'), encoding='utf-8').read()
    m = re.search(r'var DEFAULT_TOPICS = (\[\n.*?\n\]);', src, re.S)
    assert m, 'Code.gs DEFAULT_TOPICS block not found'
    return json.loads(m.group(1))


# ──────────────────────────── 테스트 기록 ────────────────────────────
class Checks:
    def __init__(self):
        self.rows = []

    def ok(self, name, cond, detail=''):
        cond = bool(cond)
        self.rows.append({'name': name, 'ok': cond, 'detail': '' if cond else str(detail)})
        print(('  ✅ ' if cond else '  ❌ ') + name + ('' if cond else ' :: ' + str(detail)))
        if not cond:
            raise AssertionError(name + (' :: ' + str(detail) if detail else ''))

    @property
    def passed(self):
        return sum(1 for r in self.rows if r['ok'])

    @property
    def failed(self):
        return sum(1 for r in self.rows if not r['ok'])


# ──────────────────────────── Apps Script mock ────────────────────────────
class BadRequest(Exception):
    pass


class MockGas:
    """Code.gs의 doGet/doPost 계약(스키마·동작)을 그대로 흉내 내는 mock."""

    def __init__(self, topics):
        self.entries = []
        self.topics = [dict(t, hints_json=list(t['hints_json'])) for t in topics]
        self.config = {
            'pin': '1728', 'app_title': '태호의 생각노트', 'avatar_url': '',
            'current_week': '1', 'year_label': '2027', 'semester_label': '5학년 1학기'
        }
        self.log = []
        self.fail = False
        self.get_count = 0

    def state(self):
        return {
            'entries': [dict(e, topic_hints=list(e.get('topic_hints', []))) for e in self.entries],
            'topics': [dict(t, hints_json=list(t['hints_json'])) for t in self.topics],
            'config': dict(self.config),
        }

    def _entry(self, eid):
        for e in self.entries:
            if e['id'] == eid:
                return e
        return None

    def _topic(self, w):
        for t in self.topics:
            if int(t['week_no']) == int(w):
                return t
        return None

    def _check_hints(self, v):
        if not isinstance(v, list) or len(v) != 3 or not all(isinstance(x, str) and x.strip() for x in v):
            raise BadRequest('hints_json must be an array of 3 non-empty strings')

    def handle(self, method, url, body_text, headers):
        from urllib.parse import urlparse, parse_qs
        u = urlparse(url)
        qs = parse_qs(u.query)
        if method == 'GET':
            action = (qs.get('action') or ['sync'])[0]
            self.get_count += 1
            self.log.append({'method': 'GET', 'action': action, 'query': {k: v[0] for k, v in qs.items()}})
            if action == 'ping':
                return 200, {'ok': True, 'app': '태호의 생각노트', 'serverTime': now_iso()}
            if action == 'sync':
                return 200, {'ok': True, 'serverTime': now_iso(), 'state': self.state()}
            return 200, {'ok': False, 'error': 'UNKNOWN_ACTION'}
        if method != 'POST':
            return 405, {'ok': False, 'error': 'METHOD_NOT_ALLOWED'}
        ct = (headers or {}).get('content-type', '')
        payload = {}
        try:
            payload = json.loads(body_text or '{}')
        except Exception:
            payload = None
        rec = {'method': 'POST', 'action': (payload or {}).get('action'), 'content_type': ct, 'payload': payload}
        self.log.append(rec)
        try:
            if payload is None:
                raise BadRequest('BAD_JSON')
            if not ct.lower().startswith('text/plain'):
                raise BadRequest('POST must be sent as text/plain (CORS-safe simple request)')
            action = payload.get('action')
            res = self.dispatch(action, payload)
            rec['ok'] = True
            return 200, res
        except BadRequest as err:
            rec['ok'] = False
            rec['error'] = str(err)
            return 200, {'ok': False, 'error': 'SCHEMA_ERROR', 'message': str(err)}

    def dispatch(self, action, p):
        if action == 'submit':
            e = p.get('entry')
            if not isinstance(e, dict):
                raise BadRequest('entry object required')
            for k in ('id', 'week_no', 'year_label', 'topic_title', 'topic_hints', 'body', 'image_data_or_url', 'char_count', 'sent_at'):
                if k not in e:
                    raise BadRequest('entry.%s missing' % k)
            if not isinstance(e['id'], str) or not e['id']:
                raise BadRequest('entry.id must be non-empty string')
            if not isinstance(e['week_no'], (int, float)) or e['week_no'] < 1:
                raise BadRequest('entry.week_no must be number >= 1')
            self._check_hints(e['topic_hints'])
            if not isinstance(e['body'], str) or not e['body'].strip():
                raise BadRequest('entry.body must be non-empty string')
            if not isinstance(e['char_count'], (int, float)):
                raise BadRequest('entry.char_count must be number')
            if not isinstance(e['sent_at'], str) or 'T' not in e['sent_at']:
                raise BadRequest('entry.sent_at must be ISO string')
            if not isinstance(e['image_data_or_url'], str):
                raise BadRequest('entry.image_data_or_url must be string')
            old = self._entry(e['id'])
            row = {
                'id': e['id'], 'week_no': int(e['week_no']), 'year_label': str(e['year_label']),
                'topic_title': e['topic_title'], 'topic_hints': list(e['topic_hints']), 'body': e['body'],
                # 실제 Code.gs는 data:image 를 드라이브에 올려 URL로 바꾼다. mock은 그대로 둬서 화면 확인이 되게 한다.
                'image_data_or_url': e['image_data_or_url'], 'char_count': int(e['char_count']),
                'sent_at': e['sent_at'], 'status': 'submitted', 'draft_reply': '', 'final_reply': '',
                'replied_by': '', 'replied_at': '', 'kid_read': False,
            }
            if old:
                self.entries[self.entries.index(old)] = row
            else:
                self.entries.append(row)
            return {'ok': True, 'entry': row, 'state': self.state()}

        if action == 'saveDraft':
            e = p.get('entry')
            if not isinstance(e, dict) or not isinstance(e.get('id'), str):
                raise BadRequest('entry.id required')
            for k in ('id', 'week_no', 'topic_title', 'topic_hints', 'body', 'char_count'):
                if k not in e:
                    raise BadRequest('entry.%s missing' % k)
            self._check_hints(e['topic_hints'])
            old = self._entry(e['id'])
            if old and old['status'] != 'draft':
                return {'ok': True, 'skipped': True, 'state': self.state()}
            if old:
                old.update({'body': e['body'], 'char_count': int(e['char_count']), 'topic_title': e['topic_title'], 'topic_hints': list(e['topic_hints'])})
            else:
                self.entries.append({
                    'id': e['id'], 'week_no': int(e['week_no']), 'year_label': e.get('year_label', ''),
                    'topic_title': e['topic_title'], 'topic_hints': list(e['topic_hints']), 'body': e['body'],
                    'image_data_or_url': '', 'char_count': int(e['char_count']), 'sent_at': now_iso(),
                    'status': 'draft', 'draft_reply': '', 'final_reply': '', 'replied_by': '', 'replied_at': '', 'kid_read': False,
                })
            return {'ok': True, 'state': self.state()}

        if action == 'sendReply':
            for k in ('id', 'final_reply', 'replied_by'):
                if k not in p:
                    raise BadRequest('%s missing' % k)
            e = self._entry(p['id'])
            if not e:
                raise BadRequest('ENTRY_NOT_FOUND')
            if not isinstance(p['final_reply'], str) or not p['final_reply'].strip():
                raise BadRequest('final_reply must be non-empty string')
            if p['replied_by'] not in ('엄빠 함께', '엄마', '아빠'):
                raise BadRequest('replied_by must be 엄빠 함께 | 엄마 | 아빠')
            e['status'] = 'replied'
            e['final_reply'] = p['final_reply']
            e['replied_by'] = p['replied_by']
            e['replied_at'] = p.get('replied_at') or now_iso()
            e['kid_read'] = False
            if 'draft_reply' in p:
                e['draft_reply'] = p['draft_reply']
            return {'ok': True, 'state': self.state()}

        if action == 'setTopic':
            lst = p.get('topics') if isinstance(p.get('topics'), list) else ([p['topic']] if isinstance(p.get('topic'), dict) else None)
            if not lst:
                raise BadRequest('topic or topics required')
            for t in lst:
                w = t.get('week_no')
                if not isinstance(w, (int, float)) or w < 1:
                    raise BadRequest('topic.week_no must be number >= 1')
                if not isinstance(t.get('title'), str) or not t['title'].strip():
                    raise BadRequest('topic.title required')
                if not isinstance(t.get('subtitle'), str):
                    raise BadRequest('topic.subtitle must be string')
                self._check_hints(t.get('hints_json'))
                if not isinstance(t.get('active', True), bool):
                    raise BadRequest('topic.active must be boolean')
                row = {'week_no': int(w), 'title': t['title'], 'subtitle': t['subtitle'],
                       'hints_json': list(t['hints_json']), 'active': bool(t.get('active', True))}
                old = self._topic(w)
                if old:
                    self.topics[self.topics.index(old)] = row
                else:
                    self.topics.append(row)
            self.topics.sort(key=lambda x: x['week_no'])
            return {'ok': True, 'state': self.state()}

        if action == 'addTopic':
            t = p.get('topic')
            if not isinstance(t, dict) or not isinstance(t.get('title'), str) or not t['title'].strip():
                raise BadRequest('topic.title required')
            if not isinstance(t.get('subtitle'), str):
                raise BadRequest('topic.subtitle must be string')
            self._check_hints(t.get('hints_json'))
            w = max([24] + [int(x['week_no']) for x in self.topics]) + 1
            row = {'week_no': w, 'title': t['title'], 'subtitle': t['subtitle'], 'hints_json': list(t['hints_json']), 'active': True}
            self.topics.append(row)
            self.topics.sort(key=lambda x: x['week_no'])
            return {'ok': True, 'week_no': w, 'state': self.state()}

        if action == 'markRead':
            if not isinstance(p.get('id'), str):
                raise BadRequest('id required')
            e = self._entry(p['id'])
            if not e:
                raise BadRequest('ENTRY_NOT_FOUND')
            e['kid_read'] = True
            return {'ok': True, 'state': self.state()}

        if action == 'updatePin':
            pin = str(p.get('pin', ''))
            if not re.fullmatch(r'\d{4}', pin):
                raise BadRequest('pin must be 4 digits')
            self.config['pin'] = pin
            return {'ok': True, 'state': self.state()}

        if action == 'updateConfig':
            key = p.get('key')
            if key not in ('current_week', 'year_label', 'semester_label', 'app_title', 'avatar_url'):
                raise BadRequest('key not allowed')
            val = str(p.get('value', ''))
            if key == 'current_week':
                if not re.fullmatch(r'\d+', val) or int(val) < 1:
                    raise BadRequest('current_week must be >= 1')
            self.config[key] = val
            return {'ok': True, 'state': self.state()}

        raise BadRequest('UNKNOWN_ACTION: %s' % action)


def now_iso():
    import datetime
    tz = datetime.timezone(datetime.timedelta(hours=9))
    return datetime.datetime.now(tz).isoformat(timespec='seconds').replace('+09:00', 'Z')


# ──────────────────────────── HTTP 정적 서버 ────────────────────────────
class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def start_static_server():
    handler = functools.partial(QuietHandler, directory=APP_DIR)
    socketserver.TCPServer.allow_reuse_address = True
    srv = socketserver.ThreadingTCPServer(('127.0.0.1', 0), handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, 'http://127.0.0.1:%d' % port


# ──────────────────────────── 공통 도우미 ────────────────────────────
NEW_PAGE_ARGS = dict(viewport={'width': 390, 'height': 844}, device_scale_factor=2, timezone_id='Asia/Seoul', locale='ko-KR')


def attach_errors(page, bucket):
    def on_console(msg):
        if msg.type in ('error', 'warning'):
            bucket.append('console.%s: %s' % (msg.type, msg.text))
    def on_pageerror(err):
        bucket.append('pageerror: %s' % err)
    page.on('console', on_console)
    page.on('pageerror', on_pageerror)
    return bucket


def tab(page, name):
    page.click('#tabbar [data-tab="%s"]' % name)
    page.wait_for_timeout(120)


def unlock_mailbox(page, pin):
    page.fill('#pinInput', pin)
    page.wait_for_timeout(200)


def wait_toast(page, contains=None, timeout=4000):
    page.wait_for_function("() => { const t = document.getElementById('toast'); return t && !t.classList.contains('hidden') && t.textContent.trim().length > 0; }", timeout=timeout)
    txt = page.inner_text('#toast')
    if contains and contains not in txt:
        page.wait_for_function("(c) => document.getElementById('toast').textContent.includes(c)", arg=contains, timeout=timeout)
        txt = page.inner_text('#toast')
    return txt


# ──────────────────────────── 시나리오 A: 로컬 데모 모드 ────────────────────────────
def scenario_local(browser, base, C):
    print('\n=== A. 로컬 데모 모드 (태호 글쓰기 → 엄빠의 우체통 → 엄빠 답장 → 지난 글 → 책자 → 주제 관리) ===')
    ctx = browser.new_context(**NEW_PAGE_ARGS)
    page = ctx.new_page()
    errors = attach_errors(page, [])
    page.goto(base + '/index.html', wait_until='networkidle')
    page.wait_for_timeout(400)

    # 1) 첫 화면 · 기본 캐릭터 아바타 · 이번 주 주제/힌트
    C.ok('A01 앱 제목이 태호의 생각노트', page.title() == '태호의 생각노트', page.title())
    C.ok('A02 헤더 브랜드 표시', '태호의 생각노트' in page.inner_text('#view-week .brand'))
    av = page.evaluate("() => { const i = document.getElementById('kidAvatar'); return {src: i.getAttribute('src'), w: i.naturalWidth, h: i.naturalHeight, visible: i.getBoundingClientRect().width > 20}; }")
    C.ok('A03 기본 캐릭터 아바타가 헤더에 선명히 표시 (assets/taeho-avatar.svg)', av['src'].endswith('assets/taeho-avatar.svg') and av['w'] >= 128 and av['visible'], av)
    C.ok('A04 태호 모드 pill', '태호 모드' in page.inner_text('#view-week .pill-wrap'))
    C.ok('A05 이번 주 주제 카드 · 2027 · 1주차', '2027 · 1주차' in page.inner_text('#topicCard'))
    C.ok('A06 주제 제목', page.inner_text('#topicTitle') == '5학년이 되면 가장 해 보고 싶은 일과 조금 걱정되는 일', page.inner_text('#topicTitle'))
    hints = page.locator('#topicHints .hint').all_inner_texts()
    C.ok('A07 생각 힌트 칩 3개', len(hints) == 3 and all(h.strip() for h in hints), hints)
    C.ok('A08 힌트 문구가 4학년 프린트 톤(왜 기대돼/왜 걱정돼/해 보고 싶은 방법)', ['왜 기대돼?', '왜 걱정돼?', '해 보고 싶은 방법'] == [re.sub(r'^[^가-힣A-Za-z]+', '', h).strip() for h in hints], hints)
    C.ok('A09 연속 작성 표시', '주 연속' in page.inner_text('#topicCard'))
    dtm = page.evaluate('window.__taeho.DEFAULT_TOPICS')
    C.ok('A10 내장 주제 24주치 (1~24, 제목·안내·힌트3 모두 채움)', len(dtm) == 24 and [t['week_no'] for t in dtm] == list(range(1, 25)) and all(t['title'] and t['subtitle'] and len(t['hints_json']) == 3 and all(h.strip() for h in t['hints_json']) for t in dtm))
    # 4학년 프린트 주제와 겹치지 않는지 키워드 점검
    joined = ' '.join(t['title'] for t in dtm)
    forbidden = ['방학이 일주일', '우리 선생님 사용 설명서', '세 가지 소원', '일년 내내 비', '스트레스', '가장 소중한 것', '인생의 지우개', '여행가고 싶은 곳', '20년 후의 하루', '사라지지 않을']
    C.ok('A11 4학년 프린트 주제와 중복 없음', not any(f in joined for f in forbidden), [f for f in forbidden if f in joined])
    # 첫 주제(5학년 기대/걱정)는 시안 1주차 그대로, 2주차는 '우리 가족 사용 설명서' (시안 다음 주 주제)
    C.ok('A12 2주차 주제 = 우리 가족 사용 설명서 (승인 시안)', dtm[1]['title'] == '우리 가족 설명서' or dtm[1]['title'] == '우리 가족 사용 설명서', dtm[1]['title'])

    # 2) 글쓰기 · 5줄 게이지 · 임시 저장 · 스크린샷 01
    page.fill('#bodyInput', SAMPLE_BODY)
    page.wait_for_timeout(150)
    C.ok('A13 5줄 달성 배지', page.inner_text('#meterPill').strip() == '✓ 5줄 달성!', page.inner_text('#meterPill'))
    info = page.inner_text('#charInfo')
    m = re.match(r'(\d+)자 · (\d+)문장', info)
    C.ok('A14 실시간 글자·문장 수 (150자/5문장 기준 달성)', m and int(m.group(1)) >= 150 and int(m.group(2)) >= 5, info)
    width = page.evaluate("() => document.getElementById('barFill').style.width")
    C.ok('A15 프로그레스 게이지 100%', width == '100%', width)
    C.ok('A16 목표 문구 ✓', '목표: 5줄 이상 ✓' == page.inner_text('#goalInfo').strip(), page.inner_text('#goalInfo'))

    page.evaluate("() => { const t = document.getElementById('bodyInput'); t.scrollTop = 0; }")
    page.wait_for_timeout(120)
    page.screenshot(path=os.path.join(DOWN, 'taeho_pwa_01_kid.png'))
    C.ok('A17 스크린샷 01 저장 (taeho_pwa_01_kid.png)', os.path.getsize(os.path.join(DOWN, 'taeho_pwa_01_kid.png')) > 30000)

    page.reload(wait_until='networkidle')
    page.wait_for_timeout(400)
    C.ok('A18 임시 저장 복원 (새로고침 후 본문 유지)', page.input_value('#bodyInput') == SAMPLE_BODY, page.input_value('#bodyInput')[:40])
    C.ok('A19 복원 후 5줄 달성 유지', '5줄 달성' in page.inner_text('#meterPill'), page.inner_text('#meterPill'))

    # 3) 그림/사진 첨부
    page.set_input_files('#fileInput', FIXTURE)
    page.wait_for_selector('#attachPreview:not(.hidden)')
    page.wait_for_timeout(300)
    att = page.evaluate("() => { const i = document.getElementById('attachImg'); return {w: i.naturalWidth, src: i.src.slice(0, 30)}; }")
    C.ok('A20 그림/사진 첨부 미리보기 (리사이즈 JPEG)', att['w'] > 100 and att['src'].startswith('data:image/jpeg'), att)

    # 4) 엄빠에게 보내기 🚀 → 지난 글 반영
    page.click('#view-week [data-action="submit-entry"]')
    page.wait_for_timeout(500)
    C.ok('A21 보내면 지난 글로 이동', 'active' in page.get_attribute('#view-archive', 'class'))
    cards = page.locator('#archiveContent .entry')
    C.ok('A22 지난 글 3편 (체험판 2 + 이번 글 1)', cards.count() == 3, cards.count())
    first = cards.nth(0).inner_text()
    C.ok('A23 첫 카드 = 1주차 · 엄빠의 우체통 도착', '1주차 · 엄빠의 우체통 도착' in first, first[:80])
    C.ok('A24 첫 카드 제목/날짜/미리보기', '5학년이 되면 가장 해 보고 싶은 일' in first and '2026.12.30' in first and '나는 5학년이 되면' in first, first[:160])
    C.ok('A25 히어로 요약 카드 (3편 · 3주 연속)', '3' in page.inner_text('#archiveContent .hero') and '3주' in page.inner_text('#archiveContent .hero') and '연속' in page.inner_text('#archiveContent .hero'), page.inner_text('#archiveContent .hero'))
    C.ok('A26 지난 글 빈 임시저장 제거', page.input_value('#bodyInput') == '', page.input_value('#bodyInput')[:30])

    page.screenshot(path=os.path.join(DOWN, 'taeho_pwa_03_archive.png'))
    C.ok('A27 스크린샷 03 저장 (taeho_pwa_03_archive.png)', os.path.getsize(os.path.join(DOWN, 'taeho_pwa_03_archive.png')) > 30000)

    # 5) 엄빠의 우체통 — PIN 잠금
    tab(page, 'mailbox')
    C.ok('A28 엄빠 탭 → PIN 잠금 화면', page.is_visible('#mailboxLock') and not page.is_visible('#mailboxMain'))
    C.ok('A29 잠금 화면 제목 = 엄빠의 우체통', '엄빠의 우체통' in page.inner_text('#mailboxLock'))
    unlock_mailbox(page, '0000')
    C.ok('A30 틀린 PIN 0000 → 오류 문구 + 잠금 유지', page.is_visible('#pinError') and page.is_visible('#mailboxLock') and not page.is_visible('#mailboxMain'))
    unlock_mailbox(page, '1728')
    page.wait_for_timeout(250)
    C.ok('A31 PIN 1728 → 우체통 열림', page.is_visible('#mailboxMain') and not page.is_visible('#mailboxLock'))
    C.ok('A32 우체통 헤더 = 엄빠의 우체통 · PIN 잠금 ✓', '엄빠의 우체통' in page.inner_text('#mailboxMain .header') and 'PIN 잠금 ✓' in page.inner_text('#mailboxMain .header'))
    C.ok('A33 도착 알림 (1주차 글이 도착했어요! · 검수 대기 1건)', '1주차 글이 도착했어요!' in page.inner_text('#mailboxMain .alert') and '검수 대기 1건' in page.inner_text('#mailboxMain .alert'), page.inner_text('#mailboxMain .alert'))
    kidbox = page.inner_text('#mailboxMain .kid-box')
    C.ok('A34 태호 글 확인 (제목·본문·첨부 사진)', '5학년이 되면' in kidbox and '포코피아' in kidbox and '1주차' in kidbox, kidbox[:100])
    C.ok('A35 우체통에도 첨부 사진 썸네일 표시', page.evaluate("() => { const i = document.querySelector('.kid-thumb img'); return i && i.naturalWidth > 20; }"))
    C.ok('A35b 긴 글은 6줄 미리보기 + 전체 글 보기 버튼', page.locator('.kid-box.clamp').count() == 1 and page.inner_text('.kid-more').strip() == '전체 글 보기 ▾', page.inner_text('.kid-more'))
    page.click('.kid-more')
    page.wait_for_timeout(150)
    C.ok('A35c 전체 글 보기 → 펼쳐짐', page.locator('.kid-box.clamp').count() == 0 and page.inner_text('.kid-more').strip() == '접기 ▴')
    C.ok('A35d 펼쳐도 초안·발송자 유지', '탱의 감상평 초안' in page.inner_text('.ai-badge') and len(page.inner_text('#draftEditor')) > 80 and page.locator('.sender-chip').count() == 3)
    page.click('.kid-more')
    page.wait_for_timeout(150)
    C.ok('A35e 다시 접기', page.locator('.kid-box.clamp').count() == 1)

    # 6) 탱의 감상평 초안 자동 생성
    d = page.evaluate("""() => {
      const ed = document.getElementById('draftEditor');
      return { text: ed.innerText, html: ed.innerHTML, marks: Array.from(ed.querySelectorAll('mark.highlight')).map(x => x.textContent) };
    }""")
    draft = d['text']
    C.ok('A36 감상평 초안 자동 생성', len(draft) > 80, len(draft))
    C.ok('A37 핵심 문장을 실제로 인용 + 노란 하이라이트', len(d['marks']) >= 1 and '“' in d['marks'][0], d['marks'])
    taken = (d['marks'][0] if d['marks'] else '').strip('“”')
    C.ok('A38 인용 문장이 태호 본문에 실제로 존재', bool(taken) and taken in SAMPLE_BODY, taken)
    C.ok('A39 구체적 칭찬 문구 포함', any(x in draft for x in ['기특했어', '멋지더라', '고학년답', '대단하더라']), draft)
    C.ok('A40 따뜻한 마무리 + 다음 질문 1개', ('응원할게' in draft or '지켜볼게' in draft or '자랑스러워' in draft) and draft.count('?') == 1, draft)
    C.ok('A41 초안 배지 = 탱의 감상평 초안', '탱의 감상평 초안' in page.inner_text('.ai-badge'))
    C.ok('A42 발송자 선택 3종 (엄빠 함께/엄마/아빠)', page.locator('.sender-chip').all_inner_texts() == ['엄빠 함께', '엄마', '아빠'], page.locator('.sender-chip').all_inner_texts())
    C.ok('A43 다음 주 주제 바 = 우리 가족 사용 설명서 (시안)', '우리 가족 사용 설명서' in page.inner_text('.next-topic'), page.inner_text('.next-topic'))
    C.ok('A44 주제 관리 카드 한눈에 (이번 주/다음 주/주차 이동/새 주제 추가)', all(page.locator('#mailboxMain .manage-card [data-action="%s"]' % a).count() >= 1 for a in ['change-topic', 'add-topic', 'week-prev', 'week-next']) or page.locator('#mailboxMain .manage-card [data-action="change-topic"]').count() == 2)

    page.wait_for_function("() => document.getElementById('toast').classList.contains('hidden')", timeout=5000)
    page.wait_for_timeout(150)
    page.screenshot(path=os.path.join(DOWN, 'taeho_pwa_02_mailbox.png'))
    C.ok('A45 스크린샷 02 저장 (taeho_pwa_02_mailbox.png)', os.path.getsize(os.path.join(DOWN, 'taeho_pwa_02_mailbox.png')) > 30000)

    # 7) 다시 초안 · 발송자 · 직접 수정 · 보내기
    page.click('[data-action="regen-draft"]')
    page.wait_for_timeout(150)
    draft2 = page.inner_text('#draftEditor')
    C.ok('A46 다시 초안 → 다른 문구로 새로 생성', draft2.strip() != draft.strip() and len(draft2) > 60, draft2[:60])
    marks2 = page.evaluate("() => Array.from(document.querySelectorAll('#draftEditor mark.highlight')).map(x=>x.textContent)")
    C.ok('A47 다시 초안도 본문 문장 인용', len(marks2) >= 1 and marks2[0].strip('“”') in SAMPLE_BODY, marks2)
    C.ok('A48 다시 초안도 질문 1개', draft2.count('?') == 1, draft2)

    page.click('.sender-chip[data-sender="엄마"]')
    page.wait_for_timeout(120)
    draft3 = page.inner_text('#draftEditor')
    C.ok('A49 발송자 엄마 선택 → 엄마 목소리로 바뀜', '엄마' in draft3 and draft3.strip() != draft2.strip(), draft3[:60])

    # 직접 수정 (contenteditable)
    page.evaluate("""(t) => { const ed = document.getElementById('draftEditor'); ed.focus(); ed.innerText = t; ed.dispatchEvent(new InputEvent('input', {bubbles:true, inputType:'insertText', data:'x'})); }""", CUSTOM_REPLY)
    page.wait_for_timeout(100)
    C.ok('A50 초안 직접 수정 가능', page.inner_text('#draftEditor').strip() == CUSTOM_REPLY.strip(), page.inner_text('#draftEditor')[:50])

    page.click('[data-action="send-reply"]')
    page.wait_for_timeout(400)
    C.ok('A51 답장 보내기 → 검수 대기 0건', '검수 대기 0건' in page.inner_text('#mailboxMain .alert'), page.inner_text('#mailboxMain .alert'))
    C.ok('A52 보낸 글 목록에 답장 보낸 글 (체험판 2 + 방금 답장 1 = 3편)', page.locator('#mailboxMain .mini-entry').count() == 3 and '엄마' in page.locator('#mailboxMain .mini-entry').nth(0).inner_text() and '5학년' in page.locator('#mailboxMain .mini-entry').nth(0).inner_text(), page.locator('#mailboxMain .mini-entry').nth(0).inner_text())

    # 8) 엄빠 답장 탭 (태호 받은편지함) — 즉시 도착
    tab(page, 'replies')
    rc = page.locator('#replyList .reply-card')
    C.ok('A53 엄빠 답장 탭에 새 답장 카드 (체험판 2 + 방금 답장 1)', rc.count() == 3, rc.count())
    top_reply = rc.nth(0).inner_text()
    C.ok('A54 방금 보낸 답장 즉시 도착 · 엄마의 답장', '엄마의 답장' in top_reply and '고마워' in top_reply and '5학년' in top_reply, top_reply[:120])
    C.ok('A55 새 답장 표시(unread)', 'card reply-card unread' in (rc.nth(0).get_attribute('class') or ''), rc.nth(0).get_attribute('class'))
    C.ok('A56 받은 편지 수 pill', '3통' in page.inner_text('#replyCountPill'), page.inner_text('#replyCountPill'))
    rc.nth(0).click()
    page.wait_for_timeout(200)
    C.ok('A57 답장 열면 읽음 표시', 'unread' not in (rc.nth(0).get_attribute('class') or '') and '읽음 ✓' in rc.nth(0).inner_text(), rc.nth(0).get_attribute('class'))
    heart = rc.nth(0).locator('.heart-btn')
    C.ok('A58 하트 스티커 기본 🤍', heart.inner_text().strip() == '🤍', heart.inner_text())
    heart.click()
    page.wait_for_timeout(150)
    C.ok('A59 하트 스티커 토글 ❤️', heart.inner_text().strip() == '❤️', heart.inner_text())

    # 9) 지난 글 — 답장 완료 반영 · 상세 보기
    tab(page, 'archive')
    page.wait_for_timeout(200)
    first = page.locator('#archiveContent .entry').nth(0).inner_text()
    C.ok('A60 지난 글 카드 답장 완료 + 답장 미리보기', '1주차 · 답장 완료' in first and '엄마:' in first and '고마워' in first, first[:140])
    page.locator('#archiveContent .entry').nth(0).click()
    page.wait_for_selector('#sheetBackdrop:not(.hidden)')
    detail = page.inner_text('#sheet')
    C.ok('A61 글 상세 보기 (전체 글 + 첨부 + 답장)', '5학년 끝날 때쯤에는' in detail and '엄마의 답장' in detail and '고마워' in detail, detail[:120])
    C.ok('A62 상세 첨부 사진 표시', page.evaluate("() => { const i = document.querySelector('#sheet .detail-img img'); return i && i.naturalWidth > 100; }"))
    page.click('#sheet [data-action="close-sheet"]')
    page.wait_for_timeout(150)

    # 10) 책자 PDF 인쇄 뷰
    page.click('[data-action="open-print"]')
    page.wait_for_selector('#printView:not(.hidden)')
    page.wait_for_timeout(250)
    C.ok('A63 책자 인쇄 뷰 열림 (표지 + 3편)', page.locator('#printView .book-cover').count() == 1 and page.locator('#printView .book-page').count() == 3, page.locator('#printView .book-page').count())
    C.ok('A64 표지 제목 = 태호의 생각노트', page.inner_text('#printView .book-cover h1').strip() == '태호의 생각노트')
    pv = page.inner_text('#printView')
    C.ok('A65 책자에 본문·답장·사진 실림', '포코피아' in pv and '엄마의 답장' in pv and page.locator('#printView .bp-img img').count() == 1)
    C.ok('A66 인쇄 모드에서 앱 화면 숨김', page.evaluate("() => getComputedStyle(document.getElementById('app')).display") == 'none')
    page.emulate_media(media='print')
    page.wait_for_timeout(120)
    C.ok('A67 @media print: 툴바 숨김 · 책자 보임', page.evaluate("() => getComputedStyle(document.querySelector('.print-toolbar')).display") == 'none' and page.evaluate("() => getComputedStyle(document.getElementById('printView')).display") != 'none')
    pdf_path = os.path.join(TMP, 'taeho_booklet_test.pdf')
    page.pdf(path=pdf_path, format='A4', print_background=True)
    C.ok('A68 PDF 파일 생성', os.path.isfile(pdf_path) and os.path.getsize(pdf_path) > 20000, os.path.getsize(pdf_path) if os.path.isfile(pdf_path) else 0)
    page.emulate_media(media='screen')
    page.click('[data-action="close-print"]')
    page.wait_for_timeout(150)
    C.ok('A69 인쇄 뷰 닫기 → 앱 화면 복귀', not page.is_visible('#printView') and page.evaluate("() => getComputedStyle(document.getElementById('app')).display") != 'none')

    # 11) 주제 관리 — 다음 주 주제 바꾸기 (주차 맞바꿈)
    tab(page, 'mailbox')
    page.wait_for_timeout(200)
    page.locator('#mailboxMain .manage-card [data-action="change-topic"][data-target="next"]').click()
    page.wait_for_selector('#sheetBackdrop:not(.hidden)')
    C.ok('A70 주제 바꾸기 시트: 2주차 · 내장 24주제 목록', '2주차 주제 바꾸기' in page.inner_text('#sheet .sheet-title') and page.locator('#sheet .bank-row').count() == 24, page.locator('#sheet .bank-row').count())
    w3_title = next(t['title'] for t in dtm if t['week_no'] == 3)
    page.click('#sheet .bank-row[data-week="3"]')
    page.wait_for_timeout(250)
    C.ok('A71 다음 주 주제가 3주차 주제로 바뀜', w3_title in page.locator('#mailboxMain .manage-card .manage-row').nth(1).inner_text(), page.locator('#mailboxMain .manage-card .manage-row').nth(1).inner_text())
    st = page.evaluate('window.__taeho.getState()')
    t3 = next(t for t in st['topics'] if t['week_no'] == 3)
    C.ok('A72 맞바꿈: 3주차에는 원래 2주차 주제', t3['title'] == '우리 가족 사용 설명서', t3['title'])
    C.ok('A73 시트 닫힘', not page.is_visible('#sheetBackdrop'))

    # 12) 이번 주 주제 직접 쓰기로 바꾸기
    page.locator('#mailboxMain .manage-card [data-action="change-topic"][data-target="current"]').click()
    page.wait_for_selector('#sheetBackdrop:not(.hidden)')
    C.ok('A74 이번 주 주제 바꾸기 시트: 1주차', '1주차 주제 바꾸기' in page.inner_text('#sheet .sheet-title'))
    page.fill('#topicTitleInput', '5학년 첫날, 내가 꼭 해 보고 싶은 한 가지')
    page.fill('#topicSubInput', '첫날의 설레는 마음으로 다짐을 적어 보자!')
    page.fill('#topicHint1', '💭 왜 그걸 하고 싶어?')
    page.fill('#topicHint2', '🤔 언제 꼭 해 볼 거야?')
    page.fill('#topicHint3', '✨ 첫날 나에게 주는 한마디')
    page.click('[data-action="apply-custom-topic"]')
    page.wait_for_timeout(250)
    C.ok('A75 이번 주 주제 직접 쓰기 반영 (우체통)', '5학년 첫날, 내가 꼭 해 보고 싶은 한 가지' in page.inner_text('#mailboxMain .manage-card'), page.inner_text('#mailboxMain .manage-card')[:120])
    st = page.evaluate('window.__taeho.getState()')
    t1 = next(t for t in st['topics'] if t['week_no'] == 1)
    C.ok('A76 저장된 주제 데이터 (제목·안내·힌트3)', t1['title'] == '5학년 첫날, 내가 꼭 해 보고 싶은 한 가지' and t1['subtitle'] == '첫날의 설레는 마음으로 다짐을 적어 보자!' and len(t1['hints_json']) == 3 and t1['hints_json'][0] == '💭 왜 그걸 하고 싶어?', t1)

    # 13) 새 주제 직접 추가
    page.click('[data-action="add-topic"]')
    page.wait_for_selector('#sheetBackdrop:not(.hidden)')
    C.ok('A77 새 주제 추가 시트', '새 주제 추가' in page.inner_text('#sheet .sheet-title'))
    page.fill('#topicTitleInput', '우리 동네 비밀 놀이터')
    page.fill('#topicSubInput', '아무도 모르는 우리 동네 최고의 장소를 소개해 보자!')
    page.fill('#topicHint1', '🗺️ 어디에 있어?')
    page.fill('#topicHint2', '🎠 뭘 할 수 있어?')
    page.fill('#topicHint3', '🤫 왜 비밀로 하고 싶어?')
    page.click('[data-action="apply-custom-topic"]')
    page.wait_for_timeout(250)
    st = page.evaluate('window.__taeho.getState()')
    newt = next((t for t in st['topics'] if t['title'] == '우리 동네 비밀 놀이터'), None)
    C.ok('A78 새 주제가 25주차로 추가됨 (힌트 3)', newt is not None and newt['week_no'] == 25 and newt['hints_json'][1] == '🎠 뭘 할 수 있어?', newt)

    # 새 주제를 다음 주 주제로 골라 보기
    page.locator('#mailboxMain .manage-card [data-action="change-topic"][data-target="next"]').click()
    page.wait_for_selector('#sheetBackdrop:not(.hidden)')
    C.ok('A79 주제 목록에 새 주제까지 25개', page.locator('#sheet .bank-row').count() == 25 and '우리 동네 비밀 놀이터' in page.inner_text('#sheet .topic-bank'), page.locator('#sheet .bank-row').count())
    page.click('#sheet .bank-row[data-week="25"]')
    page.wait_for_timeout(250)
    C.ok('A80 다음 주 주제 = 새로 추가한 주제', '우리 동네 비밀 놀이터' in page.locator('#mailboxMain .manage-card .manage-row').nth(1).inner_text(), page.locator('#mailboxMain .manage-card .manage-row').nth(1).inner_text())

    # 14) 태호 화면에 이번 주 주제 반영 + 주차 이동
    tab(page, 'week')
    page.wait_for_timeout(200)
    C.ok('A81 태호 화면 이번 주 주제 = 직접 쓴 주제', page.inner_text('#topicTitle') == '5학년 첫날, 내가 꼭 해 보고 싶은 한 가지' and page.inner_text('#topicSub') == '첫날의 설레는 마음으로 다짐을 적어 보자!', page.inner_text('#topicTitle'))
    C.ok('A82 태호 화면 힌트 3개 교체됨', page.locator('#topicHints .hint').all_inner_texts() == ['💭 왜 그걸 하고 싶어?', '🤔 언제 꼭 해 볼 거야?', '✨ 첫날 나에게 주는 한마디'], page.locator('#topicHints .hint').all_inner_texts())

    tab(page, 'mailbox')
    page.wait_for_timeout(200)
    page.click('[data-action="week-next"]')
    page.wait_for_timeout(250)
    C.ok('A83 다음 주차로 이동 → 2주차', '2주차' in page.inner_text('#mailboxMain .manage-card .week-step'), page.inner_text('#mailboxMain .manage-card .week-step'))
    tab(page, 'week')
    page.wait_for_timeout(200)
    C.ok('A84 태호 화면 2027 · 2주차 주제 = 우리 동네 비밀 놀이터', '2027 · 2주차' in page.inner_text('#topicCard') and page.inner_text('#topicTitle') == '우리 동네 비밀 놀이터', page.inner_text('#topicCard')[:80])
    tab(page, 'mailbox')
    page.click('[data-action="week-prev"]')
    page.wait_for_timeout(250)
    C.ok('A85 이전 주차로 복귀 → 1주차', '1주차' in page.inner_text('#mailboxMain .manage-card .week-step'))

    # 15) 설정 — PIN 변경 · 공유 링크 · 연결 해제 없음(로컬)
    page.click('[data-action="open-settings"]')
    page.wait_for_selector('#sheetBackdrop:not(.hidden)')
    s = page.inner_text('#sheet')
    C.ok('A86 설정 시트: 연결 설정 · PIN 변경 · 공유/홈 화면 추가', '연결 설정' in s and 'PIN 변경' in s and '홈 화면에 추가' in s and '로컬 데모 모드' in s, s[:120])
    C.ok('A87 로컬 모드에 PIN 평문 노출 없음', '1728' not in page.inner_text('#sheet'))
    page.fill('#newPinInput', '2468')
    page.fill('#newPin2Input', '1357')
    page.click('[data-action="change-pin"]')
    page.wait_for_timeout(150)
    C.ok('A88 PIN 서로 다르면 오류', page.is_visible('#pinChangeError') and '달라요' in page.inner_text('#pinChangeError'))
    page.fill('#newPinInput', '2468')
    page.fill('#newPin2Input', '2468')
    page.click('[data-action="change-pin"]')
    page.wait_for_timeout(300)
    C.ok('A89 PIN 변경 완료 → 시트 닫힘', not page.is_visible('#sheetBackdrop'))
    page.click('[data-action="lock-mailbox"]')
    page.wait_for_timeout(200)
    C.ok('A90 다시 잠금 → PIN 화면', page.is_visible('#mailboxLock') and not page.is_visible('#mailboxMain'))
    unlock_mailbox(page, '1728')
    C.ok('A91 예전 PIN 1728 거부', page.is_visible('#pinError') and page.is_visible('#mailboxLock'))
    unlock_mailbox(page, '2468')
    page.wait_for_timeout(250)
    C.ok('A92 새 PIN 2468로 열림', page.is_visible('#mailboxMain'))

    # 16) 프로필 사진 변경 (태호 화면)
    tab(page, 'week')
    page.wait_for_timeout(150)
    page.click('#view-week [data-action="open-avatar"]')
    page.wait_for_selector('#sheetBackdrop:not(.hidden)')
    C.ok('A93 프로필 사진 시트', '태호 프로필 사진' in page.inner_text('#sheet'))
    page.set_input_files('#avatarInput', FIXTURE)
    page.wait_for_timeout(500)
    av2 = page.evaluate("() => { const i = document.getElementById('kidAvatar'); return {src: i.getAttribute('src').slice(0,22), w: i.naturalWidth}; }")
    C.ok('A94 프로필 사진 바꾸기 (리사이즈 저장)', av2['src'].startswith('data:image/jpeg') and av2['w'] > 50, av2)
    page.click('#view-week [data-action="open-avatar"]')
    page.wait_for_selector('#sheetBackdrop:not(.hidden)')
    page.click('[data-action="reset-avatar"]')
    page.wait_for_timeout(300)
    C.ok('A95 기본 캐릭터로 되돌리기', page.get_attribute('#kidAvatar', 'src') == 'assets/taeho-avatar.svg', page.get_attribute('#kidAvatar', 'src'))

    page.wait_for_timeout(300)
    C.ok('A96 시나리오 A 콘솔·페이지 오류 0건', len(errors) == 0, errors[:5])
    ctx.close()


# ──────────────────────────── 시나리오 B: Apps Script mock 동기화 ────────────────────────────
def scenario_sync(browser, base, topics, C):
    print('\n=== B. Apps Script mock 동기화 (3명 실시간 · payload 스키마 · 시트 초안 1순위) ===')
    mock = MockGas(topics)
    ctx = browser.new_context(**NEW_PAGE_ARGS)
    page = ctx.new_page()
    errors = attach_errors(page, [])

    def route_handler(route, request):
        if mock.fail:
            route.abort('failed')
            return
        status, obj = mock.handle(request.method, request.url, request.post_data, request.headers)
        route.fulfill(status=status, body=json.dumps(obj, ensure_ascii=False),
                      headers={'Content-Type': 'application/json; charset=utf-8', 'Access-Control-Allow-Origin': '*'})

    page.route('https://script.google.com/macros/s/MOCKTEST/exec*', route_handler)
    page.goto(base + '/index.html', wait_until='networkidle')
    page.wait_for_timeout(400)
    C.ok('B01 처음엔 로컬 데모 모드 (체험판 2편)', page.evaluate('window.__taeho.getMode()') == 'local' and page.evaluate('window.__taeho.getState().entries.length') == 2)

    # 연결 설정 — 잘못된 주소 → 오류, 진짜 주소(mock) → 연결
    tab(page, 'mailbox')
    unlock_mailbox(page, '1728')
    page.wait_for_timeout(250)
    page.click('[data-action="open-settings"]')
    page.wait_for_selector('#sheetBackdrop:not(.hidden)')
    page.fill('#gasUrlInput', 'not-a-url')
    page.click('[data-action="save-gas"]')
    page.wait_for_timeout(150)
    C.ok('B02 잘못된 URL은 오류 문구', page.is_visible('#gasError') and '주소' in page.inner_text('#gasError'))
    page.fill('#gasUrlInput', GAS_URL)
    page.click('[data-action="save-gas"]')
    page.wait_for_function("() => document.getElementById('sheetBackdrop').classList.contains('hidden')", timeout=5000)
    page.wait_for_timeout(200)
    C.ok('B03 연결 저장 → 동기화 모드 전환', page.evaluate('window.__taeho.getMode()') == 'sync')
    C.ok('B04 연결 시 GET ?action=sync 호출', any(l['method'] == 'GET' and l['action'] == 'sync' for l in mock.log), mock.log[:3])
    C.ok('B05 서버 상태로 교체 (entries 0, topics 24)', page.evaluate('window.__taeho.getState().entries.length') == 0 and page.evaluate('window.__taeho.getState().topics.length') == 24)
    C.ok('B06 연결 URL 저장', page.evaluate("() => localStorage.getItem('taeho_gas_url')") == GAS_URL)

    # settings에서 PIN 변경 (updatePin)
    page.click('[data-action="open-settings"]')
    page.wait_for_selector('#sheetBackdrop:not(.hidden)')
    C.ok('B07 연결됨 상태 표시', '연결됨' in page.inner_text('#connStatusChip'), page.inner_text('#connStatusChip'))
    page.fill('#newPinInput', '2468')
    page.fill('#newPin2Input', '2468')
    page.click('[data-action="change-pin"]')
    page.wait_for_timeout(500)
    pin_log = [l for l in mock.log if l.get('action') == 'updatePin']
    C.ok('B08 updatePin payload 스키마', len(pin_log) == 1 and pin_log[-1]['payload']['pin'] == '2468' and pin_log[-1]['ok'], pin_log)
    C.ok('B09 서버 config.pin 갱신', mock.config['pin'] == '2468', mock.config['pin'])
    page.click('[data-action="lock-mailbox"]')
    page.wait_for_timeout(200)
    unlock_mailbox(page, '1728')
    C.ok('B10 동기화 모드에서도 예전 PIN 거부', page.is_visible('#pinError'))
    unlock_mailbox(page, '2468')
    page.wait_for_timeout(200)
    C.ok('B11 새 PIN으로 열림', page.is_visible('#mailboxMain'))

    # 태호 글쓰기 → saveDraft(5초 디바운스) → submit
    tab(page, 'week')
    page.wait_for_timeout(150)
    page.fill('#bodyInput', SAMPLE_BODY)
    page.set_input_files('#fileInput', FIXTURE)
    page.wait_for_selector('#attachPreview:not(.hidden)')
    page.wait_for_timeout(5800)  # saveDraft 디바운스 5초
    sd_log = [l for l in mock.log if l.get('action') == 'saveDraft']
    C.ok('B12 saveDraft 자동 전송 (5초 뒤)', len(sd_log) >= 1 and sd_log[-1]['ok'], [l.get('error') for l in sd_log])
    sd = sd_log[-1]['payload']['entry']
    C.ok('B13 saveDraft payload 스키마 (id · week_no · topic_hints[3] · body · char_count)', sd['id'] == 'w1' and sd['week_no'] == 1 and len(sd['topic_hints']) == 3 and sd['body'] == SAMPLE_BODY and sd['char_count'] >= 150 and isinstance(sd['topic_title'], str), sd.keys())
    C.ok('B14 saveDraft는 status=draft로 서버에 저장', mock._entry('w1') and mock._entry('w1')['status'] == 'draft')

    page.click('#view-week [data-action="submit-entry"]')
    page.wait_for_timeout(900)
    sub_log = [l for l in mock.log if l.get('action') == 'submit']
    C.ok('B15 submit POST 전송 · 스키마 통과', len(sub_log) == 1 and sub_log[-1]['ok'], sub_log[-1].get('error') if sub_log else 'no submit log')
    se = sub_log[-1]['payload']['entry']
    C.ok('B16 submit payload 필드 완비', se['id'] == 'w1' and se['week_no'] == 1 and se['year_label'] == '2027' and se['topic_title'] == topics[0]['title'] and se['topic_hints'] == topics[0]['hints_json'] and se['body'] == SAMPLE_BODY and se['char_count'] >= 150 and 'T' in se['sent_at'] and se['image_data_or_url'].startswith('data:image/jpeg;base64,'), list(se.keys()))
    C.ok('B17 POST는 CORS 안전한 text/plain JSON', sub_log[-1]['content_type'].lower().startswith('text/plain'), sub_log[-1]['content_type'])
    C.ok('B18 서버에 submitted 저장', mock._entry('w1') and mock._entry('w1')['status'] == 'submitted' and mock._entry('w1')['body'] == SAMPLE_BODY)
    C.ok('B19 draft가 submitted를 덮어쓰지 않음', mock._entry('w1')['status'] == 'submitted')
    C.ok('B20 앱 상태도 서버와 동기 (archive 1편)', page.evaluate("() => window.__taeho.getState().entries.filter(e => e.status === 'submitted').length") == 1)

    # 시트에 탱이 직접 적어 둔 초안(draft_reply) → 1순위로 표시
    mock._entry('w1')['draft_reply'] = EXTERNAL_DRAFT
    page.reload(wait_until='networkidle')
    page.wait_for_timeout(700)
    tab(page, 'mailbox')
    unlock_mailbox(page, '2468')
    page.wait_for_timeout(400)
    d = page.evaluate("""() => { const ed = document.getElementById('draftEditor'); return { text: ed.innerText, marks: Array.from(ed.querySelectorAll('mark.highlight')).map(x => x.textContent) }; }""")
    C.ok('B21 시트 draft_reply가 있으면 그 초안을 1순위로 표시', d['text'].strip().startswith('탱이 시트에 직접 적어 둔 초안이에요!'), d['text'][:40])
    C.ok('B22 외부 초안 배지 표시', '직접 쓴 초안' in page.inner_text('.ai-badge'), page.inner_text('.ai-badge'))
    C.ok('B23 외부 초안도 인용 하이라이트', len(d['marks']) >= 1 and '내가 직접 해 보고 싶다' in d['marks'][0], d['marks'])

    page.click('[data-action="regen-draft"]')
    page.wait_for_timeout(200)
    d2 = page.inner_text('#draftEditor')
    C.ok('B24 다시 초안 → 스마트 초안으로 새로 생성', d2.strip() != EXTERNAL_DRAFT.strip() and '탱이 시트에' not in d2, d2[:40])
    C.ok('B25 배지 원복', page.inner_text('.ai-badge').strip() == '✨ 탱의 감상평 초안', page.inner_text('.ai-badge'))
    marks = page.evaluate("() => Array.from(document.querySelectorAll('#draftEditor mark.highlight')).map(x=>x.textContent)")
    C.ok('B26 스마트 초안이 본문 문장 인용', len(marks) >= 1 and marks[0].strip('“”') in SAMPLE_BODY, marks)

    # 발송자 아빠 → 직접 수정 → sendReply
    page.click('.sender-chip[data-sender="아빠"]')
    page.wait_for_timeout(150)
    page.evaluate("""(t) => { const ed = document.getElementById('draftEditor'); ed.focus(); ed.innerText = t; ed.dispatchEvent(new InputEvent('input', {bubbles:true, inputType:'insertText', data:'x'})); }""", SYNC_REPLY)
    page.wait_for_timeout(100)
    page.click('[data-action="send-reply"]')
    page.wait_for_timeout(900)
    rp_log = [l for l in mock.log if l.get('action') == 'sendReply']
    C.ok('B27 sendReply payload 스키마 (id · final_reply · replied_by)', len(rp_log) == 1 and rp_log[-1]['ok'] and rp_log[-1]['payload']['id'] == 'w1' and rp_log[-1]['payload']['final_reply'] == SYNC_REPLY and rp_log[-1]['payload']['replied_by'] == '아빠', rp_log[-1] if rp_log else 'none')
    C.ok('B28 서버에 replied 저장', mock._entry('w1')['status'] == 'replied' and mock._entry('w1')['final_reply'] == SYNC_REPLY and mock._entry('w1')['replied_by'] == '아빠' and mock._entry('w1')['kid_read'] is False)

    # 엄빠 답장 탭 → 읽음(markRead)
    tab(page, 'replies')
    page.wait_for_timeout(250)
    rc = page.locator('#replyList .reply-card')
    C.ok('B29 동기화 모드에서도 답장 카드 도착', rc.count() == 1 and '아빠의 답장' in rc.nth(0).inner_text() and '시트 초안을 보고 다듬었어' in rc.nth(0).inner_text(), rc.count())
    rc.nth(0).click()
    page.wait_for_timeout(700)
    mr_log = [l for l in mock.log if l.get('action') == 'markRead']
    C.ok('B30 markRead payload 스키마 ({action, id})', len(mr_log) == 1 and mr_log[-1]['payload'] == {'action': 'markRead', 'id': 'w1'} and mr_log[-1]['ok'], mr_log)
    C.ok('B31 서버 kid_read=true', mock._entry('w1')['kid_read'] is True)

    # 주제 관리(동기화) — 다음 주 주제 맞바꿈(setTopic topics[])
    tab(page, 'mailbox')
    page.wait_for_timeout(250)
    page.locator('#mailboxMain .manage-card [data-action="change-topic"][data-target="next"]').click()
    page.wait_for_selector('#sheetBackdrop:not(.hidden)')
    k4 = next(t for t in topics if t['week_no'] == 4)
    page.click('#sheet .bank-row[data-week="4"]')
    page.wait_for_timeout(800)
    st_log = [l for l in mock.log if l.get('action') == 'setTopic']
    C.ok('B32 setTopic(맞바꿈) payload 스키마', len(st_log) >= 1 and st_log[-1]['ok'] and isinstance(st_log[-1]['payload']['topics'], list) and len(st_log[-1]['payload']['topics']) == 2, st_log[-1] if st_log else 'none')
    two = st_log[-1]['payload']['topics']
    C.ok('B33 2주차←4주차 · 4주차←2주차 제목/hints_json[3]/active', two[0]['week_no'] == 2 and two[0]['title'] == k4['title'] and two[0]['hints_json'] == k4['hints_json'] and two[0]['active'] is True and two[1]['week_no'] == 4 and two[1]['title'] == topics[1]['title'], two)
    C.ok('B34 서버 topics 탭 갱신', mock._topic(2)['title'] == k4['title'] and mock._topic(4)['title'] == topics[1]['title'])
    C.ok('B35 앱 다음 주 주제 갱신', k4['title'] in page.locator('#mailboxMain .manage-card .manage-row').nth(1).inner_text(), page.locator('#mailboxMain .manage-card .manage-row').nth(1).inner_text())

    # 새 주제 추가(addTopic) → 다음 주로 선택(setTopic)
    page.click('[data-action="add-topic"]')
    page.wait_for_selector('#sheetBackdrop:not(.hidden)')
    page.fill('#topicTitleInput', '우리 집 베란다 관찰 일기')
    page.fill('#topicSubInput', '베란다에서 일주일 동안 본 것을 적어 보자!')
    page.fill('#topicHint1', '🌱 어떤 변화를 봤어?')
    page.fill('#topicHint2', '🐛 누가 놀러 왔어?')
    page.fill('#topicHint3', '💭 뭘 느꼈어?')
    page.click('[data-action="apply-custom-topic"]')
    page.wait_for_timeout(800)
    ad_log = [l for l in mock.log if l.get('action') == 'addTopic']
    C.ok('B36 addTopic payload 스키마 (title·subtitle·hints_json[3])', len(ad_log) == 1 and ad_log[-1]['ok'] and ad_log[-1]['payload']['topic']['title'] == '우리 집 베란다 관찰 일기' and ad_log[-1]['payload']['topic']['subtitle'] == '베란다에서 일주일 동안 본 것을 적어 보자!' and ad_log[-1]['payload']['topic']['hints_json'] == ['🌱 어떤 변화를 봤어?', '🐛 누가 놀러 왔어?', '💭 뭘 느꼈어?'], ad_log[-1] if ad_log else 'none')
    C.ok('B37 서버 topics에 25주차 추가', mock._topic(25) and mock._topic(25)['title'] == '우리 집 베란다 관찰 일기')
    st = page.evaluate('window.__taeho.getState()')
    C.ok('B38 앱 상태에도 25주차 추가', any(t['week_no'] == 25 and t['title'] == '우리 집 베란다 관찰 일기' for t in st['topics']))
    page.locator('#mailboxMain .manage-card [data-action="change-topic"][data-target="next"]').click()
    page.wait_for_selector('#sheetBackdrop:not(.hidden)')
    C.ok('B39 주제 목록 25개 (새 주제 포함)', page.locator('#sheet .bank-row').count() == 25, page.locator('#sheet .bank-row').count())
    page.click('#sheet .bank-row[data-week="25"]')
    page.wait_for_timeout(800)
    C.ok('B40 새 주제를 다음 주 주제로 선택 반영', '우리 집 베란다 관찰 일기' in page.locator('#mailboxMain .manage-card .manage-row').nth(1).inner_text(), page.locator('#mailboxMain .manage-card .manage-row').nth(1).inner_text())
    C.ok('B41 서버 2주차 = 새 주제 (맞바꿈)', mock._topic(2)['title'] == '우리 집 베란다 관찰 일기' and mock._topic(25)['title'] == k4['title'], (mock._topic(2)['title'], mock._topic(25)['title']))

    # 이번 주 주제 직접 쓰기(setTopic topic{})
    page.locator('#mailboxMain .manage-card [data-action="change-topic"][data-target="current"]').click()
    page.wait_for_selector('#sheetBackdrop:not(.hidden)')
    page.fill('#topicTitleInput', '5학년 첫날, 내가 꼭 해 보고 싶은 한 가지')
    page.fill('#topicSubInput', '첫날의 설레는 마음으로 다짐을 적어 보자!')
    page.fill('#topicHint1', '💭 왜 그걸 하고 싶어?')
    page.fill('#topicHint2', '🤔 언제 꼭 해 볼 거야?')
    page.fill('#topicHint3', '✨ 첫날 나에게 주는 한마디')
    page.click('[data-action="apply-custom-topic"]')
    page.wait_for_timeout(800)
    st_log = [l for l in mock.log if l.get('action') == 'setTopic']
    last = st_log[-1]
    C.ok('B42 setTopic(단일) payload 스키마', last['ok'] and isinstance(last['payload'].get('topic'), dict) and last['payload']['topic']['week_no'] == 1 and last['payload']['topic']['title'] == '5학년 첫날, 내가 꼭 해 보고 싶은 한 가지' and last['payload']['topic']['hints_json'] == ['💭 왜 그걸 하고 싶어?', '🤔 언제 꼭 해 볼 거야?', '✨ 첫날 나에게 주는 한마디'] and last['payload']['topic']['active'] is True, last)
    C.ok('B43 서버 1주차 주제 갱신', mock._topic(1)['title'] == '5학년 첫날, 내가 꼭 해 보고 싶은 한 가지')
    tab(page, 'week')
    page.wait_for_timeout(200)
    C.ok('B44 태호 화면에 바뀐 1주차 주제 반영', page.inner_text('#topicTitle') == '5학년 첫날, 내가 꼭 해 보고 싶은 한 가지')

    # updateConfig: 주차 이동
    tab(page, 'mailbox')
    page.wait_for_timeout(200)
    page.click('[data-action="week-next"]')
    page.wait_for_timeout(700)
    uc_log = [l for l in mock.log if l.get('action') == 'updateConfig' and l['payload'].get('key') == 'current_week']
    C.ok('B45 updateConfig current_week payload', len(uc_log) == 1 and uc_log[-1]['payload'] == {'action': 'updateConfig', 'key': 'current_week', 'value': '2'} and uc_log[-1]['ok'], uc_log)
    C.ok('B46 서버 config.current_week = 2', mock.config['current_week'] == '2')
    C.ok('B47 이번 주 주제 관리 카드가 2주차 주제(우리 집 베란다 관찰 일기)로', '우리 집 베란다 관찰 일기' in page.inner_text('#mailboxMain .manage-card'))
    page.click('[data-action="week-prev"]')
    page.wait_for_timeout(600)

    # updateConfig: avatar_url (dataURL → 서버에선 Drive URL, mock은 그대로)
    tab(page, 'week')
    page.wait_for_timeout(150)
    page.click('#view-week [data-action="open-avatar"]')
    page.wait_for_selector('#sheetBackdrop:not(.hidden)')
    page.set_input_files('#avatarInput', FIXTURE)
    page.wait_for_timeout(900)
    av_log = [l for l in mock.log if l.get('action') == 'updateConfig' and l['payload'].get('key') == 'avatar_url']
    C.ok('B48 updateConfig avatar_url payload', len(av_log) >= 1 and av_log[-1]['ok'] and av_log[-1]['payload']['value'].startswith('data:image/jpeg;base64,'), av_log[-1]['payload']['key'] if av_log else 'none')
    C.ok('B49 서버 config.avatar_url 갱신 · 헤더 아바타 반영', mock.config['avatar_url'].startswith('data:image/jpeg') and page.get_attribute('#kidAvatar', 'src').startswith('data:image/jpeg'))
    C.ok('B50 모든 POST 요청이 text/plain JSON', all(l['content_type'].lower().startswith('text/plain') for l in mock.log if l['method'] == 'POST'), [l['content_type'] for l in mock.log if l['method'] == 'POST'][:5])
    C.ok('B51 POST 응답 모두 ok (스키마 오류 0건)', all(l.get('ok') for l in mock.log if l['method'] == 'POST'), [l for l in mock.log if l['method'] == 'POST' and not l.get('ok')])

    # 폴링(15초)으로 다른 폰의 변화가 들어오는지: 서버에 새 글 추가 → 시간 경과 없이 즉시 확인되는 것은 visibility/focus 이벤트로 대신 검증
    mock.entries.append({
        'id': 'w2', 'week_no': 2, 'year_label': '2027', 'topic_title': mock._topic(2)['title'],
        'topic_hints': mock._topic(2)['hints_json'],
        'body': '베란다에서 무당벌레를 봤다. 잎에 앉아서 천천히 기어갔다. 나는 그걸 보면서 신기했다. 다음 날 다시 가 보니 다른 잎으로 옮겨 가 있었다. 내일 또 뭐가 올지 궁금하다.',
        'image_data_or_url': '', 'char_count': 88, 'sent_at': now_iso(), 'status': 'submitted', 'draft_reply': '',
        'final_reply': '', 'replied_by': '', 'replied_at': '', 'kid_read': False
    })
    before_get = mock.get_count
    page.evaluate("() => window.dispatchEvent(new Event('focus'))")
    page.wait_for_timeout(900)
    C.ok('B52 다른 폰에서 보낸 새 글을 동기화로 받음 (GET sync)', mock.get_count > before_get and page.evaluate("() => window.__taeho.getState().entries.some(e => e.id === 'w2')"))
    tab(page, 'mailbox')
    page.wait_for_timeout(300)
    C.ok('B54 2주차 글에 스마트 초안 자동 생성(문장 인용)', '“' in page.inner_text('#draftEditor') and page.locator('#draftEditor mark.highlight').count() == 1 and '2주차 글이 도착했어요!' in page.inner_text('#mailboxMain .alert') and '검수 대기 1건' in page.inner_text('#mailboxMain .alert'), page.inner_text('#mailboxMain .alert'))

    page.wait_for_timeout(300)
    C.ok('B55 시나리오 B 콘솔·페이지 오류 0건', len(errors) == 0, errors[:5])
    ctx.close()
    return mock


# ──────────────────────────── 시나리오 C: 오프라인 대기열 ────────────────────────────
def scenario_offline(browser, base, topics, C):
    print('\n=== C. 오프라인 대기열 (통신 실패 → 이 폰에 저장 → 복구되면 자동 전송) ===')
    mock = MockGas(topics)
    ctx = browser.new_context(**NEW_PAGE_ARGS)
    page = ctx.new_page()

    def route_handler(route, request):
        if mock.fail:
            route.abort('failed')
            return
        status, obj = mock.handle(request.method, request.url, request.post_data, request.headers)
        route.fulfill(status=status, body=json.dumps(obj, ensure_ascii=False),
                      headers={'Content-Type': 'application/json; charset=utf-8', 'Access-Control-Allow-Origin': '*'})

    page.route('https://script.google.com/macros/s/MOCKTEST/exec*', route_handler)
    page.goto(base + '/index.html', wait_until='networkidle')
    page.wait_for_timeout(300)
    tab(page, 'mailbox')
    unlock_mailbox(page, '1728')
    page.wait_for_timeout(200)
    page.click('[data-action="open-settings"]')
    page.wait_for_selector('#sheetBackdrop:not(.hidden)')
    page.fill('#gasUrlInput', GAS_URL)
    page.click('[data-action="save-gas"]')
    page.wait_for_function("() => document.getElementById('sheetBackdrop').classList.contains('hidden')", timeout=5000)
    page.wait_for_timeout(200)
    C.ok('C01 연결 준비 완료', page.evaluate('window.__taeho.getMode()') == 'sync')

    # 통신 끊김 상태에서 태호가 글 보내기
    mock.fail = True
    tab(page, 'week')
    page.wait_for_timeout(150)
    page.fill('#bodyInput', SAMPLE_BODY)
    page.click('#view-week [data-action="submit-entry"]')
    page.wait_for_timeout(900)
    C.ok('C02 통신이 끊겨도 화면엔 바로 보냄 표시', 'active' in page.get_attribute('#view-archive', 'class') and '1주차 · 엄빠의 우체통 도착' in page.inner_text('#archiveContent'))
    C.ok('C03 서버엔 아직 안 감 (대기열에 쌓임)', len([e for e in mock.entries if e['status'] != 'draft']) == 0 and page.evaluate("() => JSON.parse(localStorage.getItem('taeho_queue_v2') || '[]').length") >= 1)
    tab(page, 'week')
    page.wait_for_timeout(250)
    C.ok('C04 오프라인 배너 표시', page.is_visible('#offlineBanner'))

    # 다시 연결 → focus 이벤트로 syncNow → 대기열 flush
    mock.fail = False
    page.evaluate("() => window.dispatchEvent(new Event('focus'))")
    page.wait_for_timeout(1500)
    C.ok('C05 다시 연결되면 대기열에서 서버로 자동 전송', mock._entry('w1') is not None and mock._entry('w1')['status'] == 'submitted', [e['status'] for e in mock.entries])
    C.ok('C06 대기열 비움', page.evaluate("() => JSON.parse(localStorage.getItem('taeho_queue_v2') || '[]').length") == 0)
    C.ok('C07 오프라인 배너 사라짐', not page.is_visible('#offlineBanner'))
    ctx.close()


# ──────────────────────────── 시나리오 D: 통합 허브 (생각노트 ↔ 영어 퀘스트) ────────────────────────────
def scenario_hub(browser, base, C):
    print('\n=== D. 통합 허브 (🎧 영어 링크 · 영어 퀘스트 로드 · ← 생각노트 복귀) ===')
    ctx = browser.new_context(**NEW_PAGE_ARGS)
    page = ctx.new_page()
    errors = attach_errors(page, [])
    page.goto(base + '/index.html', wait_until='networkidle')
    page.wait_for_timeout(400)

    en = page.locator('#view-week .header a.en-link')
    C.ok('D01 이번 주 헤더에 🎧 영어 링크 (english/)', en.count() == 1 and en.get_attribute('href') == 'english/' and en.inner_text().strip() == '🎧 영어', en.inner_text() if en.count() else 'none')
    hdr = page.evaluate("""() => {
      const b = document.querySelector('#view-week .brand span');
      const e = document.querySelector('#view-week .en-link').getBoundingClientRect();
      const p = document.querySelector('#view-week .pill-wrap').getBoundingClientRect();
      return { clip: b.scrollWidth > b.clientWidth + 1, enRight: e.right, pwRight: p.right, docW: document.documentElement.scrollWidth, vw: innerWidth };
    }""")
    C.ok('D02 390px 헤더 한 줄에 다 들어감 (브랜드 잘림 없음 · 가로 넘침 없음)', (not hdr['clip']) and hdr['enRight'] <= hdr['vw'] and hdr['pwRight'] <= hdr['vw'] and hdr['docW'] <= hdr['vw'], hdr)
    page.screenshot(path=os.path.join(DOWN, 'taeho_hub_note.png'))
    C.ok('D03 스크린샷 taeho_hub_note.png 저장', os.path.getsize(os.path.join(DOWN, 'taeho_hub_note.png')) > 30000)

    page.click('#view-week .en-link')
    page.wait_for_load_state('networkidle')
    page.wait_for_selector('.expr')
    page.wait_for_timeout(400)
    C.ok('D04 🎧 영어 → 영어 퀘스트 로드 (제목 · 발음 카드 4개)', page.title() == "Taeho's English Quest · Week 01" and page.locator('.expr').count() == 4, page.url)
    C.ok('D04b 영어 퀘스트 초4~6 쉬운 버전 표시', page.inner_text('.title-copy .lv').strip() == '초4~6' and page.locator('.expr .sentence').nth(0).inner_text() == 'Do you want to go to the woods?', page.inner_text('.title-copy'))
    back = page.locator('.back-pill')
    C.ok('D05 영어 화면 헤더에 ← 생각노트 링크 (../)', back.count() == 1 and back.get_attribute('href') == '../' and back.inner_text().strip() == '← 생각노트', back.inner_text() if back.count() else 'none')
    lay = page.evaluate("""() => {
      const pr = document.querySelector('.pill-row');
      const kids = Array.from(pr.children).map(k => k.getBoundingClientRect());
      return { overflow: Math.max(...kids.map(r => r.right)) > pr.getBoundingClientRect().right + 0.5, docW: document.documentElement.scrollWidth, vw: innerWidth };
    }""")
    C.ok('D06 390px 영어 헤더 넘침 없음', (not lay['overflow']) and lay['docW'] <= lay['vw'], lay)
    page.screenshot(path=os.path.join(DOWN, 'taeho_hub_english.png'))
    C.ok('D07 스크린샷 taeho_hub_english.png 저장', os.path.getsize(os.path.join(DOWN, 'taeho_hub_english.png')) > 30000)

    page.click('.back-pill')
    page.wait_for_load_state('networkidle')
    page.wait_for_timeout(400)
    C.ok('D08 ← 생각노트 → 생각노트 복귀', page.title() == '태호의 생각노트' and page.locator('#view-week.active').count() == 1, page.url)
    C.ok('D09 허브 이동 중 콘솔·페이지 오류 0건', len(errors) == 0, errors[:5])
    ctx.close()


# ──────────────────────────── 시나리오 E: 영어 퀘스트 AI 프리토킹 (/english/) ────────────────────────────
ENG_MOCK = r"""
(() => {
  window.__sttQueue = [];
  window.__ttsLog = [];
  class MockSR {
    constructor(){ this.lang=''; this.interimResults=false; this.continuous=false; this.maxAlternatives=1; }
    start(){
      const transcript = window.__sttQueue.length ? window.__sttQueue.shift() : '';
      setTimeout(()=>{ if(this.onstart) this.onstart({}); }, 10);
      setTimeout(()=>{
        if (transcript) { const r = [{transcript: transcript}]; r.isFinal = true; if (this.onresult) this.onresult({ resultIndex: 0, results: [r] }); }
        setTimeout(()=>{ if(this.onend) this.onend({}); }, 30);
      }, 80);
    }
    stop(){ setTimeout(()=>{ if(this.onend) this.onend({}); }, 10); }
    abort(){ setTimeout(()=>{ if(this.onend) this.onend({}); }, 10); }
  }
  window.SpeechRecognition = MockSR;
  window.webkitSpeechRecognition = MockSR;
  const synth = {
    speaking: false, _timer: null,
    speak(u){
      window.__ttsLog.push({ text: u.text, rate: u.rate, pitch: u.pitch, lang: u.lang });
      if (u.onstart) setTimeout(()=>{ try { u.onstart({}); } catch(e){} }, 5);
      if (this._timer) clearTimeout(this._timer);
      this._timer = setTimeout(()=>{ this.speaking = false; if (u.onend) { try { u.onend({}); } catch(e){} } }, 40);
    },
    cancel(){ if (this._timer) { clearTimeout(this._timer); this._timer = null; } this.speaking = false; },
    getVoices(){ return [{ lang: 'en-US', name: 'Mock EN' }]; },
    addEventListener(){}
  };
  Object.defineProperty(window, 'speechSynthesis', { value: synth, configurable: true, writable: true });
  window.SpeechSynthesisUtterance = function(text){ this.text = text; this.lang = ''; this.rate = 1; this.pitch = 1; };
})();
"""


def scenario_ai(browser, base, C):
    print('\n=== E. 영어 퀘스트 AI 프리토킹 (/english/ · Gemini Apps Script mock) ===')
    import time
    from urllib.parse import urlparse, parse_qs
    GAS = 'https://script.google.com/macros/s/MOCKTEST/exec'
    GREETING = 'Hi, Taeho! Ready to explore the woods? Where do you want to go first?'
    PATTERNS = ['Do you want to ...?', "Let's ...!", 'What should we ...?', 'We should ... before ...']
    RESP = {
        'ok': True,
        'reply': "Yes, let's go! What should we bring?",
        'reply_ko': '응, 가자! 우리 뭐 챙길까?',
        'tip': "want to 는 '워너'처럼 이어 말해요!",
        'patterns_used': ['Do you want to ...?', "Let's ...!"],
    }
    log = []
    pending = []

    def gas_route(route, request):
        if request.method == 'GET':
            act = (parse_qs(urlparse(request.url).query).get('action') or [''])[0]
            log.append({'method': 'GET', 'action': act})
            route.fulfill(status=200, body=json.dumps({'ok': True, 'hasKey': True}),
                          headers={'Content-Type': 'application/json; charset=utf-8', 'Access-Control-Allow-Origin': '*'})
            return
        payload = json.loads(request.post_data or '{}')
        log.append({'method': 'POST', 'action': payload.get('action'),
                    'content_type': request.headers.get('content-type', ''), 'payload': payload})
        pending.append(route)

    ctx = browser.new_context(**NEW_PAGE_ARGS)
    ctx.add_init_script(ENG_MOCK)
    page = ctx.new_page()
    errors = attach_errors(page, [])
    page.route('https://script.google.com/macros/s/MOCKTEST/exec*', gas_route)
    page.goto(base + '/english/index.html', wait_until='networkidle')
    page.wait_for_selector('.expr')
    page.wait_for_timeout(300)

    page.click('.tabbar [data-action="tab"][data-tab="chat"]')
    page.wait_for_timeout(150)
    page.click('[data-action="rp-mode"][data-mode="ai"]')
    page.wait_for_selector('.ai-setup')
    page.wait_for_timeout(150)
    C.ok('E01 영어 퀘스트 대화 모드 3개 (롤플레이 · 자유 질문 · AI 프리토킹)',
         page.locator('.seg-toggle button').count() == 3 and page.locator('[data-action="rp-mode"][data-mode="ai"]').inner_text().strip() == '🤖 AI 프리토킹')
    C.ok('E02 미연결 상태: /exec 연결 안내 카드', page.locator('.ai-setup').count() == 1 and page.locator('#aiGasUrlInput').count() == 1
         and '연결 확인' in page.inner_text('[data-action="ai-connect"]') and page.locator('.ai-chat').count() == 0)
    page.fill('#aiGasUrlInput', 'https://example.com/exec')
    page.click('[data-action="ai-connect"]')
    page.wait_for_selector('.ai-setup .error-box')
    C.ok('E03 잘못된 주소 → 안내 문구', 'script.google.com' in page.inner_text('.ai-setup .error-box') and not [g for g in log if g['action'] == 'ai_status'])

    page.fill('#aiGasUrlInput', GAS)
    page.click('[data-action="ai-connect"]')
    page.wait_for_selector('.ai-card')
    page.wait_for_timeout(250)
    C.ok('E04 연결 확인(ai_status) → 대화 화면 · 공용 키 taeho_gas_url에 저장',
         any(g['method'] == 'GET' and g['action'] == 'ai_status' for g in log)
         and page.evaluate("() => localStorage.getItem('taeho_gas_url')") == GAS
         and page.evaluate("() => localStorage.getItem('taeho_english_gas_url')") == GAS)
    C.ok('E05 레오 인사 + 자동 발화', page.locator('.ai-leo .ai-reply').nth(0).inner_text() == GREETING
         and any(e['text'] == GREETING for e in page.evaluate('() => window.__ttsLog')))
    C.ok('E06 시작 패턴 칩 4개', [page.locator('.ai-chip').nth(i).inner_text().strip() for i in range(page.locator('.ai-chip').count())] == PATTERNS)

    page.evaluate('() => { window.__ttsLog = []; }')
    page.fill('.ai-text-input', "Do you want to go to the woods? Let's go!")
    page.press('.ai-text-input', 'Enter')
    page.wait_for_selector('.ai-typing')
    C.ok('E07 생각 중 표시 + 내 말풍선', '레오가 생각하는 중...' in page.inner_text('.ai-typing') and page.locator('.ai-mine .b-en').nth(0).inner_text() == "Do you want to go to the woods? Let's go!")
    end = time.time() + 3
    while not pending and time.time() < end:
        page.wait_for_timeout(30)
    rec = log[-1]
    C.ok('E08 ai_chat POST (text/plain · history · topic · patterns)', len(pending) == 1 and rec['action'] == 'ai_chat'
         and rec['content_type'].lower().startswith('text/plain') and rec['payload']['message'] == "Do you want to go to the woods? Let's go!"
         and rec['payload']['history'] == [{'role': 'leo', 'text': GREETING}] and rec['payload']['patterns'] == PATTERNS and 'woods' in rec['payload']['topic'], rec['payload'])
    pending.pop(0).fulfill(status=200, body=json.dumps(RESP, ensure_ascii=False),
                           headers={'Content-Type': 'application/json; charset=utf-8', 'Access-Control-Allow-Origin': '*'})
    page.wait_for_selector('.ai-leo .pat-badge', timeout=4000)
    page.wait_for_timeout(150)
    row = page.locator('.ai-leo').nth(1)
    C.ok('E09 레오 답장 + 자동 발화(en-US · 0.92x)', page.locator('.ai-typing').count() == 0 and row.locator('.ai-reply').inner_text() == RESP['reply']
         and any(e['text'] == RESP['reply'] and e['lang'] == 'en-US' and abs(e['rate'] - 0.92) < 0.001 for e in page.evaluate('() => window.__ttsLog')), page.evaluate('() => window.__ttsLog'))
    C.ok('E10 ⭐ 패턴 성공! 배지 + ✨ 팁', row.locator('.pat-badge').inner_text().strip() == '⭐ 패턴 성공!' and RESP['tip'] in row.locator('.ai-tip').inner_text())
    C.ok('E11 번역 숨김 → 번역 보기 탭 → 한국어 표시', row.locator('.ai-reply-ko').count() == 0 and '번역 보기' in row.locator('[data-action="ai-toggle-ko"]').inner_text())
    row.locator('[data-action="ai-toggle-ko"]').click()
    page.wait_for_timeout(120)
    C.ok('E12 번역 표시', page.locator('.ai-leo').nth(1).locator('.ai-reply-ko').inner_text() == RESP['reply_ko'])
    lay = page.evaluate("() => ({ docW: document.documentElement.scrollWidth, vw: innerWidth })")
    C.ok('E13 390px 가로 넘침 없음', lay['docW'] <= lay['vw'], lay)

    page.click('[data-action="ai-reset"]')
    page.wait_for_timeout(200)
    C.ok('E14 대화 새로 시작 → 인사만 남음', page.locator('.ai-leo').count() == 1 and page.locator('.ai-mine').count() == 0
         and page.locator('.ai-leo .ai-reply').inner_text() == GREETING)
    C.ok('E15 AI 흐름 콘솔·페이지 오류 0건', len(errors) == 0, errors[:5])
    ctx.close()

    # 생각노트에서 이미 연결한 공용 키(taeho_gas_url)를 영어 앱이 그대로 쓰는지
    ctx2 = browser.new_context(**NEW_PAGE_ARGS)
    ctx2.add_init_script(ENG_MOCK)
    ctx2.add_init_script("try { localStorage.setItem('taeho_gas_url', '%s'); } catch (e) {}" % GAS)
    page2 = ctx2.new_page()
    ctx2.route('https://script.google.com/macros/s/MOCKTEST/exec*', gas_route)
    errors2 = attach_errors(page2, [])
    page2.goto(base + '/english/index.html', wait_until='networkidle')
    page2.wait_for_selector('.expr')
    page2.wait_for_timeout(250)
    page2.click('.tabbar [data-action="tab"][data-tab="chat"]')
    page2.wait_for_timeout(150)
    page2.click('[data-action="rp-mode"][data-mode="ai"]')
    page2.wait_for_selector('.ai-card')
    page2.wait_for_timeout(150)
    C.ok('E16 생각노트 공용 키(taeho_gas_url) 재사용 → 연결 카드 없이 바로 AI 대화', page2.locator('.ai-setup').count() == 0
         and page2.locator('.ai-leo .ai-reply').nth(0).inner_text() == GREETING)
    C.ok('E17 두 번째 흐름 콘솔·페이지 오류 0건', len(errors2) == 0, errors2[:5])
    ctx2.close()


def main():
    os.makedirs(TMP, exist_ok=True)
    os.makedirs(DOWN, exist_ok=True)
    C = Checks()
    topics_app = load_app_topics()
    topics_code = load_code_topics()
    print('=== 0. 기본 데이터 대조 ===')
    C.ok('0-1 Code.gs DEFAULT_TOPICS == app.js DEFAULT_TOPICS (24주치)', topics_app == topics_code)
    C.ok('0-2 주제 24개 모두 제목·안내·힌트 3개', len(topics_app) == 24 and all(t['title'] and t['subtitle'] and len(t['hints_json']) == 3 for t in topics_app))
    C.ok('0-3 각 주제 제목 중복 없음', len({t['title'] for t in topics_app}) == 24)
    hints_all = [h for t in topics_app for h in t['hints_json']]
    C.ok('0-4 모든 생각 힌트가 서로 다름', len(set(hints_all)) == len(hints_all) == 72)
    C.ok('0-5 Code.gs 필수 doGet/doPost 액션 구현', all(x in open(os.path.join(APP_DIR, 'Code.gs'), encoding='utf-8').read() for x in ["action === 'sync'", "handleSubmit_", "handleSaveDraft_", "handleSendReply_", "handleSetTopic_", "handleAddTopic_", "handleMarkRead_", "handleUpdatePin_", "handleUpdateConfig_"]))
    C.ok('0-6 탭 이름: 엄빠에게 보내기 🚀 · 엄빠 답장 · 엄빠 · 엄빠의 우체통', all(x in open(os.path.join(APP_DIR, 'index.html'), encoding='utf-8').read() + open(os.path.join(APP_DIR, 'app.js'), encoding='utf-8').read() for x in ['엄빠에게 보내기 🚀', '엄빠 답장', '>엄빠<', '엄빠의 우체통']))
    _av_svg = os.path.join(APP_DIR, 'assets', 'taeho-avatar.svg')
    C.ok('0-7 아바타 파일 존재 (assets/taeho-avatar.svg) · 실제 사진 파일 없음', os.path.isfile(_av_svg) and os.path.getsize(_av_svg) > 300 and not os.path.exists(os.path.join(APP_DIR, 'assets', 'taeho-avatar.jpg')))
    C.ok('0-8 PWA manifest · service worker · 아이콘', all(os.path.isfile(os.path.join(APP_DIR, f)) for f in ['manifest.json', 'sw.js', 'icon-192.png', 'icon-512.png', 'icon-maskable-512.png', 'apple-touch-icon.png']))
    _eng = os.path.join(APP_DIR, 'english')
    _eng_files = ['index.html', 'styles.css', 'data.js', 'matcher.js', 'app.js', 'manifest.json', 'sw.js']
    C.ok('0-9 영어 퀘스트 통합 번들 (english/) 존재', all(os.path.isfile(os.path.join(_eng, f)) for f in _eng_files) and os.path.isfile(os.path.join(_eng, 'icon-192.png')) and os.path.isfile(os.path.join(_eng, 'assets', 'fonts', 'Nunito-VF.woff2')))
    _imgs = []
    for _d, _s, _fs in os.walk(APP_DIR):
        for _f in _fs:
            if _f.lower().endswith(('.jpg', '.jpeg', '.heic', '.webp')):
                _imgs.append(os.path.relpath(os.path.join(_d, _f), APP_DIR))
    C.ok('0-10 실제 사진 파일 없음 (jpg/jpeg/heic/webp 0개 · 테스트 픽스처 제외)', [x for x in _imgs if not x.startswith('tests')] == [], _imgs)
    _sw_note = open(os.path.join(APP_DIR, 'sw.js'), encoding='utf-8').read()
    _sw_eng = open(os.path.join(_eng, 'sw.js'), encoding='utf-8').read()
    _cn = re.search(r"var CACHE = '([^']+)'", _sw_note)
    _ce = re.search(r"var CACHE = '([^']+)'", _sw_eng)
    _pn = re.search(r"var CACHE_PREFIX = '([^']+)'", _sw_note)
    _pe = re.search(r"var CACHE_PREFIX = '([^']+)'", _sw_eng)
    C.ok('0-11 서비스워커 캐시 이름 분리 (taeho-note-v3 · taeho-english-v3)', bool(_cn and _ce and _pn and _pe) and _cn.group(1) == 'taeho-note-v3' and _ce.group(1) == 'taeho-english-v3' and _pn.group(1) == 'taeho-note-' and _pe.group(1) == 'taeho-english-' and _cn.group(1) != _ce.group(1), [_cn and _cn.group(1), _ce and _ce.group(1)])
    _eng_data = open(os.path.join(_eng, 'data.js'), encoding='utf-8').read()
    _eng_app = open(os.path.join(_eng, 'app.js'), encoding='utf-8').read()
    _eng_html = open(os.path.join(_eng, 'index.html'), encoding='utf-8').read()
    C.ok('0-12 영어 퀘스트 초4~6 쉬운 버전 (레벨 배지 · 저장 키 v2)', "level: '초4~6'" in _eng_data and '>초4~6</span>' in _eng_html and '초6+' not in _eng_html and '초6+' not in _eng_data and 'taeho-english-week01-v2' in _eng_app and 'taeho-english-week01-v1' not in _eng_app, 'easy-v2')
    _code = open(os.path.join(APP_DIR, 'Code.gs'), encoding='utf-8').read()
    C.ok('0-13 Code.gs AI 프리토킹 백엔드 (ai_chat · ai_status · GEMINI_API_KEY · 영어_프리토킹 · gemini-2.5-flash)',
         all(x in _code for x in ["action === 'ai_status'", "action === 'ai_chat'", 'handleAiChat_', 'GEMINI_API_KEY', 'GEMINI_MODEL', '영어_프리토킹', 'gemini-2.5-flash',
                                  'generativelanguage.googleapis.com/v1beta/models/', ':generateContent?key=', 'responseMimeType', 'systemInstruction', 'missing_api_key', 'patterns_used', 'hasKey', 'try { logAiChat_']),
         'ai backend')
    _st_m = re.search(r"if \(action === 'ai_status'\) \{([\s\S]*?)\n    \}", _code)
    C.ok('0-14 ai_status 는 hasKey 불리언만 돌려줌 (키 값 노출 없음)', bool(_st_m) and 'Boolean(' in _st_m.group(1) and 'apiKey' not in _st_m.group(1) and 'getProperty(\'GEMINI_API_KEY\')' in _st_m.group(1), _st_m.group(1) if _st_m else 'none')
    C.ok('0-15 영어 앱 AI 프리토킹 UI (3모드 · 연결 카드 · taeho_gas_url 공용 키 · ai_chat)',
         all(x in _eng_app for x in ['🤖 AI 프리토킹', 'taeho_gas_url', 'taeho_english_gas_url', "action: 'ai_chat'", 'action=ai_status', '레오가 생각하는 중...', '⭐ 패턴 성공!', '✨ <b>팁</b>', '번역 보기', 'GEMINI_API_KEY']),
         'ai ui')
    _app_main = open(os.path.join(APP_DIR, 'app.js'), encoding='utf-8').read()
    C.ok('0-16 생각노트와 영어 앱이 같은 Apps Script 주소 열쇠(taeho_gas_url)를 씀', "gas: 'taeho_gas_url'" in _app_main and "GAS_KEY_SHARED = 'taeho_gas_url'" in _eng_app)

    srv, base = start_static_server()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            scenario_local(browser, base, C)
            scenario_sync(browser, base, topics_app, C)
            scenario_offline(browser, base, topics_app, C)
            scenario_hub(browser, base, C)
            scenario_ai(browser, base, C)
        finally:
            browser.close()
            srv.shutdown()

    report = {'total': len(C.rows), 'passed': C.passed, 'failed': C.failed, 'checks': C.rows}
    with open(os.path.join(APP_DIR, 'tests', 'last_report.json'), 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print('\n════════════════════════════════════════')
    print('통과 %d / %d  (실패 %d)' % (C.passed, len(C.rows), C.failed))
    print('════════════════════════════════════════')


if __name__ == '__main__':
    try:
        main()
    except AssertionError as e:
        print('\nTEST FAILED:', e)
        sys.exit(1)
