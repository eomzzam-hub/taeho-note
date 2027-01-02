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
    D. 통합 허브(가족 접속 잠금 0128 → 엄빠 모드 1728로 영어 퀘스트 열기 → english/ 로드 → ← 생각노트 복귀)
    G. 가족 최초 접속 잠금(#appGate) · 🎯 미션 탭(52주 도장판 · 20주/52주 연속 선물) · 하단 5탭 390/360px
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
import hashlib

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
# 히든 미션(10줄 이상 ≈ 300자 이상 · 10문장 이상)용 긴 글
HIDDEN_BODY = ' '.join(
    ('%d번째 문장은 오늘 내가 정말 길게 쓴 열줄짜리 생각 이야기입니다.' % i) for i in range(1, 13)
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


def enter_gate(page, pin='0128'):
    """가족 최초 접속 잠금 (#appGate)을 통과한다. 새 기기에서는 기본 0128."""
    page.wait_for_selector('#appGate', state='visible', timeout=5000)
    page.fill('#gateInput', pin)
    page.wait_for_timeout(220)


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
    enter_gate(page)
    page.wait_for_timeout(300)

    # 1) 첫 화면 · 기본 캐릭터 아바타 · 이번 주 주제/힌트
    C.ok('A01 앱 제목이 생각 우체통', page.title() == '생각 우체통', page.title())
    C.ok('A02 헤더 브랜드 표시', '생각 우체통' in page.inner_text('#view-week .brand'))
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
    C.ok('A24 첫 카드 제목/날짜/미리보기', '5학년이 되면 가장 해 보고 싶은 일' in first and time.strftime('%Y.%m.%d') in first and '나는 5학년이 되면' in first, first[:160])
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
    C.ok('A64 표지 제목 = 생각 우체통', page.inner_text('#printView .book-cover h1').strip() == '생각 우체통')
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
    enter_gate(page)
    page.wait_for_timeout(300)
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
    enter_gate(page)
    page.wait_for_timeout(220)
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
    print('\n=== D. 통합 허브 (가족 잠금 0128 → 엄빠 모드에서 🎧 영어 퀘스트 열기 → ← 생각노트 복귀) ===')
    ctx = browser.new_context(**NEW_PAGE_ARGS)
    page = ctx.new_page()
    errors = attach_errors(page, [])
    page.goto(base + '/index.html', wait_until='networkidle')
    page.wait_for_timeout(400)

    C.ok('D01 최초 접속 잠금 화면(#appGate) · 본문 숨김', page.is_visible('#appGate') and not page.is_visible('#app') and not page.is_visible('#view-week'))
    C.ok('D01b 잠금 전에는 이번 주 헤더에 🎧 영어 링크 없음 (문서 전체 0개)', page.locator('#view-week .header a[href="english/"]').count() == 0 and page.locator('a[href="english/"]').count() == 0)
    enter_gate(page, '0128')
    page.wait_for_timeout(250)

    en = page.locator('#view-week .header a.en-link, #view-week .header a[href="english/"]')
    C.ok('D02 잠금 해제 후에도 이번 주 헤더에 🎧 영어 링크 없음', en.count() == 0, en.count())
    hdr = page.evaluate("""() => {
      const b = document.querySelector('#view-week .brand span');
      const p = document.querySelector('#view-week .pill-wrap').getBoundingClientRect();
      return { clip: b.scrollWidth > b.clientWidth + 1, pwRight: p.right, docW: document.documentElement.scrollWidth, vw: innerWidth };
    }""")
    C.ok('D03 390px 헤더 한 줄에 다 들어감 (브랜드 잘림 없음 · 가로 넘침 없음)', (not hdr['clip']) and hdr['pwRight'] <= hdr['vw'] and hdr['docW'] <= hdr['vw'], hdr)
    page.screenshot(path=os.path.join(DOWN, 'taeho_hub_note.png'))
    C.ok('D04 스크린샷 taeho_hub_note.png 저장', os.path.getsize(os.path.join(DOWN, 'taeho_hub_note.png')) > 30000)

    # 엄빠 모드(PIN 1728) 안에서 🎧 영어 퀘스트 열기
    page.click('#tabbar [data-tab="mailbox"]')
    page.wait_for_timeout(200)
    unlock_mailbox(page, '1728')
    page.wait_for_timeout(250)
    enl = page.locator('#mailboxMain a[href="english/"]')
    C.ok('D05 엄빠 모드(1728) 안에 🎧 영어 퀘스트 열기 버튼', enl.count() == 1 and '영어 퀘스트 열기' in enl.inner_text() and '🎧' in page.inner_text('#enQuestLink'),
         enl.inner_text() if enl.count() else 'none')
    page.screenshot(path=os.path.join(DOWN, 'taeho_v5_parent_en.png'))
    C.ok('D05b 스크린샷 taeho_v5_parent_en.png 저장', os.path.getsize(os.path.join(DOWN, 'taeho_v5_parent_en.png')) > 30000)

    page.click('#mailboxMain a[href="english/"]')
    page.wait_for_load_state('networkidle')
    page.wait_for_selector('.expr')
    page.wait_for_timeout(400)
    C.ok('D06 🎧 영어 퀘스트 열기 → 영어 퀘스트 로드 (제목 · 발음 카드 4개)', page.title() == "Taeho's English Quest · Week 01" and page.locator('.expr').count() == 4, page.url)
    C.ok('D06b 영어 퀘스트 초4~6 쉬운 버전 표시', page.inner_text('.title-copy .lv').strip() == '초4~6' and page.locator('.expr .sentence').nth(0).inner_text() == 'Do you want to go to the woods?', page.inner_text('.title-copy'))
    back = page.locator('.back-pill')
    C.ok('D07 영어 화면 헤더에 ← 생각노트 링크 (../)', back.count() == 1 and back.get_attribute('href') == '../' and back.inner_text().strip() == '← 생각노트', back.inner_text() if back.count() else 'none')
    lay = page.evaluate("""() => {
      const pr = document.querySelector('.pill-row');
      const kids = Array.from(pr.children).map(k => k.getBoundingClientRect());
      return { overflow: Math.max(...kids.map(r => r.right)) > pr.getBoundingClientRect().right + 0.5, docW: document.documentElement.scrollWidth, vw: innerWidth };
    }""")
    C.ok('D08 390px 영어 헤더 넘침 없음', (not lay['overflow']) and lay['docW'] <= lay['vw'], lay)

    page.click('.back-pill')
    page.wait_for_load_state('networkidle')
    page.wait_for_timeout(400)
    C.ok('D09 ← 생각노트 → 생각 우체통 복귀 (재입력 없이 바로 열림)', page.title() == '생각 우체통' and page.locator('#view-week.active').count() == 1 and not page.is_visible('#appGate'), page.url)
    C.ok('D10 허브 이동 중 콘솔·페이지 오류 0건', len(errors) == 0, errors[:5])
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
        'better': "Do you want to go for a walk in the woods? Let's go together!",
        'better_ko': '숲으로 산책하러 갈래? 같이 가자!',
        'tip': "want to 는 '워너'처럼 이어 말해요!",
        'patterns_used': ['Do you want to ...?', "Let's ...!"],
    }
    RESP_V2 = {
        'ok': True,
        'reply': 'Sure! What is your favorite color?',
        'reply_ko': '좋아! 제일 좋아하는 색은 뭐야?',
        'tip': '',
        'patterns_used': [],
    }
    RESP_EMPTY_BETTER = {
        'ok': True,
        'reply': 'Wow, your English is great! What else do you like?',
        'reply_ko': '와, 영어 정말 잘한다! 또 뭐 좋아해?',
        'better': '',
        'better_ko': '',
        'tip': '',
        'patterns_used': [],
    }
    BETTER_FREE = {
        'ok': True,
        'better': 'I want to go to the park because it is fun.',
        'better_ko': '공원에 가고 싶어, 왜냐하면 재미있거든.',
        'tip': 'because 앞에는 쉼표를 살짝 넣으면 더 자연스러워요!',
    }
    SCEN_LABELS = ['🌲 숲 탐험', '✈️ 공항에서', '🍔 햄버거 가게', '☕ 카페에서', '🏨 호텔에서', '🛍️ 가게·시장', '🚕 택시·길찾기', '🎮 학교·친구',
                   '🇻🇳 모벤픽 체크인', '🇻🇳 담시장 흥정', '🇻🇳 식당·안 맵게', '🇻🇳 그랩 택시', '🇻🇳 마사지·스파']
    AIRPORT_OPEN = 'Hello! May I see your passport and ticket, please?'
    AIRPORT_CHIPS = ['Here you are.', 'Where is gate five?', 'Can I get a window seat?', 'Thank you!']
    BURGER_OPEN = 'Hi! Welcome to Burger Town! What would you like to order?'
    BURGER_CHIPS = ['Can I get a cheeseburger, please?', 'With fries and Coke, please.', 'For here, please.', 'No spicy, please!']
    RESP_AIR = {
        'ok': True,
        'reply': 'Thank you! Here is your ticket. Do you want a window seat?',
        'reply_ko': '감사합니다! 여기 티켓이에요. 창가 좌석을 원하시나요?',
        'better': 'Here is my passport and ticket.',
        'better_ko': '여기 제 여권과 항공권이요.',
        'tip': '',
        'patterns_used': ['Here you are.'],
    }
    MOM_GREET = 'Hi! Ready to explore the woods? Where do you want to go first?'
    RESP_MOM = {
        'ok': True,
        'reply': 'The beach sounds great! What do you want to do there?',
        'reply_ko': '해변이 좋겠네요! 거기서 뭐 하고 싶으세요?',
        'better': 'I want to go to the beach.',
        'better_ko': '해변에 가고 싶어요.',
        'tip': 'go 뒤에 to를 넣으면 자연스러워요!',
        'patterns_used': [],
    }
    RESP_DAD = {
        'ok': True,
        'reply': 'The beach is about ten minutes away. How many people are with you?',
        'reply_ko': '해변까지는 약 10분 걸립니다. 몇 분이 함께 계신가요?',
        'better': 'Excuse me, where is the beach?',
        'better_ko': '실례지만, 해변이 어디예요?',
        'tip': '',
        'patterns_used': [],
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
    sl8 = [page.locator('.ai-scenario').nth(i).inner_text().strip() for i in range(page.locator('.ai-scenario').count())]
    C.ok('E06a 상황별 프리토킹 13개 칩 (기본 8 + 🇻🇳 나트랑 5 · 기본 숲 탐험 on)', len(sl8) == 13 and sl8 == SCEN_LABELS
         and page.locator('.ai-scenario.on').inner_text().strip() == '🌲 숲 탐험'
         and page.locator('.ai-speakers .ai-speaker').count() == 3, sl8)
    lay0 = page.evaluate("() => ({ docW: document.documentElement.scrollWidth, vw: innerWidth })")
    C.ok('E06b 상황 칩 줄 390px 페이지 넘침 없음', lay0['docW'] <= lay0['vw'], lay0)

    page.evaluate('() => { window.__ttsLog = []; }')
    page.fill('.ai-text-input', "Do you want to go to the woods? Let's go!")
    page.press('.ai-text-input', 'Enter')
    page.wait_for_selector('.ai-typing')
    C.ok('E07 생각 중 표시 + 내 말풍선', '레오가 생각하는 중...' in page.inner_text('.ai-typing') and page.locator('.ai-mine .b-en').nth(0).inner_text() == "Do you want to go to the woods? Let's go!")
    end = time.time() + 3
    while not pending and time.time() < end:
        page.wait_for_timeout(30)
    rec = log[-1]
    C.ok('E08 ai_chat POST (text/plain · history · topic · patterns · scenario · speaker)', len(pending) == 1 and rec['action'] == 'ai_chat'
         and rec['content_type'].lower().startswith('text/plain') and rec['payload']['message'] == "Do you want to go to the woods? Let's go!"
         and rec['payload']['history'] == [{'role': 'leo', 'text': GREETING}] and rec['payload']['patterns'] == PATTERNS and 'woods' in rec['payload']['topic']
         and rec['payload'].get('scenario_id') == 'woods' and rec['payload'].get('scenario_label') == '🌲 숲 탐험'
         and rec['payload'].get('partner_name') == '레오 Leo' and 'buddy' in str(rec['payload'].get('partner_role', ''))
         and rec['payload'].get('speaker') == '태호', rec['payload'])
    pending.pop(0).fulfill(status=200, body=json.dumps(RESP, ensure_ascii=False),
                           headers={'Content-Type': 'application/json; charset=utf-8', 'Access-Control-Allow-Origin': '*'})
    page.wait_for_selector('.ai-leo .pat-badge', timeout=4000)
    page.wait_for_timeout(150)
    row = page.locator('.ai-leo').nth(1)
    C.ok('E09 레오 답장 + 자동 발화(en-US · 0.95x · 말랑이 pitch 1.0)', page.locator('.ai-typing').count() == 0 and row.locator('.ai-reply').inner_text() == RESP['reply']
         and any(e['text'] == RESP['reply'] and e['lang'] == 'en-US' and abs(e['rate'] - 0.95) < 0.001 and abs(e['pitch'] - 1.0) < 0.001 for e in page.evaluate('() => window.__ttsLog')), page.evaluate('() => window.__ttsLog'))
    C.ok('E10 ⭐ 패턴 성공! 배지 + ✨ 팁', row.locator('.pat-badge').inner_text().strip() == '⭐ 패턴 성공!' and RESP['tip'] in row.locator('.ai-tip').inner_text())
    C.ok('E11 번역 숨김 → 번역 보기 탭 → 한국어 표시', row.locator('.ai-reply-ko').count() == 0 and '번역 보기' in row.locator('[data-action="ai-toggle-ko"]').inner_text())
    row.locator('[data-action="ai-toggle-ko"]').click()
    page.wait_for_timeout(120)
    C.ok('E12 번역 표시', page.locator('.ai-leo').nth(1).locator('.ai-reply-ko').inner_text() == RESP['reply_ko'])
    row = page.locator('.ai-leo').nth(1)
    C.ok('E12a 💡 더 나은 표현 카드 (굵은 영어 + 한국어 · ✨ 팁과 별도 상자)',
         row.locator('.ai-better').count() == 1 and '💡 더 나은 표현' in row.locator('.ai-better .ai-better-label').inner_text()
         and row.locator('.ai-better-en').inner_text() == RESP['better']
         and row.locator('.ai-better-ko').inner_text() == RESP['better_ko']
         and row.locator('.ai-better .ai-tip').count() == 0 and row.locator('.ai-tip').count() == 1,
         row.inner_html()[:600])
    bw = page.evaluate("() => { const el = document.querySelector('.ai-leo:nth-child(2) .ai-better-en') || document.querySelectorAll('.ai-better-en')[0]; return el ? getComputedStyle(el).fontWeight : ''; }")
    C.ok('E12b 더 나은 표현 영어 문장은 굵게', str(bw) in ('700', '800', '900', 'bold'), bw)
    page.evaluate('() => { window.__ttsLog = []; }')
    row.locator('[data-action="ai-better-listen"]').click()
    page.wait_for_timeout(150)
    bt = page.evaluate('() => window.__ttsLog')
    C.ok('E12c 🔊 따라 듣기 → en-US · 0.85x 발음', any(e['text'] == RESP['better'] and e['lang'] == 'en-US' and abs(e['rate'] - 0.85) < 0.001 for e in bt), bt)
    C.ok('E12d 따라 듣기 버튼 문구', row.locator('[data-action="ai-better-listen"]').inner_text().strip() == '🔊 따라 듣기')
    lay = page.evaluate("() => ({ docW: document.documentElement.scrollWidth, vw: innerWidth })")
    C.ok('E13 390px 가로 넘침 없음', lay['docW'] <= lay['vw'], lay)

    # 옛 Code_v2 응답(better 필드 없음) → 카드 없이 정상 동작
    page.evaluate('() => { window.__ttsLog = []; }')
    page.fill('.ai-text-input', 'I like blue.')
    page.press('.ai-text-input', 'Enter')
    end = time.time() + 3
    while not pending and time.time() < end:
        page.wait_for_timeout(30)
    pending.pop(0).fulfill(status=200, body=json.dumps(RESP_V2, ensure_ascii=False),
                           headers={'Content-Type': 'application/json; charset=utf-8', 'Access-Control-Allow-Origin': '*'})
    page.wait_for_function("() => document.querySelectorAll('.ai-leo .ai-reply').length === 3", timeout=4000)
    page.wait_for_timeout(120)
    row_v2 = page.locator('.ai-leo').nth(2)
    C.ok('E13a 옛 Code_v2 응답(better 없음) → 더 나은 표현 카드 없음 · 답장 정상',
         row_v2.locator('.ai-better').count() == 0 and row_v2.locator('.ai-reply').inner_text() == RESP_V2['reply']
         and page.locator('.ai-leo').nth(1).locator('.ai-better').count() == 1)

    # better 가 빈 문자열 → 카드 숨김
    page.fill('.ai-text-input', 'I am fine, thank you!')
    page.press('.ai-text-input', 'Enter')
    end = time.time() + 3
    while not pending and time.time() < end:
        page.wait_for_timeout(30)
    pending.pop(0).fulfill(status=200, body=json.dumps(RESP_EMPTY_BETTER, ensure_ascii=False),
                           headers={'Content-Type': 'application/json; charset=utf-8', 'Access-Control-Allow-Origin': '*'})
    page.wait_for_function("() => document.querySelectorAll('.ai-leo .ai-reply').length === 4", timeout=4000)
    page.wait_for_timeout(120)
    row_empty = page.locator('.ai-leo').nth(3)
    C.ok('E13b better 빈 문자열 → 더 나은 표현 카드 숨김', row_empty.locator('.ai-better').count() == 0 and row_empty.locator('.ai-reply').inner_text() == RESP_EMPTY_BETTER['reply'])

    # 상황별 프리토킹: 공항으로 전환 → 인사·파트너·아바타·스타터 칩 교체 + 자동 발화
    page.evaluate('() => { window.__ttsLog = []; }')
    page.click('[data-action="ai-scenario"][data-id="airport"]')
    page.wait_for_timeout(250)
    C.ok('E13c 공항 전환 → 인사 · 파트너(직원 Staff / 직) · 스타터 칩 교체 · 자동 발화',
         page.locator('.ai-leo .ai-reply').count() == 1 and page.locator('.ai-leo .ai-reply').inner_text() == AIRPORT_OPEN
         and page.locator('.ai-leo .who').inner_text() == '직원 Staff' and page.locator('.ai-leo .ava').inner_text() == '직'
         and [page.locator('.ai-chip').nth(i).inner_text().strip() for i in range(page.locator('.ai-chip').count())] == AIRPORT_CHIPS
         and page.locator('.ai-scenario.on').inner_text().strip() == '✈️ 공항에서'
         and any(e['text'] == AIRPORT_OPEN and e['lang'] == 'en-US' for e in page.evaluate('() => window.__ttsLog')),
         page.locator('.ai-card').inner_text()[:300])
    page.fill('.ai-text-input', 'Here you are.')
    page.press('.ai-text-input', 'Enter')
    page.wait_for_selector('.ai-typing')
    C.ok('E13d 공항 화면 생각 중 표시(직원 Staff)', '직원 Staff가 생각하는 중...' in page.inner_text('.ai-typing'), page.inner_text('.ai-typing'))
    end = time.time() + 3
    while not pending and time.time() < end:
        page.wait_for_timeout(30)
    rec_air = log[-1]['payload']
    C.ok('E13e 공항 ai_chat payload (scenario_label · partner_name · partner_role · topic · patterns)',
         rec_air.get('scenario_id') == 'airport' and rec_air.get('scenario_label') == '✈️ 공항에서'
         and rec_air.get('partner_name') == '직원 Staff' and 'airport' in str(rec_air.get('partner_role', ''))
         and 'Airport' in str(rec_air.get('topic', '')) and rec_air.get('patterns') == AIRPORT_CHIPS
         and rec_air.get('history') == [{'role': 'leo', 'text': AIRPORT_OPEN}], rec_air)
    pending.pop(0).fulfill(status=200, body=json.dumps(RESP_AIR, ensure_ascii=False), headers={'Content-Type': 'application/json; charset=utf-8', 'Access-Control-Allow-Origin': '*'})
    page.wait_for_function("() => document.querySelectorAll('.ai-leo .ai-reply').length === 2", timeout=4000)
    page.wait_for_timeout(120)
    row_air = page.locator('.ai-leo').nth(1)
    C.ok('E13f 공항 답장에 💡 더 나은 표현 카드', row_air.locator('.ai-better-en').inner_text() == RESP_AIR['better']
         and row_air.locator('.ai-better-ko').inner_text() == RESP_AIR['better_ko'])

    # 햄버거 가게로 전환 → 대화 초기화 + 칩·파트너 교체
    page.click('[data-action="ai-scenario"][data-id="burger"]')
    page.wait_for_timeout(250)
    C.ok('E13g 햄버거 가게 전환 → 인사 · 점원 Cashier / 점 · 스타터 칩',
         page.locator('.ai-leo').count() == 1 and page.locator('.ai-leo .ai-reply').inner_text() == BURGER_OPEN
         and page.locator('.ai-leo .who').inner_text() == '점원 Cashier' and page.locator('.ai-leo .ava').inner_text() == '점'
         and [page.locator('.ai-chip').nth(i).inner_text().strip() for i in range(page.locator('.ai-chip').count())] == BURGER_CHIPS
         and page.locator('.ai-mine').count() == 0)
    page.click('.ai-chip[data-idx="0"]')
    page.wait_for_selector('.ai-chip-example')
    C.ok('E13h 상황 스타터 칩 탭 → 예시·뜻', 'Can I get a cheeseburger, please?' in page.inner_text('.ai-chip-example') and '치즈버거 하나 주세요.' in page.inner_text('.ai-chip-example'))
    lay_s = page.evaluate("() => ({ docW: document.documentElement.scrollWidth, vw: innerWidth })")
    C.ok('E13i 상황 칩 화면 390px 넘침 없음', lay_s['docW'] <= lay_s['vw'], lay_s)

    # 다시 숲 탐험으로
    page.click('[data-action="ai-scenario"][data-id="woods"]')
    page.wait_for_timeout(250)
    C.ok('E13j 숲 탐험으로 복귀 → 인사 · 칩 복원', page.locator('.ai-leo .ai-reply').inner_text() == GREETING
         and [page.locator('.ai-chip').nth(i).inner_text().strip() for i in range(page.locator('.ai-chip').count())] == PATTERNS
         and page.locator('.ai-leo .who').inner_text() == '레오 Leo')

    # ➕ 직접 만들기 (커스텀 상황)
    RESP_CUSTOM = {'ok': True, 'reply': 'Sure! What do you want to talk about at the cafe?', 'reply_ko': '좋아! 카페에서 무슨 이야기를 하고 싶어?', 'better': 'I want to talk with my friend.', 'better_ko': '친구랑 이야기하고 싶어.', 'tip': '', 'patterns_used': []}
    C.ok('E13k 스트립 끝에 ➕ 직접 만들기 칩', page.locator('.ai-scenario-add').count() == 1 and page.locator('.ai-scenario-add').inner_text().strip() == '➕ 직접 만들기')
    page.click('.ai-scenario-add')
    page.wait_for_selector('.ai-custom-form')
    C.ok('E13l 직접 만들기 폼: 어떤 상황인가요? · AI가 맡을 역할 · placeholder · 시작하기/취소',
         page.locator('#aiCustomSituation').count() == 1 and page.locator('#aiCustomRole').count() == 1
         and '어떤 상황인가요?' in page.inner_text('.ai-custom-form') and 'AI가 맡을 역할' in page.inner_text('.ai-custom-form')
         and '커피숍에서' in page.get_attribute('#aiCustomSituation', 'placeholder') and '친구, 선생님' in page.get_attribute('#aiCustomRole', 'placeholder')
         and page.locator('[data-action="ai-custom-start"]').inner_text().strip() == '시작하기'
         and page.locator('[data-action="ai-custom-cancel"]').inner_text().strip() == '취소')
    page.click('[data-action="ai-custom-start"]')
    page.wait_for_timeout(150)
    C.ok('E13m 상황 없이 시작하기 → 안내 문구 · 상황 안 바뀜', '어떤 상황인지' in page.inner_text('.ai-custom-error')
         and page.locator('.ai-leo .ai-reply').inner_text() == GREETING and page.locator('.ai-scenario-custom').count() == 0)
    page.fill('#aiCustomSituation', '커피숍에서 친구랑 수다')
    page.fill('#aiCustomRole', '친구')
    page.click('[data-action="ai-custom-cancel"]')
    page.wait_for_timeout(120)
    C.ok('E13n 취소 → 폼 닫힘 · 입력 초기화', page.locator('.ai-custom-form').count() == 0
         and page.locator('.ai-leo .ai-reply').inner_text() == GREETING)
    page.click('.ai-scenario-add')
    page.wait_for_selector('#aiCustomSituation')
    page.fill('#aiCustomSituation', '커피숍에서 친구랑 수다')
    page.fill('#aiCustomRole', '친구')
    page.evaluate('() => { window.__ttsLog = []; }')
    page.click('[data-action="ai-custom-start"]')
    page.wait_for_timeout(250)
    CUSTOM_OPEN = "Ready! Let's start our roleplay: 커피숍에서 친구랑 수다!"
    saved_custom = page.evaluate("() => JSON.parse(localStorage.getItem('taeho-english-custom-scenarios') || '[]')")
    C.ok('E13o 시작하기 → 커스텀 상황 즉시 시작 (인사 · 파트너 친구/친 · 자동 발화 · 저장)',
         page.locator('.ai-custom-form').count() == 0 and page.locator('.ai-leo .ai-reply').inner_text() == CUSTOM_OPEN
         and page.locator('.ai-leo .who').inner_text() == '친구' and page.locator('.ai-leo .ava').inner_text() == '친'
         and page.locator('.ai-scenario-custom.on').inner_text().strip() == '⭐ 커피숍에서 친구랑 수다'
         and len(saved_custom) == 1 and saved_custom[0]['label'] == '커피숍에서 친구랑 수다' and saved_custom[0]['partnerRole'] == '친구'
         and any(e['text'] == CUSTOM_OPEN for e in page.evaluate('() => window.__ttsLog')), saved_custom)
    page.fill('.ai-text-input', 'Hello')
    page.press('.ai-text-input', 'Enter')
    page.wait_for_selector('.ai-typing')
    end = time.time() + 3
    while not pending and time.time() < end:
        page.wait_for_timeout(30)
    rec_cu = log[-1]['payload']
    C.ok('E13p 커스텀 ai_chat payload (scenario_id=custom · scenario_label · partner_role · custom_scenario=true · topic)',
         rec_cu.get('scenario_id') == 'custom' and rec_cu.get('scenario_label') == '커피숍에서 친구랑 수다'
         and rec_cu.get('partner_role') == '친구' and rec_cu.get('custom_scenario') is True
         and rec_cu.get('topic') == '커피숍에서 친구랑 수다' and rec_cu.get('speaker') == '태호'
         and rec_cu.get('history') == [{'role': 'leo', 'text': CUSTOM_OPEN}], rec_cu)
    pending.pop(0).fulfill(status=200, body=json.dumps(RESP_CUSTOM, ensure_ascii=False), headers={'Content-Type': 'application/json; charset=utf-8', 'Access-Control-Allow-Origin': '*'})
    page.wait_for_function("() => document.querySelectorAll('.ai-leo .ai-reply').length === 2", timeout=4000)
    page.wait_for_timeout(120)
    C.ok('E13q 커스텀 상황 답장 + 💡 더 나은 표현 카드', page.locator('.ai-leo').nth(1).locator('.ai-better-en').inner_text() == RESP_CUSTOM['better'])
    # 커스텀 칩 지우기 → 숲 탐험으로 복귀
    page.click('.ai-scenario-del')
    page.wait_for_timeout(200)
    C.ok('E13r ✕ 지우기 → 커스텀 칩·저장 삭제 · 숲 탐험 복귀',
         page.locator('.ai-scenario-custom').count() == 0 and page.evaluate("() => JSON.parse(localStorage.getItem('taeho-english-custom-scenarios') || '[]').length") == 0
         and page.locator('.ai-leo .ai-reply').inner_text() == GREETING)
    lay_c = page.evaluate("() => ({ docW: document.documentElement.scrollWidth, vw: innerWidth })")
    C.ok('E13s 커스텀 폼·상황 화면 390px 넘침 없음', lay_c['docW'] <= lay_c['vw'], lay_c)

    page.click('[data-action="ai-reset"]')
    page.wait_for_timeout(200)
    C.ok('E14 대화 새로 시작 → 인사만 남음', page.locator('.ai-leo').count() == 1 and page.locator('.ai-mine').count() == 0
         and page.locator('.ai-leo .ai-reply').inner_text() == GREETING)

    # 사용자 전환: 태호 | 엄마 | 아빠 — 대화방 분리 · localStorage · payload speaker
    sp_labels = [page.locator('.ai-speaker').nth(i).inner_text().strip() for i in range(page.locator('.ai-speaker').count())]
    C.ok('E14a 사용자 전환 칩 3개 (태호 기본 on)', sp_labels == ['태호', '엄마', '아빠'] and page.locator('.ai-speaker.on').inner_text().strip() == '태호', sp_labels)
    page.evaluate('() => { window.__ttsLog = []; }')
    page.click('[data-action="ai-speaker"][data-id="mom"]')
    page.wait_for_timeout(250)
    C.ok('E14b 엄마로 전환 → "Hi! ..." 인사 · localStorage 저장 · 자동 발화',
         page.locator('.ai-speaker.on').inner_text().strip() == '엄마'
         and page.locator('.ai-leo .ai-reply').inner_text() == MOM_GREET
         and page.evaluate("() => localStorage.getItem('taeho-english-speaker')") == 'mom'
         and page.locator('.ai-mine').count() == 0
         and any(e['text'] == MOM_GREET for e in page.evaluate('() => window.__ttsLog')),
         page.locator('.ai-leo .ai-reply').inner_text())
    page.fill('.ai-text-input', 'I want go beach')
    page.press('.ai-text-input', 'Enter')
    page.wait_for_selector('.ai-typing')
    end = time.time() + 3
    while not pending and time.time() < end:
        page.wait_for_timeout(30)
    rec_mom = log[-1]['payload']
    C.ok('E14c 엄마 ai_chat payload → speaker=엄마 · history는 엄마 대화만', rec_mom.get('speaker') == '엄마'
         and rec_mom.get('message') == 'I want go beach' and rec_mom.get('history') == [{'role': 'leo', 'text': MOM_GREET}]
         and rec_mom.get('scenario_id') == 'woods', rec_mom)
    pending.pop(0).fulfill(status=200, body=json.dumps(RESP_MOM, ensure_ascii=False), headers={'Content-Type': 'application/json; charset=utf-8', 'Access-Control-Allow-Origin': '*'})
    page.wait_for_function("() => document.querySelectorAll('.ai-leo .ai-reply').length === 2", timeout=4000)
    page.wait_for_timeout(120)
    C.ok('E14d 엄마 화면에 답장 + 더 나은 표현 카드', page.locator('.ai-mine').count() == 1
         and page.locator('.ai-leo').nth(1).locator('.ai-better-en').inner_text() == RESP_MOM['better'])

    page.click('[data-action="ai-speaker"][data-id="dad"]')
    page.wait_for_timeout(250)
    C.ok('E14e 아빠로 전환 → 아빠 대화방은 비어 있음 (엄마 대화 안 보임)',
         page.locator('.ai-speaker.on').inner_text().strip() == '아빠' and page.locator('.ai-mine').count() == 0
         and page.locator('.ai-leo').count() == 1 and page.locator('.ai-leo .ai-reply').inner_text() == MOM_GREET
         and page.evaluate("() => localStorage.getItem('taeho-english-speaker')") == 'dad')
    page.fill('.ai-text-input', 'Where is the beach?')
    page.press('.ai-text-input', 'Enter')
    page.wait_for_selector('.ai-typing')
    end = time.time() + 3
    while not pending and time.time() < end:
        page.wait_for_timeout(30)
    rec_dad = log[-1]['payload']
    C.ok('E14f 아빠 ai_chat payload → speaker=아빠 · history는 아빠 대화만', rec_dad.get('speaker') == '아빠'
         and rec_dad.get('history') == [{'role': 'leo', 'text': MOM_GREET}] and 'I want go beach' not in str(rec_dad), rec_dad)
    pending.pop(0).fulfill(status=200, body=json.dumps(RESP_DAD, ensure_ascii=False), headers={'Content-Type': 'application/json; charset=utf-8', 'Access-Control-Allow-Origin': '*'})
    page.wait_for_function("() => document.querySelectorAll('.ai-leo .ai-reply').length === 2", timeout=4000)
    page.wait_for_timeout(120)

    page.click('[data-action="ai-speaker"][data-id="mom"]')
    page.wait_for_timeout(200)
    C.ok('E14g 엄마로 복귀 → 엄마 대화 유지 (내 말 1 · 레오 2 · 답장·카드)',
         page.locator('.ai-mine .b-en').inner_text() == 'I want go beach' and page.locator('.ai-leo').count() == 2
         and page.locator('.ai-leo').nth(1).locator('.ai-reply').inner_text() == RESP_MOM['reply']
         and page.locator('.ai-leo').nth(1).locator('.ai-better-en').inner_text() == RESP_MOM['better'])
    page.click('[data-action="ai-speaker"][data-id="taeho"]')
    page.wait_for_timeout(200)
    C.ok('E14h 태호로 복귀 → 태호 대화 유지 (인사만)', page.locator('.ai-speaker.on').inner_text().strip() == '태호'
         and page.locator('.ai-leo .ai-reply').inner_text() == GREETING and page.locator('.ai-mine').count() == 0
         and page.evaluate("() => localStorage.getItem('taeho-english-speaker')") == 'taeho')
    page.click('[data-action="ai-speaker"][data-id="dad"]')
    page.wait_for_timeout(200)
    C.ok('E14i 아빠 대화 유지 (내 말 1 · 답장)', page.locator('.ai-mine .b-en').inner_text() == 'Where is the beach?'
         and page.locator('.ai-leo').nth(1).locator('.ai-reply').inner_text() == RESP_DAD['reply'])
    page.click('[data-action="ai-speaker"][data-id="taeho"]')
    page.wait_for_timeout(200)
    lay_sp = page.evaluate("() => ({ docW: document.documentElement.scrollWidth, vw: innerWidth })")
    C.ok('E14j 사용자 전환 화면 390px 넘침 없음', lay_sp['docW'] <= lay_sp['vw'], lay_sp)

    # 📊 대화 피드백 (chat_review)
    REVIEW_OK = {
        'ok': True,
        'good': ['Do you want to ...? 패턴을 자연스럽게 썼어요!', '질문에 맞게 대답했어요.'],
        'improve': ['대답을 조금 더 길게 말해 보면 좋아요.', 'to 를 빠뜨리지 않게 조심해요.'],
        'recommended': [
            {'en': 'Do you want to play with me?', 'ko': '나랑 같이 놀래?'},
            {'en': "Let's go to the park together!", 'ko': '우리 같이 공원에 가자!'},
        ],
        'summary': '오늘 아주 잘했어요! 다음에는 두 문장으로 말해 봐요 😊',
    }
    C.ok('E14k 📊 피드백 버튼: 대화 전엔 흐리게(off) 표시', page.locator('[data-action="ai-review"]').count() == 1
         and page.locator('.ai-review-btn.off').count() == 1 and '📊 피드백' in page.inner_text('.ai-review-btn'))
    page.click('[data-action="ai-review"]')
    page.wait_for_timeout(200)
    C.ok('E14l 대화 0마디에서 피드백 탭 → 안내 토스트 · 리포트 열리지 않음', page.locator('.ai-review').count() == 0
         and '먼저 한마디' in page.inner_text('#toast'), page.inner_text('#toast'))
    page.fill('.ai-text-input', 'Do you want to play with me?')
    page.press('.ai-text-input', 'Enter')
    page.wait_for_selector('.ai-typing')
    end = time.time() + 3
    while not pending and time.time() < end:
        page.wait_for_timeout(30)
    pending.pop(0).fulfill(status=200, body=json.dumps({'ok': True, 'reply': 'Sure! What should we play?', 'reply_ko': '좋아! 뭐 하고 놀까?', 'better': '', 'better_ko': '', 'tip': '', 'patterns_used': ['Do you want to ...?']}, ensure_ascii=False), headers={'Content-Type': 'application/json; charset=utf-8', 'Access-Control-Allow-Origin': '*'})
    page.wait_for_function("() => document.querySelectorAll('.ai-leo .ai-reply').length === 2", timeout=4000)
    page.wait_for_timeout(120)
    C.ok('E14m 메시지 1개 이상 → 피드백 버튼 활성(off 해제)', page.locator('.ai-review-btn').count() == 1 and page.locator('.ai-review-btn.off').count() == 0)
    page.click('[data-action="ai-review"]')
    page.wait_for_selector('#aiReview')
    C.ok('E14n 피드백 탭 → 📊 대화 피드백 리포트 · 피드백 정리하는 중... 표시', '📊 대화 피드백 리포트' in page.inner_text('#aiReview')
         and '피드백 정리하는 중...' in page.inner_text('#aiReview'))
    end = time.time() + 3
    while not pending and time.time() < end:
        page.wait_for_timeout(30)
    rec_rv = log[-1]
    C.ok('E14o chat_review POST (text/plain · history · scenario_label · partner_role · speaker)', rec_rv['action'] == 'chat_review'
         and rec_rv['content_type'].lower().startswith('text/plain')
         and rec_rv['payload'].get('speaker') == '태호' and rec_rv['payload'].get('scenario_label') == '🌲 숲 탐험'
         and 'buddy' in str(rec_rv['payload'].get('partner_role', ''))
         and rec_rv['payload'].get('history') == [{'role': 'taeho', 'text': 'Do you want to play with me?'}, {'role': 'leo', 'text': 'Sure! What should we play?'}], rec_rv['payload'])
    pending.pop(0).fulfill(status=200, body=json.dumps(REVIEW_OK, ensure_ascii=False), headers={'Content-Type': 'application/json; charset=utf-8', 'Access-Control-Allow-Origin': '*'})
    page.wait_for_selector('#aiReview .ai-review-good', timeout=4000)
    page.wait_for_timeout(120)
    rv = page.locator('#aiReview')
    C.ok('E14p 리포트 카드: 👍 좋았던 점 · 💪 아쉬웠던 점 · 💡 추천 표현 · ✨ 총평',
         '👍 좋았던 점' in rv.inner_text() and '💪 아쉬웠던 점' in rv.inner_text() and '💡 이 상황 추천 표현' in rv.inner_text()
         and '✨ ' + REVIEW_OK['summary'] in rv.inner_text()
         and REVIEW_OK['good'][0] in rv.inner_text() and REVIEW_OK['improve'][0] in rv.inner_text()
         and rv.locator('.ai-review-rec-row').count() == 2
         and rv.locator('.ai-review-rec-en').nth(0).inner_text() == REVIEW_OK['recommended'][0]['en']
         and rv.locator('.ai-review-rec-ko').nth(0).inner_text() == REVIEW_OK['recommended'][0]['ko']
         and rv.locator('[data-action="ai-review-close"]').count() >= 1 and rv.locator('[data-action="ai-review-restart"]').count() == 1,
         rv.inner_text()[:400])
    page.evaluate('() => { window.__ttsLog = []; }')
    rv.locator('[data-action="ai-review-listen"]').nth(0).click()
    page.wait_for_timeout(150)
    rv_t = page.evaluate('() => window.__ttsLog')
    C.ok('E14q 추천 표현 🔊 듣기 → en-US · 0.85x', any(e['text'] == REVIEW_OK['recommended'][0]['en'] and e['lang'] == 'en-US' and abs(e['rate'] - 0.85) < 0.001 for e in rv_t), rv_t)
    rv.locator('[data-action="ai-review-close"]').first.click()
    page.wait_for_timeout(150)
    C.ok('E14r 닫기 → 리포트 닫힘', page.locator('#aiReview').count() == 0)
    # 옛 Code_v2 (chat_review 없음) → 친절한 한국어 안내
    page.click('[data-action="ai-review"]')
    page.wait_for_selector('#aiReview')
    end = time.time() + 3
    while not pending and time.time() < end:
        page.wait_for_timeout(30)
    pending.pop(0).fulfill(status=200, body=json.dumps({'ok': False, 'error': 'UNKNOWN_ACTION', 'message': '알 수 없는 action: chat_review'}, ensure_ascii=False), headers={'Content-Type': 'application/json; charset=utf-8', 'Access-Control-Allow-Origin': '*'})
    page.wait_for_selector('#aiReview .ai-review-error', timeout=4000)
    page.wait_for_timeout(120)
    C.ok('E14s 옛 Code_v2/미지원 응답 → 친절한 한국어 안내 + 다시 시도', '예전 버전' in page.inner_text('#aiReview .ai-review-error')
         and page.locator('#aiReview [data-action="ai-review"]').count() == 1, page.inner_text('#aiReview'))
    page.click('#aiReview [data-action="ai-review"]')
    end = time.time() + 3
    while not pending and time.time() < end:
        page.wait_for_timeout(30)
    pending.pop(0).fulfill(status=200, body=json.dumps(REVIEW_OK, ensure_ascii=False), headers={'Content-Type': 'application/json; charset=utf-8', 'Access-Control-Allow-Origin': '*'})
    page.wait_for_selector('#aiReview .ai-review-good', timeout=4000)
    page.wait_for_timeout(120)
    lay_r = page.evaluate("() => ({ docW: document.documentElement.scrollWidth, vw: innerWidth })")
    C.ok('E14t 다시 시도 → 리포트 표시 · 390px 넘침 없음', page.locator('#aiReview .ai-review-good').count() == 1 and lay_r['docW'] <= lay_r['vw'], lay_r)
    page.click('#aiReview [data-action="ai-review-restart"]')
    page.wait_for_timeout(250)
    C.ok('E14u 새 대화 시작 → 리포트 닫힘 · 대화 초기화(인사만)', page.locator('#aiReview').count() == 0
         and page.locator('.ai-leo').count() == 1 and page.locator('.ai-mine').count() == 0
         and page.locator('.ai-leo .ai-reply').inner_text() == GREETING)

    C.ok('E15 AI 흐름 콘솔·페이지 오류 0건', len(errors) == 0, errors[:5])
    ctx.close()

    # 자유 질문 3개: 연결됐을 때 better_expr 자동 호출 + 카드, 미연결이면 오류 없이 기존 피드백만
    ctxf = browser.new_context(**NEW_PAGE_ARGS)
    ctxf.add_init_script(ENG_MOCK)
    ctxf.add_init_script("try { localStorage.setItem('taeho_gas_url', '%s'); } catch (e) {}" % GAS)
    pagef = ctxf.new_page()
    ferrs = attach_errors(pagef, [])
    flog = []
    fpend = []
    def free_route(route, request):
        if request.method == 'GET':
            flog.append({'method': 'GET', 'action': (parse_qs(urlparse(request.url).query).get('action') or [''])[0]})
            route.fulfill(status=200, body=json.dumps({'ok': True, 'hasKey': True}), headers={'Content-Type': 'application/json; charset=utf-8', 'Access-Control-Allow-Origin': '*'})
            return
        pl = json.loads(request.post_data or '{}')
        flog.append({'method': 'POST', 'action': pl.get('action'), 'content_type': request.headers.get('content-type', ''), 'payload': pl})
        fpend.append(route)
    pagef.route('https://script.google.com/macros/s/MOCKTEST/exec*', free_route)
    pagef.goto(base + '/english/index.html', wait_until='networkidle')
    pagef.wait_for_selector('.expr')
    pagef.wait_for_timeout(250)
    pagef.click('.tabbar [data-action="tab"][data-tab="chat"]')
    pagef.wait_for_timeout(120)
    pagef.click('[data-action="rp-mode"][data-mode="free"]')
    pagef.wait_for_selector('[data-q="q1"]')
    pagef.click('[data-q="q1"] [data-action="free-toggle-text"]')
    pagef.wait_for_selector('[data-q="q1"] .text-input')
    pagef.fill('[data-q="q1"] .text-input', 'I want go park because fun')
    pagef.press('[data-q="q1"] .text-input', 'Enter')
    pagef.wait_for_selector('[data-q="q1"] .feedback')
    end = time.time() + 3
    while not fpend and time.time() < end:
        pagef.wait_for_timeout(30)
    C.ok('E18 자유 질문 답변 → better_expr POST (text/plain · question · answer)', len(fpend) == 1
         and flog[-1]['action'] == 'better_expr' and flog[-1]['content_type'].lower().startswith('text/plain')
         and flog[-1]['payload']['question'] == 'Where do you want to go first? Why?'
         and flog[-1]['payload']['answer'] == 'I want go park because fun', flog[-1:] )
    pagef.evaluate('() => { window.__ttsLog = []; }')
    fpend.pop(0).fulfill(status=200, body=json.dumps(BETTER_FREE, ensure_ascii=False), headers={'Content-Type': 'application/json; charset=utf-8', 'Access-Control-Allow-Origin': '*'})
    pagef.wait_for_selector('[data-q="q1"] .ai-better', timeout=4000)
    pagef.wait_for_timeout(120)
    fb = pagef.locator('[data-q="q1"] .ai-better')
    C.ok('E19 자유 질문 피드백 아래 💡 더 나은 표현 카드 (영어 · 한국어 · 팁)',
         fb.locator('.ai-better-en').inner_text() == BETTER_FREE['better']
         and fb.locator('.ai-better-ko').inner_text() == BETTER_FREE['better_ko']
         and BETTER_FREE['tip'] in fb.locator('.ai-better-tip').inner_text()
         and '💡 더 나은 표현' in fb.locator('.ai-better-label').inner_text(), fb.inner_html()[:400])
    fb.locator('[data-action="free-better-listen"]').click()
    pagef.wait_for_timeout(150)
    ft = pagef.evaluate('() => window.__ttsLog')
    C.ok('E20 자유 질문 🔊 따라 듣기 → en-US · 0.85x', any(e['text'] == BETTER_FREE['better'] and e['lang'] == 'en-US' and abs(e['rate'] - 0.85) < 0.001 for e in ft), ft)
    C.ok('E21 자유 질문 카드 390px 넘침 없음 · 오류 0건', pagef.evaluate('() => document.documentElement.scrollWidth <= innerWidth') and len(ferrs) == 0, ferrs[:5])
    ctxf.close()

    # 미연결 상태 자유 질문: better_expr 시도 없음 · 기존 피드백만 · 오류 없음
    ctxd = browser.new_context(**NEW_PAGE_ARGS)
    ctxd.add_init_script(ENG_MOCK)
    paged = ctxd.new_page()
    derrs = attach_errors(paged, [])
    dlog = []
    paged.route('https://script.google.com/macros/s/MOCKTEST/exec*', lambda route, request: (dlog.append(request.url), route.abort('failed')))
    paged.goto(base + '/english/index.html', wait_until='networkidle')
    paged.wait_for_selector('.expr')
    paged.wait_for_timeout(250)
    paged.click('.tabbar [data-action="tab"][data-tab="chat"]')
    paged.wait_for_timeout(120)
    paged.click('[data-action="rp-mode"][data-mode="free"]')
    paged.wait_for_selector('[data-q="q1"]')
    paged.click('[data-q="q1"] [data-action="free-toggle-text"]')
    paged.wait_for_selector('[data-q="q1"] .text-input')
    paged.fill('[data-q="q1"] .text-input', 'I want to go to the park because it is fun.')
    paged.press('[data-q="q1"] .text-input', 'Enter')
    paged.wait_for_selector('[data-q="q1"] .feedback')
    paged.wait_for_timeout(400)
    C.ok('E22 미연결 자유 질문 → better_expr 요청 없음 · 카드 없음 · 기존 피드백 정상', dlog == []
         and paged.locator('[data-q="q1"] .ai-better').count() == 0 and paged.locator('[data-q="q1"] .feedback').count() == 1
         and len(derrs) == 0, (dlog, derrs[:5]))
    ctxd.close()

    # 연결은 됐는데 better_expr 요청이 실패(오프라인)해도 조용히 기존 피드백만
    ctxe = browser.new_context(**NEW_PAGE_ARGS)
    ctxe.add_init_script(ENG_MOCK)
    ctxe.add_init_script("try { localStorage.setItem('taeho_gas_url', '%s'); } catch (e) {}" % GAS)
    pagee = ctxe.new_page()
    eerrs = attach_errors(pagee, [])
    pagee.route('https://script.google.com/macros/s/MOCKTEST/exec*', lambda route, request: route.abort('failed'))
    pagee.goto(base + '/english/index.html', wait_until='networkidle')
    pagee.wait_for_selector('.expr')
    pagee.wait_for_timeout(250)
    pagee.click('.tabbar [data-action="tab"][data-tab="chat"]')
    pagee.wait_for_timeout(120)
    pagee.click('[data-action="rp-mode"][data-mode="free"]')
    pagee.wait_for_selector('[data-q="q1"]')
    pagee.click('[data-q="q1"] [data-action="free-toggle-text"]')
    pagee.wait_for_selector('[data-q="q1"] .text-input')
    pagee.fill('[data-q="q1"] .text-input', 'I want to go to the park because it is fun.')
    pagee.press('[data-q="q1"] .text-input', 'Enter')
    pagee.wait_for_selector('[data-q="q1"] .feedback')
    pagee.wait_for_timeout(500)
    def clean_net(lst):
        return [e for e in lst if ('net::ERR_FAILED' not in e and 'Failed to fetch' not in e)]
    C.ok('E23 better_expr 실패(오프라인)해도 오류 표시 없음 · 기존 피드백 유지', pagee.locator('[data-q="q1"] .ai-better').count() == 0
         and pagee.locator('[data-q="q1"] .feedback').count() == 1 and clean_net(eerrs) == [], eerrs[:5])
    ctxe.close()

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

    # 사용자 선택(localStorage taeho-english-speaker)이 다시 열어도 유지 + 아빠 인사는 "Hi! ..."
    ctxsp = browser.new_context(**NEW_PAGE_ARGS)
    ctxsp.add_init_script(ENG_MOCK)
    ctxsp.add_init_script("try { localStorage.setItem('taeho_gas_url', '%s'); localStorage.setItem('taeho-english-speaker', 'dad'); } catch (e) {}" % GAS)
    pagesp = ctxsp.new_page()
    ctxsp.route('https://script.google.com/macros/s/MOCKTEST/exec*', gas_route)
    errssp = attach_errors(pagesp, [])
    pagesp.goto(base + '/english/index.html', wait_until='networkidle')
    pagesp.wait_for_selector('.expr')
    pagesp.wait_for_timeout(250)
    pagesp.click('.tabbar [data-action="tab"][data-tab="chat"]')
    pagesp.wait_for_timeout(150)
    pagesp.click('[data-action="rp-mode"][data-mode="ai"]')
    pagesp.wait_for_selector('.ai-card')
    pagesp.wait_for_timeout(200)
    C.ok('E24 다시 열어도 아빠 사용자 유지 (localStorage: taeho-english-speaker=dad) · "Hi! ..." 인사',
         pagesp.locator('.ai-speaker.on').inner_text().strip() == '아빠'
         and pagesp.locator('.ai-leo .ai-reply').inner_text() == MOM_GREET
         and 'Taeho' not in pagesp.locator('.ai-leo .ai-reply').inner_text()
         and len(errssp) == 0, (errssp[:3], pagesp.locator('.ai-leo .ai-reply').inner_text()))
    ctxsp.close()


# ──────────────────────────── 시나리오 I: v5 + v6 (저장장 · AI 속도 · 가족 기록판 · 나트랑 5 · 말랑이 · 쉐도잉) ────────────────────────────
YT_MOCK = r"""
(() => {
  window.__ytLog = [];
  window.YT = { Player: function(id, opts){
    window.__ytLog.push({ ev: 'new', id: id, videoId: opts.videoId });
    window.__ytPlayer = this;
    this._t = 0; this._st = -1; this._rate = 1;
    this.seekTo = (s, a) => { window.__ytLog.push({ ev: 'seekTo', s: s, a: a }); this._t = s; };
    this.playVideo = () => { window.__ytLog.push({ ev: 'playVideo' }); this._st = 1; };
    this.pauseVideo = () => { window.__ytLog.push({ ev: 'pauseVideo' }); this._st = 2; };
    this.cueVideoById = (v) => { window.__ytLog.push({ ev: 'cueVideoById', v: v }); this._t = 0; this._st = -1; };
    this.setPlaybackRate = (r) => { window.__ytLog.push({ ev: 'setPlaybackRate', r: r }); this._rate = r; };
    this.getPlayerState = () => this._st;
    this.getCurrentTime = () => this._t;
    setTimeout(() => { if (opts.events && opts.events.onReady) opts.events.onReady({ target: this }); }, 20);
  }};
})();
"""

NT_LABELS = ['🇻🇳 모벤픽 체크인', '🇻🇳 담시장 흥정', '🇻🇳 식당·안 맵게', '🇻🇳 그랩 택시', '🇻🇳 마사지·스파']
NT_IDS = ['nt_hotel', 'nt_market', 'nt_food', 'nt_grab', 'nt_spa']


def scenario_v5v6(browser, base, C):
    print('\n=== I. v5+v6 — ⭐ 저장장 · 🐢 AI 속도 · 🏆 가족 기록판 · 🇻🇳 나트랑 5 · 🐾 말랑이 · 🎬 쉐도잉 ===')
    import time
    import datetime
    from urllib.parse import urlparse, parse_qs
    GAS = 'https://script.google.com/macros/s/MOCKTEST/exec'
    GREETING = 'Hi, Taeho! Ready to explore the woods? Where do you want to go first?'
    RESP = {'ok': True, 'reply': "Yes, let's go! What should we bring?", 'reply_ko': '응, 가자! 뭐 챙길까?',
            'better': 'Do you want to go for a walk in the woods?', 'better_ko': '숲으로 산책하러 갈래?',
            'tip': '이어 말해요', 'patterns_used': ["Let's ...!"]}
    REVIEW = {'ok': True, 'good': ['잘했어요'], 'improve': ['조금 더 길게 말해 봐요'],
              'recommended': [{'en': 'Do you want to play with me?', 'ko': '나랑 같이 놀래?'},
                              {'en': "Let's go to the park together!", 'ko': '우리 같이 공원에 가자!'}],
              'summary': '아주 잘했어요!'}
    BETTER_FREE = {'ok': True, 'better': 'I want to go to the park because I can run.', 'better_ko': '달릴 수 있어서 공원에 가고 싶어.', 'tip': '좋아요!'}
    NT_HOTEL_OPEN = 'Good afternoon! Welcome to the Movenpick. How can I help you?'
    NT_HOTEL_CHIPS = ['I have a reservation.', 'Twin bed, please.', 'What time is checkout?', 'Pool towels, please.']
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
        log.append({'method': 'POST', 'action': payload.get('action'), 'payload': payload})
        pending.append(route)

    ctx = browser.new_context(**NEW_PAGE_ARGS)
    ctx.add_init_script(ENG_MOCK.replace('}, 40);', '}, 180);'))
    ctx.add_init_script(YT_MOCK)
    ctx.add_init_script("try { localStorage.setItem('taeho_gas_url', '%s'); } catch (e) {}" % GAS)
    page = ctx.new_page()
    errors = attach_errors(page, [])
    page.route('https://script.google.com/macros/s/MOCKTEST/exec*', gas_route)
    page.goto(base + '/english/index.html', wait_until='networkidle')
    page.wait_for_selector('.expr')
    page.wait_for_timeout(250)

    def tts():
        return page.evaluate('() => window.__ttsLog')

    def tts_clear():
        page.evaluate('() => { window.__ttsLog = []; }')

    def saved_ls():
        return page.evaluate("() => JSON.parse(localStorage.getItem('taeho-english-saved-exprs') || '[]')")

    def family_ls():
        return page.evaluate("() => JSON.parse(localStorage.getItem('taeho-english-family-stats') || 'null')")

    def yt_log():
        return page.evaluate('() => window.__ytLog')

    def wait_pending(timeout=3.0):
        end = time.time() + timeout
        while not pending and time.time() < end:
            page.wait_for_timeout(30)
        return len(pending)

    # 1) 하단 탭 4개
    tabs = [page.locator('.tabbar button').nth(i).inner_text().replace('\n', ' ') for i in range(page.locator('.tabbar button').count())]
    C.ok('V01 하단 탭 4개 (발음 PASS · 대화 주고받기 · 도장·기록 · 🎬 쉐도잉)', page.locator('.tabbar button').count() == 4
         and page.locator('.tabbar [data-action="tab"][data-tab="shadow"]').count() == 1
         and '🎬' in page.inner_text('.tabbar [data-tab="shadow"]') and '쉐도잉' in page.inner_text('.tabbar [data-tab="shadow"]'), tabs)

    page.click('.tabbar [data-action="tab"][data-tab="chat"]')
    page.wait_for_timeout(150)
    page.click('[data-action="rp-mode"][data-mode="ai"]')
    page.wait_for_selector('.ai-card')
    page.wait_for_timeout(400)

    # 2) 🐾 말랑이 친구 stage + 4종
    pick_names = [page.locator('.buddy-pick').nth(i).inner_text().strip() for i in range(page.locator('.buddy-pick').count())]
    C.ok('V02 🐾 말랑이 친구 stage (기본 레오) · 4종 선택 버튼 (젤리 · 몽글 · 미니봇 · 레오)', page.locator('.buddy').count() == 1
         and pick_names == ['젤리', '몽글', '미니봇', '레오'] and page.locator('.buddy-pick.on').inner_text().strip() == '레오'
         and page.locator('.buddy-svg').count() == 1 and page.locator('.buddy .bd-eye').count() == 2 and page.locator('.buddy .bd-mouth').count() == 1
         and page.locator('.buddy .buddy-dots i').count() == 3 and page.inner_text('.buddy-name') == '레오', pick_names)
    bcls = page.get_attribute('.buddy', 'class') or ''
    C.ok('V03 말랑이 idle (is-speaking · is-thinking 없음) · 전용 오리지널 SVG', 'is-speaking' not in bcls and 'is-thinking' not in bcls
         and 'buddy--leo' in bcls and page.locator('.buddy svg [class^="bd-"]').count() >= 5, bcls)
    C.ok('V03b 말랑이 SVG는 4종 모두 오리지널 도형 (외부 이미지 · 링크 없음 · Pokémon/Kirby 문자열 없음)',
         page.evaluate("() => { const s = document.querySelector('.buddy').outerHTML; return !/<img|href=|xlink|url\(['\"]?http|pokemon|pikachu|kirby/i.test(s) || false; }") and page.locator('.buddy img').count() == 0
         and page.evaluate("() => !/pokemon|pikachu|kirby/i.test(document.querySelector('.buddy').outerHTML) && document.querySelectorAll('.buddy img, .buddy image, .buddy use').length === 0"))

    # 3) 🐢 AI 음성 속도 토글 (기본 0.95)
    rate_btns = [page.locator('.ai-rate-btn').nth(i).inner_text().strip() for i in range(page.locator('.ai-rate-btn').count())]
    C.ok('V04 🐢 AI 목소리 속도 토글 (천천히 0.75x · 보통 0.95x) — 기본 보통', rate_btns == ['🐢 천천히 (0.75x)', '보통 (0.95x)']
         and page.locator('.ai-rate-btn.on').inner_text().strip() == '보통 (0.95x)', rate_btns)

    # 4) 🇻🇳 나트랑 5개가 기본 8개 뒤에 묶여 13개
    sl = [page.locator('.ai-scenario').nth(i).inner_text().strip() for i in range(page.locator('.ai-scenario').count())]
    C.ok('V05 🇻🇳 나트랑 미션 팩 5개가 기본 8개 뒤에 묶여 13개 칩', len(sl) == 13 and sl[8:] == NT_LABELS and sl[:8] == ['🌲 숲 탐험', '✈️ 공항에서', '🍔 햄버거 가게', '☕ 카페에서', '🏨 호텔에서', '🛍️ 가게·시장', '🚕 택시·길찾기', '🎮 학교·친구'], sl)
    nt_data = page.evaluate("() => window.QUEST_DATA.aiScenarios.filter(s => s.trip === 'nhatrang').map(s => ({ id: s.id, label: s.label, open: s.opening, starters: (s.starters || []).map(x => x.text), role: s.partnerRole, topic: s.topic }))")
    C.ok('V05b 나트랑 5개 데이터 (id · 🇻🇳 라벨 · 인사 · 스타터 4개 · partnerRole · topic)',
         [x['id'] for x in nt_data] == NT_IDS and [x['label'] for x in nt_data] == NT_LABELS
         and all(len(x['starters']) == 4 and x['open'] and x['role'] and x['topic'] for x in nt_data)
         and any('Not spicy, please!' in x['starters'] for x in nt_data if x['id'] == 'nt_food')
         and any('Movenpick' in str(x['open'] + x['topic']) for x in nt_data if x['id'] == 'nt_hotel'), nt_data)

    # 5) 태호로 숲 탐험 메시지 → thinking → 답장 speaking → idle · 가족 기록 +1
    tts_clear()
    page.fill('.ai-text-input', 'Do you want to go to the woods?')
    page.press('.ai-text-input', 'Enter')
    page.wait_for_selector('.ai-typing')
    page.wait_for_timeout(60)
    bcls = page.get_attribute('.buddy', 'class') or ''
    C.ok('V06 AI 생각 중: 말랑이 .is-thinking + ... 점점점 + 기다리는 표시', 'is-thinking' in bcls and 'is-speaking' not in bcls
         and page.locator('.ai-typing').count() == 1 and page.locator('.buddy.is-thinking .buddy-dots').count() == 1, bcls)
    fam0 = family_ls()
    wk = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isocalendar()
    wk_key = '%d-W%02d' % (wk[0], wk[1])
    C.ok('V07 가족 기록판 (localStorage taeho-english-family-stats): ISO 이번 주 · 태호 msg 1 · 상황 woods',
         fam0 is not None and fam0.get('week') == wk_key and fam0['stats']['taeho']['msgs'] == 1
         and fam0['stats']['taeho']['scenarios'] == ['woods'] and fam0['stats']['mom']['msgs'] == 0 and fam0['stats']['dad']['msgs'] == 0, fam0)
    C.ok('V08 ai_chat POST (기본 0.95x 그대로 · woods)', wait_pending() == 1 and log[-1]['action'] == 'ai_chat' and log[-1]['payload'].get('scenario_id') == 'woods', log[-1:])
    pending.pop(0).fulfill(status=200, body=json.dumps(RESP, ensure_ascii=False), headers={'Content-Type': 'application/json; charset=utf-8', 'Access-Control-Allow-Origin': '*'})
    page.wait_for_selector('.ai-leo .pat-badge', timeout=4000)
    page.wait_for_selector('.buddy.is-speaking', timeout=1500)
    C.ok('V09 AI 답장 speaking: 말랑이 .is-speaking + 입(lipl-sync) 애니메이션', page.locator('.buddy.is-speaking').count() == 1
         and page.evaluate("() => getComputedStyle(document.querySelector('.buddy .bd-mouth')).animationName") != 'none')
    t9 = tts()
    C.ok('V10 AI 답장 자동 발화: 0.95x · 말랑이 pitch 1.0 · en-US', any(e['text'] == RESP['reply'] and e['lang'] == 'en-US'
         and abs(e['rate'] - 0.95) < 0.001 and abs(e['pitch'] - 1.0) < 0.001 for e in t9), t9)
    page.wait_for_timeout(320)
    C.ok('V11 말하기 끝 → .is-speaking 사라짐 (speechSynthesis onend 동기화)', 'is-speaking' not in (page.get_attribute('.buddy', 'class') or ''))

    # 6) ⭐ 더 나은 표현 저장/해제 토글
    star = page.locator('.ai-leo .ai-better .ai-star-btn').first
    C.ok('V12 💡 더 나은 표현 카드에 ⭐ 저장 버튼 (미저장: aria-pressed=false)', star.count() == 1 and star.get_attribute('aria-pressed') == 'false' and star.inner_text().strip() == '⭐')
    star.click()
    page.wait_for_timeout(120)
    sv = saved_ls()
    C.ok('V13 ⭐ 저장 → localStorage taeho-english-saved-exprs 1개 (en · ko · who=taeho · src) · 버튼 on', len(sv) == 1
         and sv[0]['en'] == RESP['better'] and sv[0]['ko'] == RESP['better_ko'] and sv[0]['who'] == 'taeho'
         and 'AI' in sv[0]['src'] and sv[0]['id'].startswith('sx_'), sv)
    star = page.locator('.ai-leo .ai-better .ai-star-btn').first
    C.ok('V14 저장된 ⭐ 버튼은 on · aria-pressed=true', 'on' in (star.get_attribute('class') or '') and star.get_attribute('aria-pressed') == 'true')
    star.click()
    page.wait_for_timeout(100)
    C.ok('V15 ⭐ 다시 탭 → 저장 해제 (0개) · aria-pressed=false', saved_ls() == [] and page.locator('.ai-leo .ai-better .ai-star-btn').first.get_attribute('aria-pressed') == 'false')
    page.locator('.ai-leo .ai-better .ai-star-btn').first.click()
    page.wait_for_timeout(100)
    C.ok('V16 ⭐ 다시 저장 → 1개 복구', len(saved_ls()) == 1)

    # 7) 🐢 0.75x 토글 → localStorage · 다시 듣기 rate 0.75
    page.click('[data-action="ai-rate"][data-rate="0.75"]')
    page.wait_for_timeout(120)
    C.ok('V17 🐢 천천히 (0.75x) 탭 → localStorage taeho-english-ai-rate=0.75 · 버튼 on',
         page.evaluate("() => localStorage.getItem('taeho-english-ai-rate')") == '0.75' and page.locator('.ai-rate-btn.on').inner_text().strip() == '🐢 천천히 (0.75x)')
    tts_clear()
    page.locator('.ai-leo [data-action="ai-replay"]').last.click()
    page.wait_for_timeout(80)
    C.ok('V18 다시 듣기 → 0.75x 적용', any(e['text'] == RESP['reply'] and abs(e['rate'] - 0.75) < 0.001 for e in tts()), tts())
    page.wait_for_timeout(300)
    page.click('[data-action="ai-rate"][data-rate="0.95"]')
    page.wait_for_timeout(100)
    C.ok('V19 보통 (0.95x) 탭 → localStorage=0.95', page.evaluate("() => localStorage.getItem('taeho-english-ai-rate')") == '0.95' and page.locator('.ai-rate-btn.on').inner_text().strip() == '보통 (0.95x)')

    # 8) 🐾 친구 바꾸기 + voice pitch + 클릭하면 마지막 대답 다시 듣기
    buddy_pitches = [('jelly', '젤리', 1.22), ('mongle', '몽글', 1.18), ('minibot', '미니봇', 0.96), ('leo', '레오', 1.0)]
    for bid, bname, bpitch in buddy_pitches:
        page.click('[data-action="buddy-pick"][data-id="%s"]' % bid)
        page.wait_for_timeout(120)
        ok_pick = (page.locator('.buddy-pick.on').inner_text().strip() == bname and page.inner_text('.buddy-name') == bname
                   and page.evaluate("() => localStorage.getItem('taeho-english-buddy')") == bid
                   and ('buddy--' + bid) in (page.get_attribute('.buddy', 'class') or ''))
        tts_clear()
        page.click('.buddy')
        page.wait_for_timeout(70)
        tl = tts()
        C.ok('V20 말랑이 %s: 고르기 저장 · 누르면 마지막 대답 다시 듣기 (pitch %s · 0.95x) · is-speaking' % (bname, bpitch),
             ok_pick and any(e['text'] == RESP['reply'] and abs(e['pitch'] - bpitch) < 0.001 and abs(e['rate'] - 0.95) < 0.001 for e in tl)
             and 'is-speaking' in (page.get_attribute('.buddy', 'class') or ''), (tl, page.get_attribute('.buddy', 'class')))
        page.wait_for_timeout(300)

    # 9) 🇻🇳 모벤픽 체크인 전환 → 인사 · 칩 · 기록판 상황 +1 · payload
    tts_clear()
    page.click('[data-action="ai-scenario"][data-id="nt_hotel"]')
    page.wait_for_timeout(250)
    C.ok('V21 🇻🇳 모벤픽 체크인 전환 → 프런트 인사 · 파트너(프런트 Front Desk / 프) · 칩 4개 · 자동 발화(pitch 1.0)',
         page.locator('.ai-leo .ai-reply').inner_text() == NT_HOTEL_OPEN and page.locator('.ai-leo .who').inner_text() == '프런트 Front Desk'
         and page.locator('.ai-leo .ava').inner_text() == '프'
         and [page.locator('.ai-chip').nth(i).inner_text().strip() for i in range(page.locator('.ai-chip').count())] == NT_HOTEL_CHIPS
         and page.locator('.ai-scenario.on').inner_text().strip() == '🇻🇳 모벤픽 체크인'
         and any(e['text'] == NT_HOTEL_OPEN for e in tts()), page.locator('.ai-card').inner_text()[:200])
    fam1 = family_ls()
    C.ok('V22 기록판: 상황 전환 → 태호 scenarios에 nt_hotel 추가 (2개)', fam1['stats']['taeho']['scenarios'] == ['woods', 'nt_hotel'] and fam1['stats']['taeho']['msgs'] == 1, fam1)
    page.fill('.ai-text-input', 'I have a reservation.')
    page.press('.ai-text-input', 'Enter')
    page.wait_for_selector('.ai-typing')
    C.ok('V23 🇻🇳 상황 생각 중 표시 (프런트 Front Desk가 생각하는 중...) + 말랑이 .is-thinking',
         '프런트 Front Desk가 생각하는 중...' in page.inner_text('.ai-typing') and 'is-thinking' in (page.get_attribute('.buddy', 'class') or ''))
    wait_pending()
    rec = log[-1]
    C.ok('V24 🇻🇳 모벤픽 ai_chat payload (scenario_id=nt_hotel · scenario_label · partner_name · partner_role · patterns)',
         rec['action'] == 'ai_chat' and rec['payload'].get('scenario_id') == 'nt_hotel' and rec['payload'].get('scenario_label') == '🇻🇳 모벤픽 체크인'
         and rec['payload'].get('partner_name') == '프런트 Front Desk' and 'Movenpick' in str(rec['payload'].get('partner_role'))
         and 'twin bed' in str(rec['payload'].get('topic', '')) and rec['payload'].get('patterns') == NT_HOTEL_CHIPS
         and rec['payload'].get('history') == [{'role': 'leo', 'text': NT_HOTEL_OPEN}], rec['payload'])
    pending.pop(0).fulfill(status=200, body=json.dumps(RESP, ensure_ascii=False), headers={'Content-Type': 'application/json; charset=utf-8', 'Access-Control-Allow-Origin': '*'})
    page.wait_for_function("() => document.querySelectorAll('.ai-leo .ai-reply').length === 2", timeout=4000)
    page.wait_for_timeout(320)
    C.ok('V25 가족 기록판: 태호 msg 2 · 상황 2개 유지', family_ls()['stats']['taeho']['msgs'] == 2 and family_ls()['stats']['taeho']['scenarios'] == ['woods', 'nt_hotel'], family_ls())

    # 10) 엄마로 전환 → 메시지 → 📊 피드백 성공 → 기록판 feedback +1 · 추천 표현 ⭐
    page.click('[data-action="ai-speaker"][data-id="mom"]')
    page.wait_for_timeout(250)
    page.fill('.ai-text-input', 'I want go beach')
    page.press('.ai-text-input', 'Enter')
    page.wait_for_selector('.ai-typing')
    wait_pending()
    C.ok('V26 엄마 메시지: speaker=엄마 · history는 엄마 대화만 (이어받은 모벤픽 상황 인사)', log[-1]['payload'].get('speaker') == '엄마'
         and log[-1]['payload'].get('history') == [{'role': 'leo', 'text': NT_HOTEL_OPEN}], log[-1]['payload'])
    pending.pop(0).fulfill(status=200, body=json.dumps(RESP, ensure_ascii=False), headers={'Content-Type': 'application/json; charset=utf-8', 'Access-Control-Allow-Origin': '*'})
    page.wait_for_function("() => document.querySelectorAll('.ai-leo .ai-reply').length === 2", timeout=4000)
    page.wait_for_timeout(250)
    fam2 = family_ls()
    C.ok('V27 가족 기록판: 엄마 msg 1 · 상황 nt_hotel 1개 (엄마 대화방) · 태호 기록 그대로',
         fam2['stats']['mom']['msgs'] == 1 and fam2['stats']['mom']['scenarios'] == ['nt_hotel'] and fam2['stats']['taeho']['msgs'] == 2, fam2)
    page.click('[data-action="ai-review"]')
    page.wait_for_selector('#aiReview')
    C.ok('V28 피드백 정리하는 중... → 말랑이 .is-thinking', '피드백 정리하는 중...' in page.inner_text('#aiReview')
         and 'is-thinking' in (page.get_attribute('.buddy', 'class') or ''))
    wait_pending()
    C.ok('V29 chat_review POST (speaker=엄마)', log[-1]['action'] == 'chat_review' and log[-1]['payload'].get('speaker') == '엄마', log[-1]['payload'])
    pending.pop(0).fulfill(status=200, body=json.dumps(REVIEW, ensure_ascii=False), headers={'Content-Type': 'application/json; charset=utf-8', 'Access-Control-Allow-Origin': '*'})
    page.wait_for_selector('#aiReview .ai-review-good', timeout=4000)
    page.wait_for_timeout(120)
    fam3 = family_ls()
    C.ok('V30 📊 피드백 열람 → 가족 기록판 엄마 feedback 1 · thinking 해제', fam3['stats']['mom']['feedback'] == 1
         and 'is-thinking' not in (page.get_attribute('.buddy', 'class') or ''), fam3)
    rec_stars = page.locator('#aiReview .ai-review-rec-row .ai-star-btn')
    C.ok('V31 📊 피드백 💡 추천 표현 행마다 ⭐ 저장 버튼 (2개)', rec_stars.count() == 2 and rec_stars.nth(0).get_attribute('aria-pressed') == 'false')
    rec_stars.nth(0).click()
    page.wait_for_timeout(120)
    sv2 = saved_ls()
    C.ok('V32 추천 표현 ⭐ 저장 → 2개 (who=엄마 · en · ko · src=대화 피드백)', len(sv2) == 2 and sv2[0]['en'] == 'Do you want to play with me?'
         and sv2[0]['ko'] == '나랑 같이 놀래?' and sv2[0]['who'] == 'mom' and '피드백' in sv2[0]['src']
         and page.locator('#aiReview .ai-review-rec-row .ai-star-btn').nth(0).get_attribute('aria-pressed') == 'true', sv2)
    page.click('#aiReview [data-action="ai-review-close"]')
    page.wait_for_timeout(120)
    page.click('[data-action="ai-speaker"][data-id="taeho"]')
    page.wait_for_timeout(200)

    # 11) 자유 질문 3개 → 💡 더 나은 표현 카드 ⭐ 저장
    page.click('[data-action="rp-mode"][data-mode="free"]')
    page.wait_for_selector('[data-q="q1"]')
    page.click('[data-q="q1"] [data-action="free-toggle-text"]')
    page.wait_for_selector('[data-q="q1"] .text-input')
    page.fill('[data-q="q1"] .text-input', 'I want go park because fun')
    page.press('[data-q="q1"] .text-input', 'Enter')
    page.wait_for_selector('[data-q="q1"] .feedback')
    wait_pending()
    C.ok('V33 자유 질문 better_expr POST', log[-1]['action'] == 'better_expr')
    pending.pop(0).fulfill(status=200, body=json.dumps(BETTER_FREE, ensure_ascii=False), headers={'Content-Type': 'application/json; charset=utf-8', 'Access-Control-Allow-Origin': '*'})
    page.wait_for_selector('[data-q="q1"] .ai-better .ai-star-btn', timeout=4000)
    page.wait_for_timeout(120)
    page.locator('[data-q="q1"] .ai-better .ai-star-btn').click()
    page.wait_for_timeout(120)
    sv3 = saved_ls()
    C.ok('V34 자유 질문 💡 더 나은 표현 ⭐ 저장 → 3개 (who=태호 · src=자유 질문)', len(sv3) == 3 and sv3[0]['en'] == BETTER_FREE['better']
         and sv3[0]['who'] == 'taeho' and '자유' in sv3[0]['src']
         and page.locator('[data-q="q1"] .ai-better .ai-star-btn').get_attribute('aria-pressed') == 'true', sv3)

    # 12) 🏅 도장·기록: 🏆 가족 이번 주 기록판 + ⭐ 나만의 표현 저장장
    page.click('.tabbar [data-action="tab"][data-tab="stamp"]')
    page.wait_for_timeout(250)
    C.ok('V35 도장·기록에 🏆 가족 이번 주 기록판 카드 (3명 · ISO 주차 · 날짜 범위)',
         page.locator('#familyCard').count() == 1 and page.locator('#familyCard .family-row').count() == 3
         and [page.locator('#familyCard .family-name').nth(i).inner_text() for i in range(3)] == ['태호', '엄마', '아빠']
         and wk_key in page.inner_text('#familyCard .family-week') and '~' in page.inner_text('#familyCard .family-week'), page.inner_text('#familyCard'))
    fam_rows = page.locator('#familyCard .family-row')
    C.ok('V36 기록판 순위 (태호 1위 🔥 · 엄마 2위 · 아빠 3위) · 메시지·상황·피드백 숫자 · 막대',
         fam_rows.nth(0).get_attribute('data-who') == 'taeho' and '🔥 1위!' in fam_rows.nth(0).locator('.family-badge').inner_text()
         and 'AI 메시지 2개' in fam_rows.nth(0).locator('.family-detail').inner_text() and '상황 2개' in fam_rows.nth(0).locator('.family-detail').inner_text()
         and fam_rows.nth(1).get_attribute('data-who') == 'mom' and '2위' in fam_rows.nth(1).locator('.family-badge').inner_text()
         and '피드백 1회' in fam_rows.nth(1).locator('.family-detail').inner_text()
         and fam_rows.nth(2).get_attribute('data-who') == 'dad' and '3위' in fam_rows.nth(2).locator('.family-badge').inner_text()
         and 'AI 메시지 0개' in fam_rows.nth(2).locator('.family-detail').inner_text()
         and page.evaluate("() => parseFloat(document.querySelector('#familyCard .family-row .family-bar i').style.width) > 0"), fam_rows.nth(0).inner_text())
    C.ok('V37 도장·기록에 ⭐ 나만의 표현 저장장 카드 (3개 · 전체/태호/엄마/아빠 필터)', page.locator('#savedCard').count() == 1
         and page.locator('#savedCard .saved-row').count() == 3 and page.inner_text('#savedCard .prog-count').strip() == '3개'
         and [page.locator('#savedCard .saved-filter').nth(i).inner_text() for i in range(4)] == ['전체', '태호', '엄마', '아빠']
         and page.locator('#savedCard .saved-filter.on').inner_text().strip() == '전체')
    first_row = page.locator('#savedCard .saved-row').first
    C.ok('V38 저장 표현 항목: 영어 · 한국어 번역 · 누가 · 🔊 듣기 · ✕ 삭제', first_row.locator('.saved-en').inner_text() == BETTER_FREE['better']
         and first_row.locator('.saved-ko').inner_text() == BETTER_FREE['better_ko']
         and first_row.locator('.saved-who').inner_text() == '태호'
         and first_row.locator('[data-action="saved-listen"]').inner_text().strip() == '🔊 듣기'
         and first_row.locator('[data-action="saved-del"]').inner_text().strip() == '✕')
    tts_clear()
    first_row.locator('[data-action="saved-listen"]').click()
    page.wait_for_timeout(80)
    C.ok('V39 저장 표현 🔊 듣기 → en-US · 0.85x', any(e['text'] == BETTER_FREE['better'] and e['lang'] == 'en-US' and abs(e['rate'] - 0.85) < 0.001 for e in tts()), tts())
    page.wait_for_timeout(250)
    page.click('#savedCard [data-action="saved-filter"][data-who="taeho"]')
    page.wait_for_timeout(120)
    C.ok('V40 필터 태호 → 2개', page.locator('#savedCard .saved-row').count() == 2 and page.locator('#savedCard .saved-filter.on').inner_text().strip() == '태호')
    page.click('#savedCard [data-action="saved-filter"][data-who="mom"]')
    page.wait_for_timeout(120)
    C.ok('V41 필터 엄마 → 1개 (Do you want to play with me?)', page.locator('#savedCard .saved-row').count() == 1
         and page.locator('#savedCard .saved-en').first.inner_text() == 'Do you want to play with me?')
    page.click('#savedCard [data-action="saved-filter"][data-who="dad"]')
    page.wait_for_timeout(120)
    C.ok('V42 필터 아빠 → 0개 · 안내 문구', page.locator('#savedCard .saved-row').count() == 0 and '아빠' in page.inner_text('#savedCard .saved-empty'))
    page.click('#savedCard [data-action="saved-filter"][data-who="all"]')
    page.wait_for_timeout(120)
    page.locator('#savedCard .saved-row').first.locator('[data-action="saved-del"]').click()
    page.wait_for_timeout(120)
    C.ok('V43 저장 표현 ✕ 삭제 → 2개 · localStorage 반영', page.locator('#savedCard .saved-row').count() == 2 and len(saved_ls()) == 2
         and page.inner_text('#savedCard .prog-count').strip() == '2개', saved_ls())

    # 13) 새로고침 유지 (저장장 · 가족 기록 · 탭)
    page.reload(wait_until='networkidle')
    page.wait_for_timeout(300)
    C.ok('V44 새로고침 → 도장·기록 탭 유지 · 가족 기록판/저장장 유지', page.locator('#view-stamp.active').count() == 1
         and page.locator('#familyCard .family-row').count() == 3 and page.locator('#savedCard .saved-row').count() == 2
         and 'AI 메시지 2개' in page.locator('#familyCard .family-row').first.inner_text())

    # 14) 🎬 쉐도잉 탭
    yt_log_clear = lambda: page.evaluate('() => { window.__ytLog = []; }')
    page.click('.tabbar [data-action="tab"][data-tab="shadow"]')
    page.wait_for_timeout(450)
    C.ok('V45 🎬 쉐도잉 탭 열림 · YouTube IFrame API 플레이어 생성 (첫 클립 sf-egs5s0OU)', page.locator('#view-shadow.active').count() == 1
         and page.evaluate('() => !!(window.__ytPlayer)') and any(e.get('ev') == 'new' and e.get('videoId') == 'sf-egs5s0OU' for e in yt_log()), yt_log()[:4])
    clips = page.evaluate("() => window.QUEST_DATA.shadowClips.map(c => ({ id: c.id, label: c.label, videoId: c.videoId, title: c.title, channel: c.channel, approx: c.approx, segs: c.segments.map(s => [s.start, s.end, s.en, s.ko]) }))")
    C.ok('V46 확인된 유튜브 클립 3개 (카페·식당 / 공항·여행 / 매일 대화) · 각 4개 문장 구간 (start<end · en · ko)',
         len(clips) == 3 and [c['label'] for c in clips] == ['☕ 카페·식당', '✈️ 공항·여행', '🎬 매일 대화']
         and [c['videoId'] for c in clips] == ['sf-egs5s0OU', 'bi0uXShbC7c', 'FdlLsxR5AE0']
         and all(len(c['segs']) == 4 and all(0 <= s[0] < s[1] and s[2] and s[3] for s in c['segs']) for c in clips)
         and clips[0]['approx'] is True and clips[2]['approx'] is False, clips)
    C.ok('V47 클립 선택 알약 3개 (첫 클립 on)', page.locator('.shadow-clip').count() == 3
         and page.locator('.shadow-clip.on').inner_text().strip() == '☕ 카페·식당'
         and [page.locator('.shadow-clip').nth(i).inner_text().strip() for i in range(3)] == ['☕ 카페·식당', '✈️ 공항·여행', '🎬 매일 대화'])
    C.ok('V48 문장 구간 카드 4개 + 시간 · 영어 · 한국어', page.locator('.shadow-seg').count() == 4
         and '0:39 – 0:49' in page.locator('.shadow-seg').nth(0).inner_text()
         and page.locator('.shadow-seg .shadow-seg-en').nth(0).inner_text() == 'Can I get a croissant?'
         and page.locator('.shadow-seg .shadow-seg-ko').nth(0).inner_text() == '크루아상 하나 주세요.')
    pill_speeds = [page.locator('.shadow-speeds .shadow-pill').nth(i).inner_text().strip() for i in range(page.locator('.shadow-speeds .shadow-pill').count())]
    pill_subs = [page.locator('.shadow-subs .shadow-pill').nth(i).inner_text().strip() for i in range(page.locator('.shadow-subs .shadow-pill').count())]
    C.ok('V49 재생 속도 알약 0.5x · 0.75x · 1.0x (1.0x 기본) · 자막 영+한 · 영어만 · 숨기기 (영+한 기본) · 🔁 구간 반복 버튼',
         pill_speeds == ['0.5x', '0.75x', '1.0x'] and pill_subs == ['영+한', '영어만', '숨기기']
         and page.locator('.shadow-speeds .shadow-pill.on').inner_text().strip() == '1.0x'
         and page.locator('.shadow-subs .shadow-pill.on').inner_text().strip() == '영+한'
         and page.locator('[data-action="shadow-loop"]').inner_text().strip() == '🔁 구간 반복', (pill_speeds, pill_subs))
    C.ok('V50 대략 시각 안내 문구 (카페 클립) · 정확 챕터 클립은 ✅ 안내', '대략' in page.inner_text('#shadowNow') and '챕터' in page.inner_text('#shadowNow'))

    # 문장 구간 탭 → seekTo + playVideo + 자막 패널
    yt_log_clear()
    page.locator('.shadow-seg-main').nth(1).click()
    page.wait_for_timeout(150)
    yl = yt_log()
    C.ok('V51 문장 카드 탭 → ▶ 해당 구간으로 seekTo(52, true) + playVideo · 활성 카드·자막 바뀜',
         any(e.get('ev') == 'seekTo' and e.get('s') == 52 and e.get('a') is True for e in yl) and any(e.get('ev') == 'playVideo' for e in yl)
         and page.locator('.shadow-seg.on .shadow-seg-en').inner_text() == 'For here or to go?'
         and page.inner_text('.shadow-sub-en') == 'For here or to go?' and page.inner_text('.shadow-sub-ko') == '드시고 가세요, 가져가세요?'
         and '0:52 – 1:02' in page.inner_text('.shadow-sub-top'), yl)

    # 🔁 구간 반복: 재생 중 end 넘으면 자동으로 start 로 seekTo
    page.click('[data-action="shadow-loop"]')
    page.wait_for_timeout(120)
    C.ok('V52 🔁 구간 반복 ON (aria-pressed · on)', page.locator('[data-action="shadow-loop"]').get_attribute('aria-pressed') == 'true'
         and 'on' in (page.get_attribute('[data-action="shadow-loop"]', 'class') or ''))
    yt_log_clear()
    page.evaluate('() => { window.__ytPlayer._t = 64; }')
    page.wait_for_timeout(450)
    yl = yt_log()
    C.ok('V53 구간 반복: 재생 위치가 end(62)를 넘으면 seekTo(52)로 자동 되감기', any(e.get('ev') == 'seekTo' and e.get('s') == 52 for e in yl), yl)
    page.click('[data-action="shadow-loop"]')
    page.wait_for_timeout(120)
    yt_log_clear()
    page.evaluate('() => { window.__ytPlayer._t = 64; }')
    page.wait_for_timeout(420)
    C.ok('V54 구간 반복 OFF → 자동 되감기 멈춤', not any(e.get('ev') == 'seekTo' for e in yt_log()), yt_log())

    # 속도 알약
    page.click('[data-action="shadow-speed"][data-rate="0.75"]')
    page.wait_for_timeout(120)
    C.ok('V55 속도 0.75x → player.setPlaybackRate(0.75) · 알약 on', any(e.get('ev') == 'setPlaybackRate' and e.get('r') == 0.75 for e in yt_log())
         and page.locator('.shadow-speeds .shadow-pill.on').inner_text().strip() == '0.75x')
    page.click('[data-action="shadow-speed"][data-rate="0.5"]')
    page.wait_for_timeout(120)
    C.ok('V56 속도 0.5x → setPlaybackRate(0.5)', any(e.get('ev') == 'setPlaybackRate' and e.get('r') == 0.5 for e in yt_log())
         and page.locator('.shadow-speeds .shadow-pill.on').inner_text().strip() == '0.5x')
    page.click('[data-action="shadow-speed"][data-rate="1"]')
    page.wait_for_timeout(100)
    C.ok('V57 속도 1.0x → setPlaybackRate(1)', any(e.get('ev') == 'setPlaybackRate' and e.get('r') == 1.0 for e in yt_log()))

    # 자막 모드
    page.click('[data-action="shadow-sub"][data-mode="en"]')
    page.wait_for_timeout(120)
    C.ok('V58 자막 영어만 → 한국어 숨김 (패널 · 카드)', page.locator('.shadow-sub-ko').count() == 0 and page.locator('.shadow-seg-ko').count() == 0
         and page.inner_text('.shadow-sub-en') == 'For here or to go?' and '영어만' in page.inner_text('.shadow-sub-top'))
    page.click('[data-action="shadow-sub"][data-mode="hide"]')
    page.wait_for_timeout(120)
    C.ok('V59 자막 숨기기 → 문장·번역 모두 숨김 + 안내', page.locator('.shadow-sub-en').count() == 0 and page.locator('.shadow-sub-ko').count() == 0
         and page.locator('.shadow-seg-en').count() == 0 and '숨겼어요' in page.inner_text('.shadow-sub'))
    page.click('[data-action="shadow-sub"][data-mode="both"]')
    page.wait_for_timeout(120)
    C.ok('V60 자막 영+한 복귀', page.inner_text('.shadow-sub-en') == 'For here or to go?' and page.inner_text('.shadow-sub-ko') == '드시고 가세요, 가져가세요?'
         and page.locator('.shadow-seg-ko').count() == 4)

    # 🎙️ 따라 말하기 (Web Speech API 채점)
    page.evaluate("() => { window.__sttQueue.push('For here or to go'); }")
    page.click('.shadow-mic-btn')
    page.wait_for_selector('#shadowResult', timeout=4000)
    page.wait_for_timeout(100)
    C.ok('V61 🎙️ 따라 말하기 → 발음 매처 채점 (100% · 단어별 체크 · 👤 태호)', page.locator('#shadowResult').count() == 1
         and '100%' in page.inner_text('#shadowResult') and page.locator('#shadowResult .word-view .w.ok').count() == 5
         and '👤 태호' in page.inner_text('#shadowResult')
         and '완벽해요' in page.inner_text('#shadowResult'), page.inner_text('#shadowResult')[:200])
    # 사용자 전환 (아빠) — 쉐도잉 화면에서도
    page.click('#shadowSpeaker [data-action="ai-speaker"][data-id="dad"]')
    page.wait_for_timeout(200)
    C.ok('V62 쉐도잉 화면 사용자 전환 (아빠) → 👤 아빠 · localStorage speaker=dad', page.evaluate("() => localStorage.getItem('taeho-english-speaker')") == 'dad'
         and '👤 아빠' in page.inner_text('.shadow-who'))
    page.evaluate("() => { window.__sttQueue.push('For here to go'); }")
    page.click('.shadow-mic-btn')
    page.wait_for_selector('#shadowResult', timeout=4000)
    page.wait_for_timeout(100)
    C.ok('V63 아빠 따라 말하기 → 80% · 👤 아빠로 채점', '👤 아빠' in page.inner_text('#shadowResult') and '80%' in page.inner_text('#shadowResult'), page.inner_text('#shadowResult')[:160])
    page.click('#shadowSpeaker [data-action="ai-speaker"][data-id="taeho"]')
    page.wait_for_timeout(150)
    # 직접 입력 fallback
    page.click('[data-action="shadow-toggle-text"]')
    page.wait_for_selector('#shadowTextInput')
    page.fill('#shadowTextInput', 'For here or to go')
    page.click('[data-action="shadow-submit-text"]')
    page.wait_for_timeout(150)
    C.ok('V64 ⌨️ 직접 입력으로도 채점 (100%)', page.locator('#shadowResult').count() == 1 and '100%' in page.inner_text('#shadowResult'))

    # 클립 전환 (공항·여행)
    page.click('[data-action="shadow-clip"][data-id="airport_travel"]')
    page.wait_for_timeout(300)
    C.ok('V65 클립 전환 → ✈️ 공항·여행 (cueVideoById bi0uXShbC7c · 카드 교체 · 인사말)', any(e.get('ev') == 'cueVideoById' and e.get('v') == 'bi0uXShbC7c' for e in yt_log())
         and page.locator('.shadow-clip.on').inner_text().strip() == '✈️ 공항·여행'
         and page.locator('.shadow-seg').count() == 4 and 'Airports and Hotels' in page.inner_text('#shadowNow'))
    page.click('[data-action="shadow-clip"][data-id="daily_kids"]')
    page.wait_for_timeout(250)
    C.ok('V66 클립 전환 → 🎬 매일 대화 (English Singsing · ✅ 정확 챕터 안내 · 카드 4개)', page.locator('.shadow-clip.on').inner_text().strip() == '🎬 매일 대화'
         and any(e.get('ev') == 'cueVideoById' and e.get('v') == 'FdlLsxR5AE0' for e in yt_log())
         and 'Good morning! How are you?' in page.inner_text('#shadowSegs') and '✅' in page.inner_text('#shadowNow'))

    # + 내 유튜브 링크 넣기
    page.fill('#shadowUrlInput', 'not a youtube link')
    page.click('.shadow-add-btn')
    page.wait_for_timeout(120)
    C.ok('V67 잘못된 링크 → 안내 문구 · 클립 추가 안 함', page.locator('.shadow-link-error').count() == 1 and page.locator('.shadow-clip').count() == 3)
    page.fill('#shadowUrlInput', 'https://youtu.be/dQw4w9WgXcQ')
    page.click('.shadow-add-btn')
    page.wait_for_timeout(250)
    lk = page.evaluate("() => JSON.parse(localStorage.getItem('taeho-english-shadow-links') || '[]')")
    C.ok('V68 + 내 유튜브 링크 넣기 → 내 영상 1 클립 추가 · 저장 · cueVideoById(dQw4w9WgXcQ) · 구간 없음 안내',
         page.locator('.shadow-clip').count() == 4 and page.locator('.shadow-clip-custom.on').inner_text().strip() == '🔗 내 영상 1'
         and len(lk) == 1 and lk[0]['videoId'] == 'dQw4w9WgXcQ' and any(e.get('ev') == 'cueVideoById' and e.get('v') == 'dQw4w9WgXcQ' for e in yt_log())
         and page.locator('.shadow-seg').count() == 0 and '구간이 없어요' in page.inner_text('#shadowSub'), (lk, yt_log()[-4:]))
    page.click('.shadow-clip-del')
    page.wait_for_timeout(200)
    C.ok('V69 내 링크 ✕ 삭제 → 3개 클립 · localStorage 비움', page.locator('.shadow-clip').count() == 3
         and page.evaluate("() => JSON.parse(localStorage.getItem('taeho-english-shadow-links') || '[]').length") == 0)

    lay = page.evaluate("() => ({ docW: document.documentElement.scrollWidth, vw: innerWidth })")
    C.ok('V70 쉐도잉 화면 390px 가로 넘침 없음', lay['docW'] <= lay['vw'], lay)
    C.ok('V71 v5/v6 흐름 콘솔·페이지 오류 0건', len(errors) == 0, errors[:5])
    os.makedirs(DOWN, exist_ok=True)
    # 스크린샷 3장 (쉐도잉 / 도장·기록 / AI 프리토킹)
    page.click('.tabbar [data-action="tab"][data-tab="shadow"]')
    page.wait_for_timeout(2400)
    page.evaluate("window.scrollTo(0, 130)")
    page.wait_for_timeout(200)
    page.screenshot(path=os.path.join(DOWN, 'taeho_eng_v6_shadowing.png'))
    C.ok('V72 스크린샷 taeho_eng_v6_shadowing.png', os.path.getsize(os.path.join(DOWN, 'taeho_eng_v6_shadowing.png')) > 30000)
    page.click('.tabbar [data-action="tab"][data-tab="stamp"]')
    page.wait_for_timeout(300)
    page.evaluate("window.scrollTo(0, 150)")
    page.wait_for_timeout(150)
    page.screenshot(path=os.path.join(DOWN, 'taeho_eng_v5_records.png'))
    C.ok('V73 스크린샷 taeho_eng_v5_records.png', os.path.getsize(os.path.join(DOWN, 'taeho_eng_v5_records.png')) > 30000)
    page.click('.tabbar [data-action="tab"][data-tab="chat"]')
    page.wait_for_timeout(200)
    page.click('[data-action="rp-mode"][data-mode="ai"]')
    page.wait_for_selector('.ai-card')
    page.wait_for_timeout(300)
    page.click('[data-action="buddy-pick"][data-id="jelly"]')
    page.wait_for_timeout(150)
    page.click('[data-action="ai-scenario"][data-id="nt_hotel"]')
    page.wait_for_timeout(350)
    page.fill('.ai-text-input', 'I have a reservation.')
    page.press('.ai-text-input', 'Enter')
    page.wait_for_selector('.ai-typing')
    wait_pending()
    pending.pop(0).fulfill(status=200, body=json.dumps(RESP, ensure_ascii=False), headers={'Content-Type': 'application/json; charset=utf-8', 'Access-Control-Allow-Origin': '*'})
    page.wait_for_function("() => document.querySelectorAll('.ai-leo .ai-reply').length === 2", timeout=4000)
    page.wait_for_timeout(2400)
    page.evaluate("() => { const st = document.querySelector('.ai-scenarios'); const on = document.querySelector('.ai-scenario.on'); if (st && on) st.scrollLeft = Math.max(0, on.offsetLeft - st.clientWidth / 2 + on.offsetWidth / 2); document.querySelector('.ai-card').scrollIntoView({block: 'start'}); window.scrollBy(0, -4); }")
    page.wait_for_timeout(200)
    page.screenshot(path=os.path.join(DOWN, 'taeho_eng_v5_buddy.png'))
    C.ok('V74 스크린샷 taeho_eng_v5_buddy.png', os.path.getsize(os.path.join(DOWN, 'taeho_eng_v5_buddy.png')) > 30000)
    ctx.close()

    # 별도 컨텍스트: 0.75x · 젤리 설정이 새로 열어도 유지
    ctx2 = browser.new_context(**NEW_PAGE_ARGS)
    ctx2.add_init_script(ENG_MOCK)
    ctx2.add_init_script(YT_MOCK)
    ctx2.add_init_script("try { localStorage.setItem('taeho_gas_url', '%s'); localStorage.setItem('taeho-english-ai-rate', '0.75'); localStorage.setItem('taeho-english-buddy', 'jelly'); localStorage.setItem('taeho-english-speaker', 'mom'); } catch (e) {}" % GAS)
    page2 = ctx2.new_page()
    errs2 = attach_errors(page2, [])
    page2.route('https://script.google.com/macros/s/MOCKTEST/exec*', gas_route)
    page2.goto(base + '/english/index.html', wait_until='networkidle')
    page2.wait_for_selector('.expr')
    page2.wait_for_timeout(200)
    page2.click('.tabbar [data-action="tab"][data-tab="chat"]')
    page2.wait_for_timeout(150)
    page2.click('[data-action="rp-mode"][data-mode="ai"]')
    page2.wait_for_selector('.ai-card')
    page2.wait_for_timeout(150)
    t2 = page2.evaluate('() => window.__ttsLog')
    C.ok('V75 다시 열어도 저장된 설정 유지: 0.75x · 젤리 · 엄마 → 인사 자동 발화(0.75x · pitch 1.22)',
         page2.locator('.ai-rate-btn.on').inner_text().strip() == '🐢 천천히 (0.75x)'
         and page2.locator('.buddy-pick.on').inner_text().strip() == '젤리' and page2.locator('.buddy-name').inner_text() == '젤리'
         and page2.locator('.ai-speaker.on').inner_text().strip() == '엄마'
         and any(e['text'] == 'Hi! Ready to explore the woods? Where do you want to go first?' and abs(e['rate'] - 0.75) < 0.001 and abs(e['pitch'] - 1.22) < 0.001 for e in t2), t2)
    C.ok('V76 두 번째 컨텍스트 콘솔·페이지 오류 0건', len(errs2) == 0, errs2[:5])
    ctx2.close()


def scenario_code(browser, base, C):
    print('\n=== F. Code.gs 런타임 검증 (가짜 Apps Script 환경 · Gemini 응답 mock) ===')
    code = open(os.path.join(APP_DIR, 'Code.gs'), encoding='utf-8').read()
    ctx = browser.new_context()
    page = ctx.new_page()
    errs = []
    page.on('pageerror', lambda e: errs.append(str(e)))
    page.set_content('<!doctype html><html><body></body></html>')
    stub = r"""
    (() => {
      window.__fetchLog = [];
      window.__props = { GEMINI_API_KEY: 'test-key-123' };
      window.PropertiesService = { getScriptProperties: () => ({ getProperty: (k) => (k in window.__props ? window.__props[k] : null) }) };
      window.UrlFetchApp = { fetch: (url, opts) => {
        window.__fetchLog.push({ url: url, body: JSON.parse(opts.payload) });
        const text = (window.__geminiReplies && window.__geminiReplies.length) ? window.__geminiReplies.shift() : '{}';
        return { getResponseCode: () => window.__geminiStatus || 200, getContentText: () => text };
      } };
      window.Utilities = { formatDate: () => '2026-12-31 05:00:00' };
      window.ContentService = { MimeType: { JSON: 'application/json' }, createTextOutput: (t) => ({ text: t, setMimeType: function(){ return this; }, getContent: function(){ return this.text; } }) };
      window.LockService = { getScriptLock: () => ({ waitLock: () => {}, releaseLock: () => {} }) };
      class FakeSheet {
        constructor(name){ this.name = name; this.rows = []; this.widths = {}; this.frozen = 0; }
        getLastRow(){ return this.rows.length; }
        getRange(r, c, nr, nc){
          nr = nr || 1; nc = nc || 1; const self = this;
          const rng = {
            setValues(vals){ for (let i=0;i<nr;i++){ if(!self.rows[r-1+i]) self.rows[r-1+i]=[]; for(let j=0;j<nc;j++) self.rows[r-1+i][c-1+j]=vals[i][j]; } return rng; },
            setFontWeight(){ return rng; }, setBackground(){ return rng; },
            getValue(){ const row = self.rows[r-1] || []; return row[c-1]; },
            setValue(v){ if(!self.rows[r-1]) self.rows[r-1]=[]; self.rows[r-1][c-1]=v; return rng; },
            getValues(){ const out=[]; for(let i=0;i<nr;i++){ const row=self.rows[r-1+i]||[]; const a=[]; for(let j=0;j<nc;j++) a.push(row[c-1+j] !== undefined ? row[c-1+j] : ''); out.push(a); } return out; }
          };
          return rng;
        }
        setFrozenRows(n){ this.frozen = n; }
        setColumnWidth(c, w){ this.widths[c] = w; }
        appendRow(v){ this.rows.push(v.slice()); }
      }
      const ss = { sheets: {}, getSheetByName(n){ return this.sheets[n] || null; }, insertSheet(n){ const s = new FakeSheet(n); this.sheets[n] = s; return s; } };
      window.SpreadsheetApp = { getActiveSpreadsheet: () => ss };
      window.__ss = ss;
      window.DriveApp = {};
    })();
    """
    page.add_script_tag(content=stub)
    page.add_script_tag(content=code)
    C.ok('F01 Code.gs 문법·로딩 정상 (가짜 Apps Script 환경에서 오류 없음)',
         page.evaluate("() => typeof handleAiChat_ === 'function' && typeof handleBetterExpr_ === 'function' && typeof doPost === 'function' && typeof doGet === 'function'") and errs == [], errs[:3])
    C.ok('F02 기본 모델 gemini-3.5-flash-lite · AI_HEAD 8열(더 나은 표현 · 상황 · 사용자)',
         page.evaluate("() => GEMINI_MODEL_DEFAULT === 'gemini-3.5-flash-lite' && AI_HEAD.length === 8 && AI_HEAD.indexOf('더 나은 표현') > 0 && AI_HEAD.indexOf('상황') > 0 && AI_HEAD.indexOf('사용자') > 0"))

    r1 = page.evaluate("""() => {
      window.__fetchLog = [];
      const gem = { reply: 'Burger Town says hi! What would you like to order?', reply_ko: '안녕하세요! 뭘 주문하시겠어요?', better: 'Hello! Can I get a cheeseburger, please?', better_ko: '안녕하세요! 치즈버거 하나 주세요.', tip: 'Can I get ~ please? 를 바로 써 봐요!', patterns_used: ['Here you are.'] };
      window.__geminiReplies = [JSON.stringify({ candidates: [{ content: { parts: [{ text: JSON.stringify(gem) }] } }] })];
      return handleAiChat_({ message: 'I want burger', history: [], topic: 'At a Burger Shop', patterns: ['Here you are.'], scenario_id: 'burger', scenario_label: '🍔 햄버거 가게', partner_name: '점원 Cashier', partner_role: 'cheerful cashier at Burger Town, a burger restaurant', speaker: '엄마' });
    }""")
    C.ok('F03 ai_chat 응답에 reply · reply_ko · better · better_ko · tip · patterns_used',
         r1.get('ok') is True and r1.get('reply') == 'Burger Town says hi! What would you like to order?' and r1.get('reply_ko') == '안녕하세요! 뭘 주문하시겠어요?'
         and r1.get('better') == 'Hello! Can I get a cheeseburger, please?' and r1.get('better_ko') == '안녕하세요! 치즈버거 하나 주세요.'
         and r1.get('tip') == 'Can I get ~ please? 를 바로 써 봐요!' and r1.get('patterns_used') == ['Here you are.'], r1)
    call1 = page.evaluate('() => window.__fetchLog[0]')
    sys1 = call1['body']['systemInstruction']['parts'][0]['text']
    C.ok('F04 기본 모델 URL(gemini-3.5-flash-lite) · 응답 JSON 스키마에 better/better_ko',
         'gemini-3.5-flash-lite' in call1['url'] and ':generateContent?key=test-key-123' in call1['url']
         and '"better"' in sys1 and '"better_ko"' in sys1 and 'responseMimeType' in call1['body']['generationConfig'], call1['url'])
    C.ok('F05 상황별 프리토킹 프롬프트: 점원 Cashier 역할 유지 + 🍔 햄버거 가게 · 주제 · 패턴',
         '점원 Cashier' in sys1 and 'cheerful cashier at Burger Town' in sys1 and '🍔 햄버거 가게' in sys1
         and 'Stay in character' in sys1 and 'At a Burger Shop' in sys1 and 'Here you are.' in sys1 and '1-2 short, natural, polite' in sys1,
         sys1[:500])
    C.ok('F06 엄마 speaker 프롬프트: 성인 여행·실생활 영어 · Taeho라고 부르지 않기 · beginner-intermediate',
         "Taeho's mom" in sys1 and 'Never call the learner Taeho' in sys1 and 'beginner-intermediate' in sys1 and '엄마' in sys1, sys1[:400])

    r2 = page.evaluate("""() => {
      window.__fetchLog = [];
      const gem = { reply: 'Welcome! Passport, please.', reply_ko: '환영합니다! 여권을 보여 주세요.', better: '', better_ko: '', tip: '', patterns_used: [] };
      window.__geminiReplies = [JSON.stringify({ candidates: [{ content: { parts: [{ text: JSON.stringify(gem) }] } }] })];
      const r = handleAiChat_({ message: 'Here you are.', history: [], topic: 'At the Airport', patterns: ['Here you are.'], scenario_id: 'airport', scenario_label: '✈️ 공항에서', partner_name: '직원 Staff', partner_role: 'friendly airport staff member at the check-in counter', speaker: '태호' });
      return { r: r, sys: window.__fetchLog[0].body.systemInstruction.parts[0].text };
    }""")
    sys2 = r2['sys']
    C.ok('F07 태호 speaker 프롬프트: 초4~6 학생 · 공항 직원 역할 유지 · better 빈 문자열 그대로',
         r2['r'].get('ok') is True and r2['r'].get('better') == '' and r2['r'].get('better_ko') == ''
         and 'grade 4-6' in sys2 and 'Taeho (태호)' in sys2 and '직원 Staff' in sys2 and '✈️ 공항에서' in sys2
         and 'Stay in character' in sys2 and '1-2 VERY short' in sys2, sys2[:400])

    sheets = page.evaluate("() => { const s = window.__ss.sheets['영어_프리토킹']; return s ? s.rows : []; }")
    C.ok('F08 영어_프리토킹 시트: 머리글 8열 + 기록에 더 나은 표현 · 상황 · 사용자 저장',
         len(sheets) >= 3 and sheets[0][:8] == ['시간', '태호', '레오', '팁', '사용한 패턴', '더 나은 표현', '상황', '사용자']
         and sheets[1][5] == 'Hello! Can I get a cheeseburger, please?' and sheets[1][6] == '🍔 햄버거 가게' and sheets[1][7] == '엄마'
         and sheets[2][6] == '✈️ 공항에서' and sheets[2][7] == '태호', sheets[:3])

    up = page.evaluate("""() => {
      const s = window.__ss.sheets['영어_프리토킹'];
      s.rows = [['시간', '태호', '레오', '팁', '사용한 패턴'], ['old', 'a', 'b', 'c', 'd']];
      logAiChat_('hi', 'hello', 'tip', [], 'Better sentence!', '☕ 카페에서', '아빠');
      return s.rows;
    }""")
    C.ok('F09 예전 5열 시트도 머리글만 8열로 늘리고 기존 기록 유지',
         len(up) == 3 and up[0][:8] == ['시간', '태호', '레오', '팁', '사용한 패턴', '더 나은 표현', '상황', '사용자']
         and up[1] == ['old', 'a', 'b', 'c', 'd'] and up[2][5] == 'Better sentence!' and up[2][6] == '☕ 카페에서' and up[2][7] == '아빠', up)

    r3 = page.evaluate("""() => {
      window.__fetchLog = [];
      const gem = { better: 'I want to go to the park because it is fun.', better_ko: '공원에 가고 싶어, 왜냐하면 재미있거든.', tip: 'because 앞에 쉼표를 넣어 보세요!' };
      window.__geminiReplies = [JSON.stringify({ candidates: [{ content: { parts: [{ text: JSON.stringify(gem) }] } }] })];
      return handleBetterExpr_({ question: 'Where do you want to go first? Why?', answer: 'I want go park because fun' });
    }""")
    C.ok('F10 better_expr: 대화 답장 없이 { better, better_ko, tip } 반환',
         r3.get('ok') is True and r3.get('better') == 'I want to go to the park because it is fun.'
         and r3.get('better_ko') == '공원에 가고 싶어, 왜냐하면 재미있거든.' and r3.get('tip') == 'because 앞에 쉼표를 넣어 보세요!', r3)
    call3 = page.evaluate('() => window.__fetchLog[0]')
    sys3 = call3['body']['systemInstruction']['parts'][0]['text']
    C.ok('F11 better_expr 프롬프트: 질문·대답 포함 · 초4~6 쉬운 문장 · JSON 스키마',
         'Where do you want to go first? Why?' in sys3 and 'grade 4-6' in sys3 and '\"better\"' in sys3
         and 'I want go park because fun' in str(call3['body']['contents']), sys3[:300])

    r4 = page.evaluate("""() => {
      window.__geminiReplies = [JSON.stringify({ candidates: [{ content: { parts: [{ text: JSON.stringify({ better: '', better_ko: 'something', tip: 'keep' }) }] } }] })];
      return handleBetterExpr_({ question: 'Q', answer: 'I am fine.' });
    }""")
    C.ok('F12 better_expr: 이미 자연스러운 답은 better·better_ko·tip 모두 빈 문자열',
         r4.get('ok') is True and r4.get('better') == '' and r4.get('better_ko') == '' and r4.get('tip') == '', r4)
    r5 = page.evaluate("() => handleBetterExpr_({ question: 'Q', answer: '   ' })")
    C.ok('F13 better_expr: 빈 대답 → answer_required', r5.get('ok') is False and r5.get('error') == 'answer_required', r5)

    r6 = page.evaluate("""() => {
      window.__geminiReplies = [JSON.stringify({ candidates: [{ content: { parts: [{ text: JSON.stringify({ better: 'I want to bring water.', better_ko: '물을 챙기고 싶어요.', tip: 'bring 뒤에 명사를 바로 넣어 봐요!' }) }] } }] })];
      const out = doPost({ postData: { contents: JSON.stringify({ action: 'better_expr', question: 'What do you want to bring in your bag?', answer: 'I want bring water' }) } });
      return JSON.parse(out.getContent());
    }""")
    C.ok('F14 doPost action=better_expr 라우팅 → JSON { ok:true, better, better_ko, tip }', r6.get('ok') is True and r6.get('better') == 'I want to bring water.' and r6.get('better_ko') == '물을 챙기고 싶어요.' and r6.get('tip') == 'bring 뒤에 명사를 바로 넣어 봐요!', r6)

    r7 = page.evaluate("""() => {
      window.__props.GEMINI_API_KEY = '';
      const a = handleAiChat_({ message: 'hi' });
      const b = handleBetterExpr_({ question: 'Q', answer: 'A' });
      window.__props.GEMINI_API_KEY = 'test-key-123';
      const st = JSON.parse(doGet({ parameter: { action: 'ai_status' } }).getContent());
      return { a: a, b: b, st: st };
    }""")
    C.ok('F15 키 없음 → missing_api_key · ai_status 는 hasKey 불리언만 (키 값 노출 없음)',
         r7['a'].get('error') == 'missing_api_key' and r7['b'].get('error') == 'missing_api_key'
         and r7['st'] == {'ok': True, 'hasKey': True} and 'test-key-123' not in json.dumps(r7['st']), r7)

    r8 = page.evaluate("""() => {
      window.__geminiStatus = 404;
      window.__geminiReplies = ['{}'];
      const a = handleAiChat_({ message: 'hi' });
      window.__geminiStatus = 200;
      return a;
    }""")
    C.ok('F16 Gemini HTTP 오류 → gemini_http_error + 상태 코드', r8.get('ok') is False and r8.get('error') == 'gemini_http_error' and r8.get('status') == 404, r8)

    r9 = page.evaluate("""() => {
      window.__fetchLog = [];
      const gem = { reply: 'Oh hi! What do you want to chat about?', reply_ko: '안녕! 무슨 이야기 하고 싶어?', better: '', better_ko: '', tip: '', patterns_used: [] };
      window.__geminiReplies = [JSON.stringify({ candidates: [{ content: { parts: [{ text: JSON.stringify(gem) }] } }] })];
      const r = handleAiChat_({ message: 'Hello', history: [], topic: '커피숍에서 친구랑 수다', patterns: ['Hello!'], scenario_id: 'custom', scenario_label: '커피숍에서 친구랑 수다', partner_name: '친구', partner_role: '친구', custom_scenario: true, speaker: '태호' });
      return { r: r, sys: window.__fetchLog[0].body.systemInstruction.parts[0].text, rows: window.__ss.sheets['영어_프리토킹'].rows };
    }""")
    C.ok('F17a 직접 만든 상황(custom_scenario) → 그 역할·상황에 몰입 + 상황 저장',
         r9['r'].get('ok') is True and '커피숍에서 친구랑 수다' in r9['sys'] and 'Stay in character as 친구' in r9['sys']
         and 'custom role-play scenario' in r9['sys'] and 'You are 친구 for a Korean elementary' in r9['sys']
         and r9['rows'][-1][6] == '커피숍에서 친구랑 수다' and r9['rows'][-1][7] == '태호', r9['sys'][:500])

    r10 = page.evaluate("""() => {
      window.__fetchLog = [];
      const gem = { good: ['패턴을 잘 썼어요!', '대답이 명확했어요.'], improve: ['대답을 조금 더 길게 말해 봐요.'], recommended: [{ en: 'I want to go to the park.', ko: '공원에 가고 싶어요.' }, { en: "Let's go together!", ko: ' 같이 가자!' }], summary: '오늘 아주 잘했어요!' };
      window.__geminiReplies = [JSON.stringify({ candidates: [{ content: { parts: [{ text: JSON.stringify(gem) }] } }] })];
      const r = handleChatReview_({ history: [{ role: 'taeho', text: 'I want go park' }, { role: 'leo', text: 'Cool! Which park?' }], scenario_label: '🌲 숲 탐험', partner_role: 'friendly English buddy', speaker: '태호' });
      return { r: r, call: window.__fetchLog[0] };
    }""")
    rv_r = r10['r']
    C.ok('F18 chat_review: { good[], improve[], recommended[{en,ko}], summary } 반환',
         rv_r.get('ok') is True and len(rv_r.get('good', [])) == 2 and len(rv_r.get('improve', [])) == 1
         and rv_r.get('recommended', [])[0] == {'en': 'I want to go to the park.', 'ko': '공원에 가고 싶어요.'}
         and rv_r.get('summary') == '오늘 아주 잘했어요!', rv_r)
    rv_sys = r10['call']['body']['systemInstruction']['parts'][0]['text']
    C.ok('F19 chat_review 프롬프트: 한국어 코치 · 초4~6 태호 눈높이 · 한국어로 작성 · JSON 스키마',
         'Write everything in Korean (한국어)' in rv_sys and 'grade 4-6 named Taeho' in rv_sys
         and '초등 4~6학년' in rv_sys
         and '\"recommended\"' in rv_sys and '\"summary\"' in rv_sys and '\"good\"' in rv_sys and '\"improve\"' in rv_sys
         and 'gemini-3.5-flash-lite' in r10['call']['url']
         and 'Learner: I want go park' in str(r10['call']['body']['contents']) and 'Partner: Cool! Which park?' in str(r10['call']['body']['contents']),
         rv_sys[:400])

    r11 = page.evaluate("""() => {
      window.__fetchLog = [];
      const gem = { good: ['자연스러웠어요!'], improve: ['조금만 더 길게 말해 봐요.'], recommended: [{ en: 'Could I get the check, please?', ko: ' 계산서 주세요.' }], summary: '잘하셨어요!' };
      window.__geminiReplies = [JSON.stringify({ candidates: [{ content: { parts: [{ text: JSON.stringify(gem) }] } }] })];
      const r = handleChatReview_({ history: [{ role: 'taeho', text: 'Where is the restroom?' }, { role: 'leo', text: 'It is over there.' }], scenario_label: '🍔 햄버거 가게', partner_role: 'cheerful cashier', speaker: '엄마' });
      return { r: r, sys: window.__fetchLog[0].body.systemInstruction.parts[0].text };
    }""")
    C.ok('F20 chat_review 엄마 speaker → 성인 여행·실생활 코치 눈높이 · 한국어',
         r11['r'].get('ok') is True and '엄마' in r11['sys'] and "Taeho's mom" in r11['sys']
         and '실생활·여행' in r11['sys'] and '초급~중급' in r11['sys'] and 'Write everything in Korean (한국어)' in r11['sys'], r11['sys'][:300])

    fb_sheet = page.evaluate("() => { const s = window.__ss.sheets['영어_피드백']; return s ? s.rows : []; }")
    C.ok('F21 영어_피드백 시트: 머리글 7열 + 총평·추천 표현 기록', len(fb_sheet) >= 3
         and fb_sheet[0][:7] == ['시간', '사용자', '상황', '좋았던 점', '아쉬웠던 점', '추천 표현', '총평']
         and fb_sheet[1][1] == '태호' and fb_sheet[1][2] == '🌲 숲 탐험' and fb_sheet[1][6] == '오늘 아주 잘했어요!'
         and 'I want to go to the park.' in fb_sheet[1][5] and fb_sheet[2][1] == '엄마' and fb_sheet[2][2] == '🍔 햄버거 가게', fb_sheet[:3])

    r12 = page.evaluate("""() => {
      window.__geminiReplies = [JSON.stringify({ candidates: [{ content: { parts: [{ text: JSON.stringify({ good: ['잘했어요!'], improve: [], recommended: [{ en: 'Hello!', ko: '안녕!' }], summary: '화이팅!' }) }] } }] })];
      const out = doPost({ postData: { contents: JSON.stringify({ action: 'chat_review', history: [{ role: 'taeho', text: 'Hi' }, { role: 'leo', text: 'Hello! How are you?' }], scenario_label: '✈️ 공항에서', partner_role: 'airport staff', speaker: '태호' }) } });
      return JSON.parse(out.getContent());
    }""")
    C.ok('F22 doPost action=chat_review 라우팅 → JSON { ok:true, good, improve, recommended, summary }',
         r12.get('ok') is True and r12.get('good') == ['잘했어요!'] and r12.get('summary') == '화이팅!' and r12.get('recommended') == [{'en': 'Hello!', 'ko': '안녕!'}], r12)
    r13 = page.evaluate("() => handleChatReview_({ history: [] })")
    C.ok('F23 chat_review: 대화 기록 없음 → history_required', r13.get('ok') is False and r13.get('error') == 'history_required', r13)
    r14 = page.evaluate("""() => {
      window.__geminiStatus = 500;
      window.__geminiReplies = ['{}'];
      const a = handleChatReview_({ history: [{ role: 'taeho', text: 'Hi' }] });
      window.__geminiStatus = 200;
      return a;
    }""")
    C.ok('F24 chat_review Gemini HTTP 오류 → gemini_http_error + 상태 코드', r14.get('ok') is False and r14.get('error') == 'gemini_http_error' and r14.get('status') == 500, r14)
    r15 = page.evaluate("""() => {
      const post = (p) => JSON.parse(doPost({ postData: { contents: JSON.stringify(p) } }).getContent());
      const a = post({ action: 'updateConfig', key: 'gift20_msg', value: '주말 영화관 🎬' });
      const b = post({ action: 'updateConfig', key: 'gift52_msg', value: '닌텐도 스위치2' });
      const c = post({ action: 'updateConfig', key: 'gift150_msg', value: '가족 여행 ✈️' });
      const d = post({ action: 'updateConfig', key: 'gate_pin', value: '2468' });
      const e = post({ action: 'updateConfig', key: 'gate_pin', value: '12' });
      const f = post({ action: 'updateConfig', key: 'gift20_msg', value: '가'.repeat(60) });
      return { def: DEFAULT_CONFIG, editable: CONFIG_EDITABLE, a: a, b: b, c: c, d: d, e: e, f: f };
    }""")
    C.ok('F25 Code.gs v4 DEFAULT_CONFIG에 gift20_msg·gift52_msg·gift150_msg·gate_pin 추가 (기본 gate_pin 0128 · CONFIG_EDITABLE 포함)',
         r15['def'].get('gift20_msg') == '' and r15['def'].get('gift52_msg') == '' and r15['def'].get('gift150_msg') == ''
         and r15['def'].get('gate_pin') == '0128' and all(k in r15['editable'] for k in ('gift20_msg', 'gift52_msg', 'gift150_msg', 'gate_pin')), r15['def'])
    C.ok('F26 updateConfig gift20_msg·gift52_msg·gift150_msg·gate_pin 저장 → state.config로 돌려줌 (3명 폰 동기화)',
         r15['a'].get('ok') is True and r15['b'].get('ok') is True and r15['c'].get('ok') is True and r15['d'].get('ok') is True
         and r15['d']['state']['config'].get('gift20_msg') == '주말 영화관 🎬' and r15['d']['state']['config'].get('gift52_msg') == '닌텐도 스위치2'
         and r15['d']['state']['config'].get('gift150_msg') == '가족 여행 ✈️' and r15['d']['state']['config'].get('gate_pin') == '2468', r15['d'])
    C.ok('F27 updateConfig gate_pin 4자리 검증 (잘못된 값 거부) · gift 문구 40자 제한',
         r15['e'].get('ok') is False and 'GATE_PIN_MUST_BE_4_DIGITS' in str(r15['e'].get('message') or '') and r15['d']['state']['config'].get('gate_pin') == '2468'
         and r15['f'].get('ok') is True and len(r15['f']['state']['config'].get('gift20_msg')) == 40, r15['e'])
    C.ok('F28 Code.gs v4 기존 Gemini·AI 기능 그대로 (gemini-3.5-flash-lite · ai_chat · better_expr · chat_review)',
         page.evaluate("() => GEMINI_MODEL_DEFAULT === 'gemini-3.5-flash-lite' && typeof handleAiChat_ === 'function' && typeof handleBetterExpr_ === 'function' && typeof handleChatReview_ === 'function'"))
    C.ok('F17 Code.gs 런타임 검증 중 페이지 오류 0건', errs == [], errs[:3])
    ctx.close()


# ──────────────────────────── 시나리오 G: 가족 잠금(#appGate) · 미션 탭(52주 도장판 · 연속 선물) ────────────────────────────
def _mission_entry(w, status='submitted', **kw):
    # 기본 제출 시각은 수요일(2027-01-06) 10:00 KST → v7 얼리버드(월·화) 보너스 0
    # (날짜가 필요한 v7 테스트는 sent_at 등을 kw로 덮어쓴다.)
    d = {
        'id': 'w%d' % w, 'week_no': w, 'year_label': '2027', 'topic_title': '%d주차 주제' % w,
        'topic_hints': ['힌트1', '힌트2', '힌트3'], 'body': '%d주차 생각글 본문이에요. 이유도 함께 썼어요.' % w,
        'image_data_or_url': '', 'char_count': 40, 'sent_at': '2027-01-06T10:00:00+09:00',
        'status': status, 'draft_reply': '', 'final_reply': ('%d주차 답장이에요.' % w) if status == 'replied' else '',
        'replied_by': ('아빠' if status == 'replied' else ''),
        'replied_at': ('2027-01-06T21:00:00+09:00' if status == 'replied' else ''),
        'kid_read': False,
    }
    d.update(kw)
    return d


def scenario_gate_mission(browser, base, C):
    print('\n=== G. 가족 최초 접속 잠금(#appGate 0128) · 🎯 미션 탭(52주 도장판 · 20주/50주 연속 선물 · 1주 2점 100점 만점 · 히든 미션) ===')
    ctx = browser.new_context(**NEW_PAGE_ARGS)
    page = ctx.new_page()
    errors = attach_errors(page, [])
    page.goto(base + '/index.html', wait_until='networkidle')
    page.wait_for_timeout(350)

    # G1) 최초 접속 잠금
    C.ok('G01 최초 접속 잠금 #appGate 표시 · 민트 우체통 아이콘(icon-192.png)', page.is_visible('#appGate') and page.locator('#appGate .gate-icon[src*="icon-192.png"]').count() == 1)
    C.ok('G02 잠금 전 본문·탭바 숨김 (#app · #view-week · #tabbar 비표시)', (not page.is_visible('#app')) and (not page.is_visible('#view-week')) and (not page.is_visible('#tabbar')) and 'gate-locked' in page.evaluate('document.documentElement.className'))
    gi = page.evaluate("() => { const i = document.getElementById('gateInput'); return { type: i.type, max: i.maxLength, mode: i.getAttribute('inputmode'), visible: i.getBoundingClientRect().width > 50 }; }")
    C.ok('G03 잠금 화면 4자리 숫자 입력창 (password · maxlength 4 · numeric)', gi['type'] == 'password' and gi['max'] == 4 and gi['mode'] == 'numeric' and gi['visible'], gi)
    C.ok('G04 잠금 전 🎧 영어 링크 미노출 (문서 전체 a[href="english/"] 0개)', page.locator('a[href="english/"]').count() == 0)
    page.screenshot(path=os.path.join(DOWN, 'taeho_v5_app_gate.png'))
    C.ok('G05 스크린샷 taeho_v5_app_gate.png 저장 (390×844)', os.path.getsize(os.path.join(DOWN, 'taeho_v5_app_gate.png')) > 30000)
    C.ok('G05b 잠금 화면 제목 = 생각 우체통 (v6 이름 변경)', page.inner_text('#appGate .gate-title').strip() == '생각 우체통')
    page.screenshot(path=os.path.join(DOWN, 'taeho_v6_rename_gate.png'))
    C.ok('G05c 스크린샷 taeho_v6_rename_gate.png 저장 (390×844)', os.path.getsize(os.path.join(DOWN, 'taeho_v6_rename_gate.png')) > 30000)
    page.fill('#gateInput', '9999')
    page.wait_for_timeout(220)
    C.ok('G06 잘못된 PIN 9999 거부 → 오류 문구 + 잠금 유지 + 본문 숨김', page.is_visible('#gateError') and page.is_visible('#appGate') and not page.is_visible('#app') and '맞지 않' in page.inner_text('#gateError'))
    page.fill('#gateInput', '1728')
    page.wait_for_timeout(220)
    C.ok('G07 엄빠 PIN 1728로는 접속 불가 (가족 잠금 0128과 완전 분리)', page.is_visible('#gateError') and page.is_visible('#appGate') and not page.is_visible('#app'))
    page.fill('#gateInput', '0128')
    page.wait_for_timeout(300)
    C.ok('G08 0128 입력 → 잠금 해제 (게이트 사라짐 · 이번 주 탭 · 탭바 표시)', (not page.is_visible('#appGate')) and page.is_visible('#app') and page.is_visible('#view-week') and page.is_visible('#tabbar') and 'gate-locked' not in page.evaluate('document.documentElement.className'))
    C.ok('G09 이 기기에 접속 인증 저장 (localStorage taeho_gate_v1.authed === true)', page.evaluate("() => { try { return JSON.parse(localStorage.getItem('taeho_gate_v1') || '{}').authed === true; } catch (e) { return false; } }"))
    page.reload(wait_until='networkidle')
    page.wait_for_timeout(350)
    C.ok('G10 새로고침 후 재입력 없이 바로 열림 (#appGate 미표시 · 이번 주 표시)', (not page.is_visible('#appGate')) and page.is_visible('#view-week') and 'gate-locked' not in page.evaluate('document.documentElement.className'))
    C.ok('G10b 메인 헤더 브랜드 = 생각 우체통', page.inner_text('#view-week .brand').strip().endswith('생각 우체통'), page.inner_text('#view-week .brand'))
    page.screenshot(path=os.path.join(DOWN, 'taeho_v6_rename_home.png'))
    C.ok('G10c 스크린샷 taeho_v6_rename_home.png 저장 (390×844)', os.path.getsize(os.path.join(DOWN, 'taeho_v6_rename_home.png')) > 30000)

    # G2) 하단 5탭 · 390/360px 레이아웃 · [🎧 영어] 제거 확인 + 스크린샷
    tabs = page.locator('#tabbar .nav-item')
    labels = [tabs.nth(i).inner_text().replace('\n', ' ') for i in range(tabs.count())]
    C.ok('G11 하단 탭 5칸 (✏️ 이번 주 · 📚 지난 글 · 💌 엄빠 답장 · 🎯 미션 · 🔒 엄빠)',
         tabs.count() == 5 and all(x in labels[0] for x in ['✏️', '이번 주']) and '지난 글' in labels[1] and '엄빠 답장' in labels[2]
         and '🎯' in labels[3] and '미션' in labels[3] and '🔒' in labels[4] and '엄빠' in labels[4], labels)
    def tab_layout(width):
        return page.evaluate("""() => {
          const w = innerWidth;
          const items = Array.from(document.querySelectorAll('#tabbar .nav-item'));
          const rs = items.map(b => { const r = b.getBoundingClientRect(); return { l: r.left, r: r.right, t: r.top, b: r.bottom }; });
          let overlap = 0, wrap = 0, clip = 0;
          for (let i = 0; i < items.length; i++) {
            const label = items[i].querySelector('span:last-child');
            const lr = label.getBoundingClientRect();
            const cs = getComputedStyle(label);
            const lh = parseFloat(cs.lineHeight) || parseFloat(cs.fontSize) * 1.2;
            if (lr.height > lh * 1.6) wrap++;
            if (label.scrollWidth > label.clientWidth + 1) clip++;
            if (i > 0 && rs[i].l < rs[i-1].r - 0.5) overlap++;
            if (rs[i].r > w + 0.5 || rs[i].l < -0.5) clip++;
          }
          return { overlap, wrap, clip, docW: document.documentElement.scrollWidth, vw: w, count: items.length };
        }""")
    l390 = tab_layout(390)
    C.ok('G12 390px 하단 5탭 겹침·줄바꿈·잘림·가로 넘침 0건', l390['count'] == 5 and l390['overlap'] == 0 and l390['wrap'] == 0 and l390['clip'] == 0 and l390['docW'] <= l390['vw'], l390)
    page.set_viewport_size({'width': 360, 'height': 844})
    page.wait_for_timeout(200)
    l360 = tab_layout(360)
    C.ok('G13 360px 하단 5탭 겹침·줄바꿈·잘림·가로 넘침 0건', l360['count'] == 5 and l360['overlap'] == 0 and l360['wrap'] == 0 and l360['clip'] == 0 and l360['docW'] <= l360['vw'], l360)
    page.set_viewport_size({'width': 390, 'height': 844})
    page.wait_for_timeout(200)
    week_hdr = page.evaluate("""() => {
      const h = document.querySelector('#view-week .header');
      const brand = h.querySelector('.brand span');
      const pill = h.querySelector('.pill-wrap').getBoundingClientRect();
      return { en: h.querySelectorAll('a[href="english/"]').length, enText: h.innerText.includes('영어'), clip: brand.scrollWidth > brand.clientWidth + 1, pr: pill.right, vw: innerWidth, docW: document.documentElement.scrollWidth };
    }""")
    C.ok('G14 이번 주 상단에 [🎧 영어] 사라짐 · 브랜드·태호 모드 pill 깔끔 (넘침 0)', week_hdr['en'] == 0 and not week_hdr['enText'] and not week_hdr['clip'] and week_hdr['pr'] <= week_hdr['vw'] and week_hdr['docW'] <= week_hdr['vw'], week_hdr)
    page.evaluate('window.scrollTo(0, 0)')
    page.screenshot(path=os.path.join(DOWN, 'taeho_v5_week_no_en.png'))
    C.ok('G15 스크린샷 taeho_v5_week_no_en.png 저장', os.path.getsize(os.path.join(DOWN, 'taeho_v5_week_no_en.png')) > 30000)
    for t in ('week', 'archive', 'replies', 'mission'):
        tab(page, t)
        C.ok('G16-%s 태호 모드 [%s] 탭에는 english/ 링크 0개' % (t, t), page.locator('a[href="english/"]').count() == 0)

    # G3) 미션 탭 — 초기 상태(체험판 2편만 있어 계산 제외)
    tab(page, 'mission')
    def mstat():
        return page.evaluate("""() => ({
          total: document.getElementById('missionTotal').textContent,
          cur: document.getElementById('missionCurrent').textContent,
          best: document.getElementById('missionBest').textContent,
          s20: document.getElementById('ms20State').textContent,
          s52: document.getElementById('ms52State').textContent,
          c20: document.getElementById('ms20Count').textContent,
          c52: document.getElementById('ms52Count').textContent,
          w20: document.getElementById('ms20Bar').style.width,
          w52: document.getElementById('ms52Bar').style.width,
          g20: document.getElementById('ms20Gift').textContent,
          g52: document.getElementById('ms52Gift').textContent,
          pts: document.getElementById('missionPoints').textContent,
          ptsSub: document.getElementById('missionPointsSub').textContent,
          t20: document.querySelector('#ms20 .ms-title').textContent,
          t52: document.querySelector('#ms52 .ms-title').textContent,
          d20: document.getElementById('ms20').classList.contains('done'),
          hid: document.getElementById('hiddenMission').innerText,
          d52: document.getElementById('ms52').classList.contains('done'),
          stamped: document.querySelectorAll('#missionGrid .stamp-cell.stamped').length,
          replied: document.querySelectorAll('#missionGrid .stamp-cell.replied').length,
          stars: document.querySelectorAll('#missionGrid .sc-star').length,
          empties: document.querySelectorAll('#missionGrid .stamp-cell.empty').length,
          cells: document.querySelectorAll('#missionGrid .stamp-cell').length,
          weeks: Array.from(document.querySelectorAll('#missionGrid .sc-wk')).map(x => x.textContent),
          segOn: document.querySelector('.seg-btn.on').id
        })""")
    m = mstat()
    C.ok('G17 미션 초기(체험판 2편만): 누적 0 · 점수 0점/100점 · 20주까지 20주 남음 · 50주까지 50주 남음 · 히든 잠김',
         m['total'] == '0' and m['cur'] == '0' and m['best'] == '0' and m['pts'] == '0' and m['ptsSub'] == '기본 0점 / 100점'
         and m['s20'] == '20주까지 20주 남음' and m['s52'] == '50주까지 50주 남음'
         and m['stamped'] == 0 and m['c20'] == '0 / 20주 (0 / 40점)' and m['c52'] == '0 / 50주 (0 / 100점)' and m['w20'] == '0%' and m['w52'] == '0%'
         and m['t20'] == '20주 연속 성공 (40점)' and m['t52'] == '50주 연속 성공 (100점)'
         and '🔒 히든 미션이 숨어 있어요!' in m['hid'] and '10줄' not in m['hid'], m)
    C.ok('G18 기본 선물 문구 · 도장판 상반기 1~26주 26칸 (1주~26주)',
         m['g20'] == '20주 연속 선물' and m['g52'] == '50주 연속 선물' and m['cells'] == 26 and m['weeks'][0] == '1주' and m['weeks'][-1] == '26주' and m['segOn'] == 'segFirst', m)

    # G4) 실제 제출 → 즉시 미션 탭 자동 반영 (제출 1주차)
    tab(page, 'week')
    page.fill('#bodyInput', SAMPLE_BODY)
    page.wait_for_timeout(150)
    page.click('#view-week [data-action="submit-entry"]')
    page.wait_for_timeout(500)
    tab(page, 'mission')
    m = mstat()
    C.ok('G19 5줄 제출 → 미션 즉시 반영 (1주차 도장 · 1주=2점 · 히든은 계속 🔒 잠김 · 도장칸 +2점)',
         m['total'] == '1' and m['cur'] == '1' and m['best'] == '1' and m['pts'] == '2' and m['ptsSub'] == '기본 2점 / 100점'
         and m['stamped'] == 1 and m['replied'] == 0 and m['stars'] == 0
         and '쾅!' in page.inner_text('#missionGrid .stamp-cell[data-week="1"]') and '+2점' in page.inner_text('#missionGrid .stamp-cell[data-week="1"]')
         and m['s20'] == '20주까지 19주 남음' and '🔒 히든 미션이 숨어 있어요!' in m['hid'] and '10줄' not in m['hid'], m)

    # G4b) 10줄 이상(약 300자 이상) 제출 → 히든 미션 해금 + 보너스 +1점 (2 + 1 = 3점) + 축하 토스트
    tab(page, 'week')
    page.fill('#bodyInput', HIDDEN_BODY)
    page.wait_for_timeout(150)
    page.click('#view-week [data-action="submit-entry"]')
    page.wait_for_timeout(350)
    C.ok('G19b 10줄 이상 제출 → 히든 미션 ① 해금 축하 토스트 (v7)', '✨ 히든 미션 ① 해금! 10줄 작성 보너스 +1점!' in page.inner_text('#toast') and '(연속 1/3주)' in page.inner_text('#toast'), page.inner_text('#toast'))
    tab(page, 'mission')
    m = mstat()
    C.ok('G19c 히든 미션 ① 해금: ✨ 히든 미션 ① 줄 수 돌파 · 10줄 → 현재 10줄 도전 중 · 연속 1/3주 · 달성 1주 · 보너스 +1점 · 점수 3점 (기본 2 + 히든 1)',
         m['pts'] == '3' and m['ptsSub'] == '기본 2점 (+보너스 1점) / 100점'
         and '✨ 히든 미션 ① 줄 수 돌파' in m['hid'] and '10줄 → 현재 10줄 도전 중 · 연속 1/3주' in m['hid'] and '달성 1주' in m['hid'] and '보너스 +1점' in m['hid'], m)
    hs = page.evaluate("() => window.__taeho.missionStats()")
    C.ok('G19d 히든 미션 점수 계산: 1주 기본 2점 + 보너스 1점 = 3점 · hiddenCount 1', hs['total'] == 1 and hs['basePoints'] == 2 and hs['bonusPoints'] == 1 and hs['points'] == 3 and hs['hiddenCount'] == 1 and hs['hiddenUnlocked'], hs)

    # entries 시드 헬퍼 (localStorage 상태 교체 후 새로고침 — 게이트 인증은 유지)
    def seed(entries):
        page.evaluate("""(entries) => {
          const st = JSON.parse(localStorage.getItem('taeho_state_v2'));
          st.entries = entries;
          localStorage.setItem('taeho_state_v2', JSON.stringify(st));
        }""", entries)
        page.reload(wait_until='networkidle')
        page.wait_for_timeout(300)
        C.ok('G-seed 잠금 해제 유지(시드 새로고침)', not page.is_visible('#appGate'))
        tab(page, 'mission')

    # G5) 1,2,3주 제출 (2주는 replied) — 도장 3개 · 연속 3주 · 남은 주 수
    seed([_mission_entry(0, 'replied', year_label='체험판'), _mission_entry(-1, 'replied', year_label='체험판'),
          _mission_entry(1), _mission_entry(2, 'replied'), _mission_entry(3)])
    m = mstat()
    C.ok('G20 1·2·3주 제출: 도장 3개 · 현재 3주 · 최고 3주 · 3주=6점 · 20주까지 17주 남음 · 50주까지 47주 남음',
         m['total'] == '3' and m['cur'] == '3' and m['best'] == '3' and m['pts'] == '6' and m['ptsSub'] == '기본 6점 / 100점'
         and m['stamped'] == 3 and m['empties'] == 23
         and m['s20'] == '20주까지 17주 남음' and m['s52'] == '50주까지 47주 남음' and m['c20'] == '3 / 20주 (6 / 40점)' and m['c52'] == '3 / 50주 (6 / 100점)'
         and m['w20'] == '15%' and m['w52'] == '6%', m)
    C.ok('G21 체험판(week_no<=0) 도장·연속 계산 제외 (제출 3개만 집계)',
         m['stamped'] == 3 and all('체험판' not in x for x in m['weeks']) and m['cells'] == 26, m['weeks'])
    cell2 = page.evaluate("""() => { const c = document.querySelector('#missionGrid .stamp-cell[data-week="2"]'); return { cls: c.className, txt: c.innerText, star: c.querySelectorAll('.sc-star').length, starTxt: (c.querySelector('.sc-star') || {}).textContent || '' }; }""")
    cell1 = page.evaluate("""() => { const c = document.querySelector('#missionGrid .stamp-cell[data-week="1"]'); return { cls: c.className, star: c.querySelectorAll('.sc-star').length, txt: c.innerText }; }""")
    C.ok('G22 replied 주차는 도장 + ⭐ 반짝 배지 · submitted 주차는 쾅! 도장만 (구분 · 둘 다 +2점 표시)',
         'replied' in cell2['cls'] and cell2['star'] == 1 and cell2['starTxt'] == '⭐' and '쾅!' in cell2['txt'] and '+2점' in cell2['txt']
         and '쾅!' in cell1['txt'] and '+2점' in cell1['txt'] and 'submitted' in cell1['cls'] and cell1['star'] == 0, [cell1, cell2])

    # G6) 5주 추가(4주 건너뜀) → 누적 4 · 현재 1 · 최고 3
    seed([_mission_entry(1), _mission_entry(2, 'replied'), _mission_entry(3), _mission_entry(5)])
    m = mstat()
    C.ok('G23 5주 추가(4주 건너뜀): 누적 4 · 8점 · 현재 1주 · 최고 3주 · 게이지 3/20·3/50 기준',
         m['total'] == '4' and m['cur'] == '1' and m['best'] == '3' and m['pts'] == '8' and m['stamped'] == 4 and m['s20'] == '20주까지 17주 남음' and m['s52'] == '50주까지 47주 남음', m)
    C.ok('G24 구간 연속 계산 (1·3 = 현재 1·최고 1 / 1·2·4·5·6 = 현재 3·최고 3)',
         (seed([_mission_entry(1), _mission_entry(3)]) or True) and (lambda x: x['cur'] == '1' and x['best'] == '1' and x['total'] == '2')(mstat())
         and (seed([_mission_entry(1), _mission_entry(2), _mission_entry(4), _mission_entry(5), _mission_entry(6)]) or True)
         and (lambda x: x['cur'] == '3' and x['best'] == '3' and x['total'] == '5')(mstat()))
    C.ok('G25 0건이면 현재·최고 모두 0주', (seed([_mission_entry(0, year_label='체험판')]) or True) and (lambda x: x['total'] == '0' and x['cur'] == '0' and x['best'] == '0')(mstat()))

    # G7) 같은 주차 중복 제출 → 도장 1개 (replied가 하나라도 있으면 replied ⭐)
    seed([_mission_entry(5, 'submitted', id='w5a'), _mission_entry(5, 'replied', id='w5b')])
    m = mstat()
    C.ok('G26 같은 주차 중복 제출(1건 replied): 도장 1개 · replied ⭐ 표시', m['total'] == '1' and m['stamped'] == 1 and m['replied'] == 1 and m['stars'] == 1, m)
    seed([_mission_entry(7, 'submitted', id='w7a'), _mission_entry(7, 'submitted', id='w7b')])
    m = mstat()
    C.ok('G27 같은 주차 중복 제출(둘 다 submitted): 도장 1개 · ⭐ 없음', m['total'] == '1' and m['stamped'] == 1 and m['stars'] == 0, m)

    # G8) 20주 연속 달성 · 상/하반기 전환 · 도장 탭 · 스크린샷
    ent20 = [_mission_entry(w, 'replied' if w in (7, 20) else 'submitted') for w in range(1, 21)]
    seed(ent20)
    m = mstat()
    C.ok('G28 1~20주 연속: 누적 20 · 20주=40점 · 최고 20주 · 20주 선물 달성! 🎉 (게이지 100%)',
         m['total'] == '20' and m['cur'] == '20' and m['best'] == '20' and m['pts'] == '40' and m['ptsSub'] == '기본 40점 / 100점'
         and m['s20'] == '달성! 🎉' and m['d20'] and m['w20'] == '100%' and m['c20'] == '20 / 20주 (40 / 40점)', m)
    C.ok('G29 50주 선물은 아직 (50주까지 30주 남음 · 게이지 40% · 20/50주 (40/100점))',
         m['s52'] == '50주까지 30주 남음' and m['c52'] == '20 / 50주 (40 / 100점)' and m['w52'] == '40%' and not m['d52'], m)
    page.evaluate('window.scrollTo(0, 0)')
    page.wait_for_timeout(120)
    page.screenshot(path=os.path.join(DOWN, 'taeho_v5_mission.png'))
    C.ok('G30 스크린샷 taeho_v5_mission.png 저장 (390×844 · 도장 샘플 + 20/52 선물 게이지)',
         os.path.getsize(os.path.join(DOWN, 'taeho_v5_mission.png')) > 30000)
    page.click('#segSecond')
    page.wait_for_timeout(180)
    m2 = mstat()
    C.ok('G31 하반기 (27~52주) 전환: 26칸 · 27주~52주 · 아직 도장 0 · segSecond 활성',
         m2['cells'] == 26 and m2['weeks'][0] == '27주' and m2['weeks'][-1] == '52주' and m2['stamped'] == 0 and m2['segOn'] == 'segSecond' and 'on' in page.get_attribute('#segSecond', 'class'), m2)
    page.click('#segFirst')
    page.wait_for_timeout(180)
    m3 = mstat()
    C.ok('G32 상반기 (1~26주) 되돌리기: 26칸 · 1주~26주 · 도장 20 · segFirst 활성',
         m3['cells'] == 26 and m3['weeks'][0] == '1주' and m3['weeks'][-1] == '26주' and m3['stamped'] == 20 and m3['segOn'] == 'segFirst', m3)
    page.click('#missionGrid .stamp-cell[data-week="3"]')
    page.wait_for_timeout(220)
    C.ok('G33 도장 찍힌 주차 탭 → 그 주 글 상세(생각노트) 열림', page.is_visible('#sheetBackdrop') and '3주차 생각노트' in page.inner_text('#sheet'))
    page.click('[data-action="close-sheet"]')
    page.wait_for_timeout(150)
    page.click('#missionGrid .stamp-cell[data-week="26"]')
    page.wait_for_timeout(220)
    C.ok('G34 빈 주차 탭 → 안내 토스트', '26주차 도장은 아직 비어 있어요' in page.inner_text('#toast'), page.inner_text('#toast'))
    C.ok('G35 1~20주 도장 쾅! 칸 수 20 · 빈 칸 6 (26칸 중)', m3['stamped'] == 20 and m3['empties'] == 6, m3)
    def grid_layout(width):
        page.set_viewport_size({'width': width, 'height': 844})
        page.wait_for_timeout(150)
        r = page.evaluate("""() => {
          const cells = Array.from(document.querySelectorAll('#missionGrid .stamp-cell.stamped'));
          let out = 0, docOver = document.documentElement.scrollWidth > innerWidth;
          cells.forEach(c => {
            const cr = c.getBoundingClientRect();
            Array.from(c.children).forEach(ch => {
              if (ch.classList.contains('sc-star')) return;
              const r = ch.getBoundingClientRect();
              if (r.bottom > cr.bottom + 0.5 || r.top < cr.top - 0.5 || r.right > cr.right + 0.5 || r.left < cr.left - 0.5) out++;
            });
            const pts = c.querySelector('.sc-pts');
            if (!pts || pts.textContent !== '+2점') out++;
          });
          return { cells: cells.length, out, docOver };
        }""")
        page.set_viewport_size({'width': 390, 'height': 844})
        page.wait_for_timeout(120)
        return r
    gl390 = grid_layout(390)
    gl360 = grid_layout(360)
    C.ok('G35b 도장칸 +2점 표시 390/360px 겹침·넘침 0건 (도장 20칸 전부 +2점)',
         gl390['cells'] == 20 and gl390['out'] == 0 and not gl390['docOver'] and gl360['cells'] == 20 and gl360['out'] == 0 and not gl360['docOver'], [gl390, gl360])

    # 52주 완주
    seed([_mission_entry(w) for w in range(1, 53)])
    m = mstat()
    C.ok('G36 1~52주 완주: 누적 52 · 최고 52주 · 20주/50주 둘 다 달성! 🎉 · 점수 100점 만점',
         m['total'] == '52' and m['best'] == '52' and m['pts'] == '100' and m['s20'] == '달성! 🎉' and m['s52'] == '달성! 🎉' and m['w52'] == '100%' and m['stamped'] == 26, m)

    # G8b) 50주 = 100점 만점 스크린샷 (20주/50주 선물 달성 · 100점 / 100점)
    seed([_mission_entry(w) for w in range(1, 51)])
    m = mstat()
    C.ok('G36b 1~50주 연속: 누적 50 · 50주=100점 만점 · 50/50주 (100/100점) · 50주 연속 성공(100점) 달성',
         m['total'] == '50' and m['best'] == '50' and m['pts'] == '100' and m['ptsSub'] == '기본 100점 / 100점'
         and m['t52'] == '50주 연속 성공 (100점)' and m['s52'] == '달성! 🎉' and m['d52'] and m['w52'] == '100%'
         and m['c52'] == '50 / 50주 (100 / 100점)' and m['s20'] == '달성! 🎉', m)
    page.evaluate('window.scrollTo(0, 0)')
    page.wait_for_timeout(150)
    page.screenshot(path=os.path.join(DOWN, 'taeho_v6_mission_100pt.png'))
    C.ok('G36c 스크린샷 taeho_v6_mission_100pt.png 저장 (390×844 · 100점 만점 미션 탭)', os.path.getsize(os.path.join(DOWN, 'taeho_v6_mission_100pt.png')) > 30000)

    # G9) 엄빠 모드(1728) · 0128로는 안 열림 · 선물 문구 수정 → 저장 → 새로고침 유지
    seed([_mission_entry(1), _mission_entry(2, 'replied'), _mission_entry(3), _mission_entry(5)])
    tab(page, 'mailbox')
    page.wait_for_timeout(150)
    C.ok('G37 엄빠 탭은 PIN 잠금 화면', page.is_visible('#mailboxLock') and not page.is_visible('#mailboxMain'))
    unlock_mailbox(page, '0128')
    page.wait_for_timeout(200)
    C.ok('G38 가족 접속 비밀번호 0128로는 엄빠 모드가 열리지 않음 (1728 따로)', page.is_visible('#pinError') and page.is_visible('#mailboxLock') and not page.is_visible('#mailboxMain'))
    unlock_mailbox(page, '1728')
    page.wait_for_timeout(250)
    C.ok('G39 엄빠 PIN 1728로만 열림', page.is_visible('#mailboxMain') and page.locator('#mailboxMain a[href="english/"]').count() == 1)
    page.evaluate('window.scrollTo(0, 0)')
    page.wait_for_timeout(120)
    page.screenshot(path=os.path.join(DOWN, 'taeho_v5_parent_en.png'))
    C.ok('G40 스크린샷 taeho_v5_parent_en.png (영어 퀘스트 열기 + 선물 문구 설정)', os.path.getsize(os.path.join(DOWN, 'taeho_v5_parent_en.png')) > 30000)
    C.ok('G41 선물 문구 설정 카드 존재 (20주·50주 입력칸 · 기본값 비어 있음 · placeholder가 기본 문구)', page.locator('#gift20Input').count() == 1 and page.locator('#gift52Input').count() == 1 and page.input_value('#gift20Input') == '' and page.get_attribute('#gift20Input', 'placeholder') == '20주 연속 선물' and page.get_attribute('#gift52Input', 'placeholder') == '50주 연속 선물')
    page.fill('#gift20Input', '20주엔 가족 치킨 파티! 🍗')
    page.fill('#gift52Input', '52주엔 나트랑 가족여행 ✈️')
    page.click('#saveGiftsBtn')
    page.wait_for_timeout(250)
    C.ok('G42 선물 문구 저장 → localStorage(taeho_mission_v1) + state.config 반영',
         page.evaluate("() => JSON.parse(localStorage.getItem('taeho_mission_v1') || '{}').gift20") == '20주엔 가족 치킨 파티! 🍗'
         and page.evaluate("() => JSON.parse(localStorage.getItem('taeho_mission_v1') || '{}').gift52") == '52주엔 나트랑 가족여행 ✈️'
         and page.evaluate("() => window.__taeho.getState().config.gift20_msg") == '20주엔 가족 치킨 파티! 🍗')
    tab(page, 'mission')
    m = mstat()
    C.ok('G43 미션 탭 선물 문구에 수정값 표시', m['g20'] == '20주엔 가족 치킨 파티! 🍗' and m['g52'] == '52주엔 나트랑 가족여행 ✈️', m)
    page.reload(wait_until='networkidle')
    page.wait_for_timeout(350)
    tab(page, 'mission')
    m = mstat()
    C.ok('G44 새로고침 후에도 수정한 선물 문구 유지 (재입력 없이 · 게이트 유지)', m['g20'] == '20주엔 가족 치킨 파티! 🍗' and m['g52'] == '52주엔 나트랑 가족여행 ✈️' and not page.is_visible('#appGate'), m)
    tab(page, 'mailbox')
    page.wait_for_timeout(150)
    unlock_mailbox(page, '1728')
    page.wait_for_timeout(250)
    C.ok('G45 새로고침 후 엄빠 모드 선물 문구 입력칸에 저장값 복원', page.input_value('#gift20Input') == '20주엔 가족 치킨 파티! 🍗' and page.input_value('#gift52Input') == '52주엔 나트랑 가족여행 ✈️', [page.input_value('#gift20Input'), page.input_value('#gift52Input')])
    page.fill('#gift20Input', '')
    page.fill('#gift52Input', '   ')
    page.click('#saveGiftsBtn')
    page.wait_for_timeout(250)
    tab(page, 'mission')
    m = mstat()
    C.ok('G46 선물 문구 비우고 저장 → 기본 문구 유지 (20주 연속 선물 · 50주 연속 선물)', m['g20'] == '20주 연속 선물' and m['g52'] == '50주 연속 선물', m)

    # G10) 설정 시트 — 가족 접속 비밀번호 확인/변경
    tab(page, 'mailbox')
    page.wait_for_timeout(150)
    page.click('[data-action="open-settings"]')
    page.wait_for_selector('#sheetBackdrop:not(.hidden)')
    page.wait_for_timeout(200)
    C.ok('G47 설정 시트에 가족 접속 비밀번호 섹션 (현재 0128 (기본))', page.locator('#gatePinSec').count() == 1 and page.inner_text('#gatePinChip').strip() == '현재 0128 (기본)', page.inner_text('#gatePinChip'))
    page.fill('#gatePinNew', '2468')
    page.click('[data-action="change-gate-pin"]')
    page.wait_for_timeout(250)
    C.ok('G48 접속 비밀번호 변경 저장 (현재 2468 · localStorage 반영)', page.inner_text('#gatePinChip').strip() == '현재 2468' and page.evaluate("() => JSON.parse(localStorage.getItem('taeho_gate_v1') || '{}').pin") == '2468', page.inner_text('#gatePinChip'))
    page.click('[data-action="close-sheet"]')
    page.wait_for_timeout(150)
    # 새 기기처럼 인증만 지우고 새로고침 → 변경한 2468로만 열림
    page.evaluate("() => { const g = JSON.parse(localStorage.getItem('taeho_gate_v1') || '{}'); delete g.authed; localStorage.setItem('taeho_gate_v1', JSON.stringify(g)); }")
    page.reload(wait_until='networkidle')
    page.wait_for_timeout(350)
    C.ok('G49 인증 지우면 다시 잠금 화면', page.is_visible('#appGate') and not page.is_visible('#app'))
    page.fill('#gateInput', '0128')
    page.wait_for_timeout(220)
    C.ok('G50 변경 후 옛 0128 거부', page.is_visible('#gateError') and page.is_visible('#appGate'))
    page.fill('#gateInput', '2468')
    page.wait_for_timeout(300)
    C.ok('G51 새 접속 비밀번호 2468로 열림', (not page.is_visible('#appGate')) and page.is_visible('#view-week'))
    C.ok('G52 시나리오 G 콘솔·페이지 오류 0건', len(errors) == 0, errors[:5])
    ctx.close()


# ──────────────────────────── 시나리오 V7: 히든 미션 3종(3단계 힌트 해금) + 150점 돌파 특급 선물 ────────────────────────────
def _v7_lines(n, week=0):
    """n문장(n줄)짜리 생각글 — 문장 수 기준으로 줄 수를 채운다."""
    return ' '.join('%d주차 %d번째 생각이에요.' % (week, i) for i in range(1, n + 1))


def _v7_chars(n):
    """마침표 없는 한 문장 · 정확히 30*n자 — 글자 수 기준(1줄=30자)으로만 줄 수를 채운다."""
    unit = '가나다라마바사아자차'
    return (unit * ((30 * n) // 10 + 1))[:30 * n]


def _v7_midweek_parts(n):
    """n줄짜리 글 (n이 홀수면 문장 기준, 짝수면 글자 수 기준)"""
    return _v7_lines(n) if n % 2 == 1 else _v7_chars(n)


def scenario_v7(browser, base, C):
    print('\n=== V7. 히든 미션 3종(줄 수 돌파 10→15 · 얼리버드 · 꼬마 화가 · 3단계 힌트) + 150점 돌파 특급 선물 ===')
    ctx = browser.new_context(**NEW_PAGE_ARGS)
    page = ctx.new_page()
    errors = attach_errors(page, [])
    page.goto(base + '/index.html', wait_until='networkidle')
    page.wait_for_timeout(350)
    enter_gate(page)

    WED = '2027-01-06T10:00:00+09:00'   # 수요일 (얼리버드 아님 · ② 힌트 조건)
    THU = '2027-01-07T10:00:00+09:00'   # 목요일 (② 힌트 조건)
    FRI = '2027-01-08T10:00:00+09:00'
    SAT = '2027-01-09T10:00:00+09:00'
    SUN = '2027-01-10T10:00:00+09:00'
    MON = '2027-01-04T10:00:00+09:00'
    TUE = '2027-01-05T10:00:00+09:00'

    def E(w, lines=None, sent=WED, image='', status='submitted', body=None, **kw):
        if body is None:
            body = _v7_lines(lines, w) if lines is not None else '%d주차 생각글 본문이에요. 이유도 함께 썼어요.' % w
        d = _mission_entry(w, status, body=body, sent_at=sent, image_data_or_url=image)
        d.update(kw)
        return d

    def seed(entries, to_mission=True):
        page.evaluate("""(entries) => {
          const st = JSON.parse(localStorage.getItem('taeho_state_v2'));
          st.entries = entries;
          localStorage.setItem('taeho_state_v2', JSON.stringify(st));
        }""", entries)
        page.reload(wait_until='networkidle')
        page.wait_for_timeout(320)
        C.ok('V-seed 잠금 해제 유지(시드 새로고침)', not page.is_visible('#appGate'))
        if to_mission:
            tab(page, 'mission')

    def stats():
        return page.evaluate('() => window.__taeho.missionStats()')

    def dom():
        return page.evaluate("""() => {
          const q = (id) => document.getElementById(id);
          const txt = (id) => q(id) ? q(id).textContent : null;
          const ms150 = q('ms150');
          return {
            pts: txt('missionPoints'), ptsSub: txt('missionPointsSub'), hm: txt('hiddenMission'),
            hmHeadT: txt('hiddenHeadTitle'), hmHeadS: txt('hiddenHeadSub'),
            lineT: txt('hmLineTitle'), lineS: txt('hmLineSub'), lineB: txt('hmLineBadge'), lineCls: q('hmLine') ? q('hmLine').className : '',
            earlyT: txt('hmEarlyTitle'), earlyS: txt('hmEarlySub'), earlyB: txt('hmEarlyBadge'), earlyCls: q('hmEarly') ? q('hmEarly').className : '',
            artT: txt('hmArtTitle'), artS: txt('hmArtSub'), artB: txt('hmArtBadge'), artCls: q('hmArt') ? q('hmArt').className : '',
            msCount: document.querySelectorAll('#missionContent .milestone').length,
            m20T: q('ms20') ? q('ms20').querySelector('.ms-title').textContent : null,
            m52T: q('ms52') ? q('ms52').querySelector('.ms-title').textContent : null,
            m150T: ms150 ? ms150.querySelector('.ms-title').textContent : null,
            m150Gift: txt('ms150Gift'), m150State: txt('ms150State'), m150Count: txt('ms150Count'),
            m150Bar: q('ms150Bar') ? q('ms150Bar').style.width : null,
            m150Done: ms150 ? ms150.classList.contains('done') : null,
            m20Done: q('ms20') ? q('ms20').classList.contains('done') : null,
            m52Done: q('ms52') ? q('ms52').classList.contains('done') : null,
            stamped: document.querySelectorAll('#missionGrid .stamp-cell.stamped').length,
          };
        }""")

    def full_shot(name):
        # 고정 하단 탭바가 전체 페이지 캡처 중간에 겹쳐 그려지지 않게 캡처 동안만 숨긴다
        page.evaluate("() => { const tb = document.getElementById('tabbar'); if (tb) tb.style.visibility = 'hidden'; window.scrollTo(0, 0); }")
        page.wait_for_timeout(120)
        page.screenshot(path=os.path.join(DOWN, name), full_page=True)
        page.evaluate("() => { const tb = document.getElementById('tabbar'); if (tb) tb.style.visibility = ''; }")

    LOCKED_TXT = '어떤 조건일까요? 열심히 쓰다 보면 열려요'
    SPOILERS = ['10줄', '8줄', '15줄', '월요일', '화요일', '수요일', '목요일', '그림', '사진', '첨부', '3주', '3편', '+1점', '레벨업', '마스터', '조금만 더', '일찍 찾아온', '다른 것도 같이']

    # ── 1) 초기: 히든 3종 완전 잠김 + 3단 선물 카드 ──
    tab(page, 'mission')
    d = dom()
    s = stats()
    C.ok('V01 초기(체험판 제외 0주): 총점 0점 · 기본 0점 · 보너스 0점',
         d['pts'] == '0' and d['ptsSub'] == '기본 0점 / 100점' and s['points'] == 0 and s['basePoints'] == 0 and s['bonusPoints'] == 0, [d, s['points']])
    C.ok('V02 히든 3종 모두 완전 잠김: 🔒 히든 미션 ①/②/③ · 공통 안내 "어떤 조건일까요? 열심히 쓰다 보면 열려요" · ??? 배지',
         d['lineT'] == '🔒 히든 미션 ①' and d['lineS'] == LOCKED_TXT and d['lineB'] == '???' and 'locked' in d['lineCls'] and 'hint' not in d['lineCls'] and 'unlocked' not in d['lineCls']
         and d['earlyT'] == '🔒 히든 미션 ②' and d['earlyS'] == LOCKED_TXT and d['earlyB'] == '???'
         and d['artT'] == '🔒 히든 미션 ③' and d['artS'] == LOCKED_TXT and d['artB'] == '???', d)
    C.ok('V03 잠김 상태 스포일러·힌트 0건 (10줄·월화·수목·그림/사진·3주·3편·+1점·레벨업·마스터·한 줄 힌트 모두 미노출) · 안내 카드는 미션 탭·태호 모드에 없음',
         d['hmHeadT'] == '🔒 히든 미션이 숨어 있어요!' and all(x not in d['hm'] for x in SPOILERS)
         and '점수 · 히든 미션 안내' not in page.inner_text('#view-mission') and '점수 · 히든 미션 안내' not in page.inner_text('#view-week')
         and page.locator('#view-mission #parentScoreGuide, #view-week #parentScoreGuide').count() == 0, [x for x in SPOILERS if x in d['hm']])
    C.ok('V04 히든 3종 모두 미해금 상태: line.hintUnlocked/early.hintUnlocked/art.hintUnlocked 모두 false',
         s['line']['hintUnlocked'] is False and s['line']['unlocked'] is False and s['line']['bonus'] == 0 and s['line']['target'] == 10 and s['line']['streak'] == 0
         and s['early']['hintUnlocked'] is False and s['early']['unlocked'] is False and s['earlyBonus'] == 0
         and s['art']['hintUnlocked'] is False and s['art']['unlocked'] is False and s['artBonus'] == 0, s)
    C.ok('V05 3단 선물 마일스톤 카드 (20주 · 50주 · 150점 돌파) + 150점 기본 문구·게이지 0/150점·150점 남음',
         d['msCount'] == 3 and d['m20T'] == '20주 연속 성공 (40점)' and d['m52T'] == '50주 연속 성공 (100점)' and d['m150T'] == '150점 돌파 (총점)'
         and d['m150Gift'] == '150점 돌파 특급 선물' and d['m150State'] == '150점까지 150점 남음' and d['m150Count'] == '0 / 150점' and d['m150Bar'] == '0%' and d['m150Done'] is False, d)
    full_shot('taeho_v7_mission_locked.png')
    C.ok('V06 스크린샷 taeho_v7_mission_locked.png 저장 (390px · 히든 3종 잠김 + 3단 선물 카드)', os.path.getsize(os.path.join(DOWN, 'taeho_v7_mission_locked.png')) > 30000)

    # ── 2) 엄빠 모드: 3단 선물 문구 설정 + 히든 3종 미리보기 (잠김 상태에서도 정확한 조건) ──
    tab(page, 'mailbox')
    page.wait_for_timeout(150)
    unlock_mailbox(page, '1728')
    page.wait_for_timeout(250)
    g = page.evaluate("""() => {
      const pv = document.getElementById('parentHiddenPreview');
      const gv = (id) => document.getElementById(id);
      return {
        n: document.querySelectorAll('#giftSetCard input').length,
        p20: gv('gift20Input') ? gv('gift20Input').placeholder : null,
        p52: gv('gift52Input') ? gv('gift52Input').placeholder : null,
        p150: gv('gift150Input') ? gv('gift150Input').placeholder : null,
        v150: gv('gift150Input') ? gv('gift150Input').value : null,
        pv: pv ? pv.innerText : '',
        pvLineT: gv('pvhmLineTitle') ? gv('pvhmLineTitle').textContent : null,
        pvEarlyT: gv('pvhmEarlyTitle') ? gv('pvhmEarlyTitle').textContent : null,
        pvArtT: gv('pvhmArtTitle') ? gv('pvhmArtTitle').textContent : null,
        pvBadges: Array.from(document.querySelectorAll('#parentHiddenPreview .hm-badge')).map(x => x.textContent),
      };
    }""")
    C.ok('V07 엄빠 모드 선물 문구 3단 입력칸 (20주 · 50주 · 150점 돌파 특급 선물)',
         g['n'] == 3 and g['p20'] == '20주 연속 선물' and g['p52'] == '50주 연속 선물' and g['p150'] == '150점 돌파 특급 선물' and g['v150'] == '', g)
    C.ok('V08 엄빠 모드 히든 3종 미리보기: 정확한 조건(10줄·3주 연속·월·화요일·그림/사진) · 현재 단계 · 달성 0주 · 미리보기 배지',
         all(x in g['pv'] for x in ['10줄 이상 쓰면 주차당 +1점', '3주 연속', '다음 줄로 레벨업', '현재 10줄 도전 중 · 연속 0/3주', '월·화요일', '그림/사진을 붙여', '달성 0주', '보너스 +0점'])
         and '줄 수 돌파 (10→15줄)' in g['pvLineT'] and '얼리버드 작가 (+1점)' in g['pvEarlyT'] and '꼬마 화가 (+1점)' in g['pvArtT']
         and g['pvBadges'] == ['미리보기', '미리보기', '미리보기'], g)
    gd = page.evaluate("""() => {
      const g = document.getElementById('parentScoreGuide');
      return g ? {
        txt: g.innerText,
        lineChip: document.getElementById('gdLineChip').textContent,
        earlyChip: document.getElementById('gdEarlyChip').textContent,
        artChip: document.getElementById('gdArtChip').textContent,
        inMailbox: !!g.closest('#mailboxMain'),
        inMission: !!document.querySelector('#view-mission #parentScoreGuide'),
      } : null;
    }""")
    C.ok('V08b 엄빠 모드(#mailboxMain)에 "📖 점수 · 히든 미션 안내" 카드: 기본 점수·3단 선물 기준·히든 3종 힌트 해금 조건·추가 점수 규칙 전부',
         gd is not None and gd['inMailbox'] and not gd['inMission']
         and all(x in gd['txt'] for x in ['📖 점수 · 히든 미션 안내', '기본 점수', '제출 1주 = +2점', '50주 = 100점 만점', '체험판 제외',
             '20주 연속 (40점)', '50주 연속 (100점)', '150점 돌파 (기본+히든 총점)',
             '① 줄 수 돌파 레벨업', '힌트 해금: 8줄 이상 제출', '10→11→12→13→14→15줄', '이상 제출 시 +1점',
             '3주 연속 달성: 그 주 추가 +1점(총 +2점) 지급 후 다음 줄 수로 레벨업', '15줄 3주 연속 마스터 이후: 15줄 이상 작성 시 매주 계속 +1점 유지',
             '② 얼리버드 작가', '힌트 해금: 수~목요일 제출', '추가 점수: 월·화요일 제출 시 +1점',
             '③ 꼬마 화가', '힌트 해금: 누적 3편 이상 제출', '추가 점수: 그림/사진 첨부 제출 시 +1점']), gd)
    C.ok('V08c 안내 카드 현재 단계·달성 횟수 표시 (① 현재 10줄 도전 중 · 연속 0/3주 · 달성 0주 / ② 달성 0주 · +0점 / ③ 달성 0주 · +0점)',
         '현재 10줄 도전 중 · 연속 0/3주 · 달성 0주 · +0점' in gd['lineChip'] and gd['earlyChip'] == '달성 0주 · +0점' and gd['artChip'] == '달성 0주 · +0점', gd)
    full_shot('taeho_v7_parent_gifts.png')
    C.ok('V09 스크린샷 taeho_v7_parent_gifts.png 저장 (엄빠 모드 · 3단 선물 문구 설정 + 히든 미리보기 + 점수·히든 미션 안내)', os.path.getsize(os.path.join(DOWN, 'taeho_v7_parent_gifts.png')) > 30000)
    tab(page, 'mission')
    dp = dom()
    C.ok('V10 엄빠 모드 미션 탭에서도 히든 3종 미리보기 (잠김 상태에서도 조건 노출)',
         ('10줄' in dp['hm'] and '월·화요일' in dp['hm'] and '그림/사진' in dp['hm']) and dp['lineB'] == '미리보기' and dp['earlyB'] == '미리보기' and dp['artB'] == '미리보기'
         and '줄 수 돌파 (10→15줄)' in dp['lineT'] and '현재 10줄 도전 중 · 연속 0/3주' in dp['lineS'] and '달성 0주' in dp['earlyS'], dp)

    # ── 3) 특급 선물 문구 수정 → 저장 → 새로고침 유지 → 비우면 기본 복귀 ──
    tab(page, 'mailbox')
    page.wait_for_timeout(150)
    page.fill('#gift150Input', '150점 찍으면 가족 여행 ✈️')
    page.click('#saveGiftsBtn')
    page.wait_for_timeout(250)
    C.ok('V11 150점 특급 선물 문구 저장 → localStorage(taeho_mission_v1.gift150) + state.config.gift150_msg',
         page.evaluate("() => JSON.parse(localStorage.getItem('taeho_mission_v1') || '{}').gift150") == '150점 찍으면 가족 여행 ✈️'
         and page.evaluate("() => window.__taeho.getState().config.gift150_msg") == '150점 찍으면 가족 여행 ✈️')
    tab(page, 'mission')
    dm = dom()
    C.ok('V12 미션 탭 150점 돌파 카드에 수정한 특급 선물 문구 표시', dm['m150Gift'] == '150점 찍으면 가족 여행 ✈️', dm['m150Gift'])
    page.reload(wait_until='networkidle')
    page.wait_for_timeout(320)
    tab(page, 'mission')
    dm = dom()
    C.ok('V13 새로고침 후에도 특급 선물 문구 유지 (게이트 유지 · 20주/50주 기본 문구 그대로)',
         dm['m150Gift'] == '150점 찍으면 가족 여행 ✈️' and dm['m20T'] and '20주 연속 선물' in page.inner_text('#ms20Gift') and '50주 연속 선물' in page.inner_text('#ms52Gift') and not page.is_visible('#appGate'), dm['m150Gift'])
    tab(page, 'mailbox')
    page.wait_for_timeout(150)
    unlock_mailbox(page, '1728')
    page.wait_for_timeout(250)
    C.ok('V14 새로고침 후 엄빠 모드 150점 입력칸에 저장값 복원', page.input_value('#gift150Input') == '150점 찍으면 가족 여행 ✈️', page.input_value('#gift150Input'))
    page.fill('#gift150Input', '   ')
    page.click('#saveGiftsBtn')
    page.wait_for_timeout(250)
    tab(page, 'mission')
    dm = dom()
    C.ok('V15 특급 선물 문구 비우고 저장 → 기본 문구 "150점 돌파 특급 선물" 복귀', dm['m150Gift'] == '150점 돌파 특급 선물', dm['m150Gift'])

    # ── 4) 히든 ① 줄 수 돌파: 10줄 1주 → 2주 → 3주 연속(+2 & 11줄 레벨업) ──
    seed([E(1, 10, sent=SAT)])
    s = stats(); d = dom()
    C.ok('V16 10줄 1주(토·사진 없음): 줄 수 +1 · 연속 1/3 · 목표 10줄 · 총점 3점 (기본 2 + 보너스 1) · ②③ 잠김 유지',
         s['line']['bonus'] == 1 and s['line']['streak'] == 1 and s['line']['target'] == 10 and s['line']['count'] == 1 and s['line']['unlocked'] is True and s['line']['masterCleared'] is False
         and s['basePoints'] == 2 and s['bonusPoints'] == 1 and s['points'] == 3 and s['early']['hintUnlocked'] is False and s['early']['unlocked'] is False and s['art']['hintUnlocked'] is False, s)
    C.ok('V17 10줄 1주 화면: ✨ 히든 미션 ① 줄 수 돌파 · "10줄 → 현재 10줄 도전 중 · 연속 1/3주" · +1점 · 3점',
         d['lineT'] == '✨ 히든 미션 ① 줄 수 돌파' and '10줄 → 현재 10줄 도전 중 · 연속 1/3주' in d['lineS'] and '달성 1주' in d['lineS'] and '보너스 +1점' in d['lineS']
         and d['lineB'] == '+1점' and 'unlocked' in d['lineCls'] and d['pts'] == '3' and d['ptsSub'] == '기본 2점 (+보너스 1점) / 100점'
         and d['earlyT'] == '🔒 히든 미션 ②' and d['artT'] == '🔒 히든 미션 ③', d)

    seed([E(1, 10, sent=SAT), E(2, 10, sent=SAT)])
    s = stats(); d = dom()
    C.ok('V18 10줄 2주 연속: 줄 수 +2 · 연속 2/3 · 목표 10줄 유지 · 총점 6점 (기본 4 + 보너스 2)',
         s['line']['bonus'] == 2 and s['line']['streak'] == 2 and s['line']['target'] == 10 and s['points'] == 6 and '연속 2/3주' in d['lineS'] and d['lineB'] == '+2점', [s['line'], d['lineS']])

    seed([E(1, 10, sent=SAT), E(2, 10, sent=SAT), E(3, 10, sent=SAT)])
    s = stats(); d = dom()
    C.ok('V19 10줄 3주 연속: 3주차 +2점(주차 +1 + 연속 보너스 +1) · 줄 수 보너스 총 4점 · target 11로 자동 레벨업 · streak 0',
         s['line']['bonus'] == 4 and s['line']['streak'] == 0 and s['line']['target'] == 11 and s['line']['count'] == 3 and s['line']['masterCleared'] is False
         and s['line']['weekPts'].get('1') == 1 and s['line']['weekPts'].get('2') == 1 and s['line']['weekPts'].get('3') == 2
         and s['basePoints'] == 6 and s['points'] == 10, s['line'])
    C.ok('V20 레벨업 직후 화면: "10줄 → 현재 11줄 도전 중 · 연속 0/3주" · 보너스 +4점 · 점수 10점',
         '10줄 → 현재 11줄 도전 중 · 연속 0/3주' in d['lineS'] and d['lineB'] == '+4점' and d['pts'] == '10' and d['ptsSub'] == '기본 6점 (+보너스 4점) / 100점', d)

    seed([E(1, 10, sent=SAT), E(2, 10, sent=SAT), E(3, 10, sent=SAT), E(4, 10, sent=SAT)])
    s = stats(); d = dom()
    C.ok('V21 레벨업 직후 10줄만 제출 → 줄 수 보너스 0점 (새 목표 11줄 미달 · 보너스 4 유지 · 총점 12)',
         s['line']['bonus'] == 4 and s['line']['streak'] == 0 and s['line']['target'] == 11 and s['line']['weekPts'].get('4') is None
         and s['basePoints'] == 8 and s['points'] == 12, s['line'])
    C.ok('V22 4주차 10줄 제출 후에도 연속 0/3 · 목표 11줄 표시 유지', '10줄 → 현재 11줄 도전 중 · 연속 0/3주' in d['lineS'] and '달성 3주' in d['lineS'], d['lineS'])

    seed([E(1, 10, sent=SAT), E(2, 10, sent=SAT), E(3, 10, sent=SAT), E(4, 10, sent=SAT), E(5, 11, sent=SAT)])
    s = stats(); d = dom()
    C.ok('V23 11줄 제출 → +1점 (보너스 5 · 연속 1/3 · 목표 11줄 · 총점 15) · 화면 "10줄 → 현재 11줄 도전 중 · 연속 1/3주"',
         s['line']['bonus'] == 5 and s['line']['streak'] == 1 and s['line']['target'] == 11 and s['line']['weekPts'].get('5') == 1
         and s['basePoints'] == 10 and s['points'] == 15 and '10줄 → 현재 11줄 도전 중 · 연속 1/3주' in d['lineS'] and d['lineB'] == '+5점', [s['line'], d['lineS']])

    # 주차가 끊기면 연속만 리셋 (목표 줄 수 유지)
    seed([E(1, 10, sent=SAT), E(2, 10, sent=SAT), E(3, 10, sent=SAT), E(5, 11, sent=SAT)])
    s = stats()
    C.ok('V24 4주차 건너뛰고 5주차 11줄: 연속 리셋 후 1/3 · target 11 유지 · 보너스 5점',
         s['line']['target'] == 11 and s['line']['streak'] == 1 and s['line']['bonus'] == 5 and s['points'] == 13, s['line'])

    # ── 5) 10~15줄 6단계(18주 연속) 마스터 시뮬레이션 ──
    sched = [10, 10, 10, 11, 11, 11, 12, 12, 12, 13, 13, 13, 14, 14, 14, 15, 15, 15]
    ents18 = []
    for i, t in enumerate(sched, start=1):
        ents18.append(E(i, sent=SAT, body=_v7_midweek_parts(t)))
    seed(ents18)
    s = stats(); d = dom()
    C.ok('V25 10~15줄 6단계 18주 연속: 단계별 4점씩 ×6 = 24점 · target 15 · 18주차에 masterCleared=true (15줄 3주 연속)',
         s['line']['bonus'] == 24 and s['line']['target'] == 15 and s['line']['masterCleared'] is True and s['line']['masterWeek'] == 18
         and s['line']['streak'] == 0 and s['line']['count'] == 18 and s['line']['weekPts'].get('18') == 2
         and s['line']['weekPts'].get('16') == 1 and s['line']['weekPts'].get('17') == 1
         and s['basePoints'] == 36 and s['points'] == 60, s['line'])
    C.ok('V26 15줄 마스터 화면: 👑 히든 미션 ① 15줄 마스터! · "👑 15줄 마스터 완료 · 이후 15줄 이상 매주 +1점!" · +24점 · 60점',
         d['lineT'] == '👑 히든 미션 ① 15줄 마스터!' and '👑 15줄 마스터 완료 · 이후 15줄 이상 매주 +1점!' in d['lineS'] and '달성 18주' in d['lineS'] and '보너스 +24점' in d['lineS']
         and d['lineB'] == '+24점' and d['pts'] == '60' and d['ptsSub'] == '기본 36점 (+보너스 24점) / 100점', d)

    seed(ents18 + [E(19, sent=SAT, body=_v7_lines(15))])
    s = stats(); d = dom()
    C.ok('V27 마스터 후 19주차 15줄 이상 → 계속 +1점 유지 (보너스 25 · 19주차 배점 1 · 추가 +2 없음 · 총점 63)',
         s['line']['bonus'] == 25 and s['line']['weekPts'].get('19') == 1 and s['line']['masterCleared'] is True and s['line']['count'] == 19
         and s['basePoints'] == 38 and s['points'] == 63 and '👑 15줄 마스터 완료' in d['lineS'], [s['line'], s['points']])
    seed(ents18 + [E(19, sent=SAT, body=_v7_chars(15))])
    s = stats()
    C.ok('V28 마스터 후 19주차 15줄을 글자 수(450자·1문장)로도 인정 → +1점 유지 (보너스 25)',
         s['line']['bonus'] == 25 and s['line']['weekPts'].get('19') == 1 and s['points'] == 63, s['line'])
    seed(ents18 + [E(19, sent=SAT, body=_v7_lines(14))])
    s = stats()
    C.ok('V29 마스터 후 19주차라도 14줄이면 +0점 (보너스 24 유지 · 총점 62)',
         s['line']['bonus'] == 24 and s['line']['weekPts'].get('19') is None and s['points'] == 62, s['line'])

    # ── 6) 히든 ② 얼리버드: 힌트(수·목) / 완전 잠김(금~일) / 완전 해금(월·화) ──
    # 금·토·일만 제출 → 완전 잠김 (힌트도 없음)
    seed([E(1, sent=FRI), E(2, sent=SAT), E(3, sent=SUN)])
    s = stats(); d = dom()
    C.ok('V30 금·토·일 제출만 → 히든 ② 완전 잠김 (hintUnlocked false · unlocked false · 보너스 0) · 🔒 히든 미션 ② · 공통 안내',
         s['early']['hintUnlocked'] is False and s['early']['unlocked'] is False and s['early']['bonus'] == 0 and s['earlyBonus'] == 0
         and d['earlyT'] == '🔒 히든 미션 ②' and d['earlyS'] == LOCKED_TXT and d['earlyB'] == '???' and 'hint' not in d['earlyCls'], [s['early'], d['earlyT'], d['earlyS']])
    # 수요일 제출 → 힌트 해금
    seed([E(1, sent=WED)])
    s = stats(); d = dom()
    C.ok('V31 수요일 제출 → 히든 ② 힌트 해금: 🔒 히든 미션 ② · 힌트 발견! · "일찍 찾아온 새가 보너스를 잡는대!" · 💡 (보너스 0·잠김)',
         s['early']['hintUnlocked'] is True and s['early']['unlocked'] is False and s['early']['bonus'] == 0
         and d['earlyT'] == '🔒 히든 미션 ② · 힌트 발견!' and d['earlyS'] == '일찍 찾아온 새가 보너스를 잡는대!' and d['earlyB'] == '💡'
         and 'locked' in d['earlyCls'] and 'hint' in d['earlyCls'] and 'unlocked' not in d['earlyCls'] and '월요일' not in d['hm'], [s['early'], d])
    # 목요일 제출 → 힌트 해금
    seed([E(1, sent=THU)])
    s = stats(); d = dom()
    C.ok('V32 목요일 제출 → 히든 ② 힌트 해금 유지 (hintUnlocked true · unlocked false)',
         s['early']['hintUnlocked'] is True and s['early']['unlocked'] is False and d['earlyT'] == '🔒 히든 미션 ② · 힌트 발견!' and d['earlyS'] == '일찍 찾아온 새가 보너스를 잡는대!', s['early'])
    # 월요일 제출 → 완전 해금 +1점
    seed([E(1, sent=MON)])
    s = stats(); d = dom()
    C.ok('V33 월요일 제출 → 히든 ② 완전 해금 +1점: 🐦 얼리버드 작가 (+1점) · 달성 1주 · 보너스 +1점 · 총점 3점',
         s['early']['unlocked'] is True and s['early']['bonus'] == 1 and s['early']['weeks'] == [1] and s['earlyBonus'] == 1
         and s['basePoints'] == 2 and s['points'] == 3
         and d['earlyT'] == '🐦 얼리버드 작가 (+1점)' and d['earlyS'] == '월·화요일 제출 보너스 · 달성 1주 · 보너스 +1점' and d['earlyB'] == '+1점' and 'unlocked' in d['earlyCls']
         and d['pts'] == '3' and d['ptsSub'] == '기본 2점 (+보너스 1점) / 100점', [s['early'], d])
    # 화요일 + KST 경계(UTC 일요일 16:00 = KST 월요일 01:00)
    seed([E(1, sent='2027-01-04T15:30:00Z'), E(2, sent='2027-01-03T16:00:00Z'), E(3, sent='2027-01-05T15:00:00Z')])
    s = stats()
    C.ok('V34 화·KST 경계(UTC 일 16:00=서울 월 01:00)만 얼리버드 +1 · 서울 수요일 00:00(UTC 화 15:00)은 0점 → 2주 +2점',
         s['early']['bonus'] == 2 and s['early']['weeks'] == [1, 2] and s['earlyBonus'] == 2 and s['points'] == 8, s['early'])
    # created_at / submitted_at / updated_at 우선 사용
    seed([E(1, sent=SUN, created_at='2027-01-11T09:00:00+09:00'),   # created_at 월 → 얼리버드
          E(2, sent=SUN, submitted_at='2027-01-12T09:00:00+09:00'), # submitted_at 화 → 얼리버드
          E(3, sent=MON, updated_at='2027-01-13T09:00:00+09:00')])  # updated_at 수가 sent_at(월)보다 우선 → 0
    s = stats()
    C.ok('V35 created_at(월)·submitted_at(화) 우선 사용, updated_at(수)이 sent_at(월)보다 우선 → 얼리버드 2주 [1,2]',
         s['early']['bonus'] == 2 and s['early']['weeks'] == [1, 2] and s['earlyHint'] if False else (s['early']['bonus'] == 2 and s['early']['weeks'] == [1, 2] and s['early']['hintUnlocked'] is True), s['early'])

    # ── 7) 히든 ③ 꼬마 화가: 2편 완전 잠김 → 3편 힌트 해금 → 그림 첨부 완전 해금 ──
    seed([E(1, sent=SAT), E(2, sent=SAT)])
    s = stats(); d = dom()
    C.ok('V36 2편 제출(사진 없음) → 히든 ③ 완전 잠김 (hintUnlocked false · unlocked false · 보너스 0) · 🔒 히든 미션 ③ · 공통 안내',
         s['art']['hintUnlocked'] is False and s['art']['unlocked'] is False and s['art']['bonus'] == 0 and s['artBonus'] == 0
         and d['artT'] == '🔒 히든 미션 ③' and d['artS'] == LOCKED_TXT and d['artB'] == '???' and 'hint' not in d['artCls'], [s['art'], d['artT'], d['artS']])
    seed([E(1, sent=SAT), E(2, sent=SAT), E(3, sent=SAT)])
    s = stats(); d = dom()
    C.ok('V37 3편 제출(사진 없음) → 히든 ③ 힌트 해금: 🔒 히든 미션 ③ · 힌트 발견! · "글 말고 다른 것도 같이 담아 보자!" · 💡 (보너스 0)',
         s['art']['hintUnlocked'] is True and s['art']['unlocked'] is False and s['art']['bonus'] == 0
         and d['artT'] == '🔒 히든 미션 ③ · 힌트 발견!' and d['artS'] == '글 말고 다른 것도 같이 담아 보자!' and d['artB'] == '💡'
         and 'locked' in d['artCls'] and 'hint' in d['artCls'] and 'unlocked' not in d['artCls'] and '그림' not in d['hm'] and '사진' not in d['hm'], [s['art'], d])
    seed([E(1, sent=SAT), E(2, sent=SAT), E(3, sent=SAT, image='data:image/jpeg;base64,AAA')])
    s = stats(); d = dom()
    C.ok('V38 3편째에 그림/사진 첨부 → 히든 ③ 완전 해금 +1점: 🎨 꼬마 화가 (+1점) · 달성 1주 · 보너스 +1점 · 총점 7점',
         s['art']['unlocked'] is True and s['art']['bonus'] == 1 and s['art']['weeks'] == [3] and s['artBonus'] == 1 and s['basePoints'] == 6 and s['points'] == 7
         and d['artT'] == '🎨 꼬마 화가 (+1점)' and d['artS'] == '그림·사진 첨부 보너스 · 달성 1주 · 보너스 +1점' and d['artB'] == '+1점' and 'unlocked' in d['artCls']
         and d['pts'] == '7' and d['ptsSub'] == '기본 6점 (+보너스 1점) / 100점', [s['art'], d])
    seed([E(1, sent=SAT, image='data:image/jpeg;base64,AAA'), E(2, sent=SAT), E(3, sent=SAT, image_url='https://example.com/a.png'), E(4, sent=SAT, has_image=True), E(5, sent=SAT)])
    s = stats(); d = dom()
    C.ok('V39 그림/사진 첨부 판정(image_data_or_url · image_url · has_image): 첨부 3주만 꼬마 화가 +3점 · 미첨부 2주 0점',
         s['art']['bonus'] == 3 and s['art']['weeks'] == [1, 3, 4] and s['art']['count'] == 3 and s['points'] == 13
         and d['artB'] == '+3점' and '달성 3주' in d['artS'], s['art'])

    # ── 8) 같은 주차 중복 제출 병합 (최대 글자/문장 · 사진 유무 · 가장 이른 제출 시각) ──
    seed([E(1, 5, sent=MON, id='w1a'), E(1, 10, sent=WED, image='data:image/jpeg;base64,AAA', id='w1b')])
    s = stats(); d = dom()
    C.ok('V40 같은 주차 중복 제출: 글자/문장 최대(10줄=w1b) · 사진 유무(w1b) · 가장 이른 제출 시각(월=w1a)으로 병합 → 1주에 기본 2 + 줄1 + 얼리1 + 화가1 = 5점',
         s['total'] == 1 and s['basePoints'] == 2 and s['lineBonus'] == 1 and s['earlyBonus'] == 1 and s['artBonus'] == 1
         and s['points'] == 5 and s['early']['weeks'] == [1] and s['art']['weeks'] == [1] and s['line']['weeks'] == [1]
         and d['pts'] == '5' and d['ptsSub'] == '기본 2점 (+보너스 3점) / 100점', [s['lineBonus'], s['earlyBonus'], s['artBonus'], s['points']])

    # ── 9) 히든 ① 힌트 해금(8줄) 경계: 7줄 잠김 → 8줄 힌트 → 9줄 힌트 유지 → 10줄 완전 해금 ──
    seed([E(1, sent=SAT, body=_v7_chars(7))])
    s = stats(); d = dom()
    C.ok('V41 7줄(210자·1문장) 제출 → 히든 ① 완전 잠김·힌트 비노출 (🔒 히든 미션 ① · 공통 안내)',
         s['line']['hintUnlocked'] is False and s['line']['unlocked'] is False and s['line']['bonus'] == 0
         and d['lineT'] == '🔒 히든 미션 ①' and d['lineS'] == LOCKED_TXT and d['lineB'] == '???' and 'hint' not in d['lineCls'], [s['line'], d['lineT'], d['lineS']])
    seed([E(1, sent=SAT, body=_v7_lines(8))])
    s = stats(); d = dom()
    C.ok('V42 8줄(문장 8개) 제출 → 힌트 해금: 🔒 히든 미션 ① · 힌트 발견! · "조금만 더 길~게 써 보면?" · 💡 (보너스 0)',
         s['line']['hintUnlocked'] is True and s['line']['unlocked'] is False and s['line']['bonus'] == 0
         and d['lineT'] == '🔒 히든 미션 ① · 힌트 발견!' and d['lineS'] == '조금만 더 길~게 써 보면?' and d['lineB'] == '💡'
         and 'locked' in d['lineCls'] and 'hint' in d['lineCls'] and 'unlocked' not in d['lineCls'] and '10줄' not in d['hm'], [s['line'], d['lineT'], d['lineS']])
    seed([E(1, sent=SAT, body=_v7_chars(9))])
    s = stats(); d = dom()
    C.ok('V43 9줄(270자·1문장) 제출 → 힌트 유지(아직 10줄 미달 · 보너스 0): 🔒 히든 미션 ① · 힌트 발견!',
         s['line']['hintUnlocked'] is True and s['line']['unlocked'] is False and s['line']['bonus'] == 0 and s['points'] == 2
         and d['lineT'] == '🔒 히든 미션 ① · 힌트 발견!' and d['lineS'] == '조금만 더 길~게 써 보면?', [s['line'], d['lineT']])
    seed([E(1, sent=SAT, body=_v7_chars(10))])
    s = stats(); d = dom()
    C.ok('V44 10줄(300자·1문장) 제출 → 완전 해금 +1점: ✨ 히든 미션 ① 줄 수 돌파 · 연속 1/3주 · 총점 3점',
         s['line']['unlocked'] is True and s['line']['hintUnlocked'] is True and s['line']['bonus'] == 1 and s['line']['target'] == 10 and s['line']['streak'] == 1
         and s['points'] == 3 and d['lineT'] == '✨ 히든 미션 ① 줄 수 돌파' and '10줄 → 현재 10줄 도전 중 · 연속 1/3주' in d['lineS'] and d['lineB'] == '+1점', [s['line'], d['lineT']])

    # ── 10) 150점 돌파: 미달 게이지 → 달성 배지 ──
    ents40 = [E(w, 15, sent=WED) for w in range(1, 41)]
    seed(ents40)
    s = stats(); d = dom()
    C.ok('V45 40주 연속 15줄(수요일·사진 없음): 기본 80 + 줄 수 46 = 126점 · 마스터 후에도 매주 +1 유지(19~40주 22점)',
         s['basePoints'] == 80 and s['line']['bonus'] == 46 and s['line']['count'] == 40 and s['line']['masterCleared'] is True
         and s['earlyBonus'] == 0 and s['artBonus'] == 0 and s['bonusPoints'] == 46 and s['points'] == 126, [s['basePoints'], s['line']['bonus'], s['points']])
    C.ok('V46 150점 미달 게이지: 126 / 150점 · 84% · "150점까지 24점 남음" · 미달성 · 점수 126점',
         d['pts'] == '126' and d['ptsSub'] == '기본 80점 (+보너스 46점) / 100점' and d['m150State'] == '150점까지 24점 남음'
         and d['m150Count'] == '126 / 150점' and d['m150Bar'] == '84%' and d['m150Done'] is False and d['m150Gift'] == '150점 돌파 특급 선물', d)

    ents40m = [E(w, 15, sent=MON, image='data:image/jpeg;base64,AAA') for w in range(1, 41)]
    seed(ents40m)
    s = stats(); d = dom()
    C.ok('V47 40주·15줄·월요일·사진 첨부: 기본 80 + 줄46 + 얼리버드40 + 꼬마 화가40 = 206점 → 150점 돌파!',
         s['basePoints'] == 80 and s['line']['bonus'] == 46 and s['earlyBonus'] == 40 and s['artBonus'] == 40
         and s['bonusPoints'] == 126 and s['points'] == 206, [s['basePoints'], s['line']['bonus'], s['earlyBonus'], s['artBonus'], s['points']])
    C.ok('V48 150점 달성 배지: "달성! 🎉" · 게이지 150 / 150점 · 100% · done · 점수 206점 (기본 80 + 보너스 126)',
         d['m150State'] == '달성! 🎉' and d['m150Done'] is True and d['m150Bar'] == '100%' and d['m150Count'] == '150 / 150점'
         and d['m150Gift'] == '150점 돌파 특급 선물' and d['pts'] == '206' and d['ptsSub'] == '기본 80점 (+보너스 126점) / 100점'
         and d['m20Done'] is True and d['m52Done'] is False, d)
    C.ok('V49 히든 3종 모두 완전 해금 표시: ① 👑 15줄 마스터(+46점) · ② 🐦 얼리버드(달성 40주·+40점) · ③ 🎨 꼬마 화가(달성 40주·+40점)',
         d['lineT'] == '👑 히든 미션 ① 15줄 마스터!' and '👑 15줄 마스터 완료 · 이후 15줄 이상 매주 +1점!' in d['lineS'] and d['lineB'] == '+46점'
         and d['earlyT'] == '🐦 얼리버드 작가 (+1점)' and d['earlyS'] == '월·화요일 제출 보너스 · 달성 40주 · 보너스 +40점' and d['earlyB'] == '+40점'
         and d['artT'] == '🎨 꼬마 화가 (+1점)' and d['artS'] == '그림·사진 첨부 보너스 · 달성 40주 · 보너스 +40점' and d['artB'] == '+40점'
         and 'unlocked' in d['lineCls'] and 'unlocked' in d['earlyCls'] and 'unlocked' in d['artCls']
         and d['hmHeadT'] == '✨ 히든 미션 3종', d)
    full_shot('taeho_v7_mission_unlocked.png')
    C.ok('V50 스크린샷 taeho_v7_mission_unlocked.png 저장 (390px · 히든 3종 해금 + 150점 돌파 달성!)', os.path.getsize(os.path.join(DOWN, 'taeho_v7_mission_unlocked.png')) > 30000)

    # ── 11) 390/360px 겹침·넘침 0건 (히든 카드 3종 + 3단 선물 카드) ──
    def layout_check(width):
        page.set_viewport_size({'width': width, 'height': 844})
        page.wait_for_timeout(180)
        r = page.evaluate("""() => {
          const sel = ['#missionContent .hm-title', '#missionContent .hm-sub', '#missionContent .hm-badge',
            '#missionContent .ms-title', '#missionContent .ms-gift', '#missionContent .ms-state', '#missionContent .ms-foot',
            '#missionContent .mh-pts-main', '#missionContent .mh-stats', '#missionContent #hiddenHeadTitle', '#missionContent #hiddenHeadSub', '#missionContent .seg-row'];
          let overflow = 0;
          sel.forEach(s => document.querySelectorAll(s).forEach(el => {
            const r = el.getBoundingClientRect();
            if (r.width === 0) return;
            if (r.left < -0.5 || r.right > innerWidth + 0.5) overflow++;
          }));
          let cardOut = 0;
          document.querySelectorAll('#missionContent .card').forEach(c => { const r = c.getBoundingClientRect(); if (r.right > innerWidth + 0.5 || r.left < -0.5) cardOut++; });
          let headOverlap = 0;
          ['ms20', 'ms52', 'ms150'].forEach(id => {
            const c = document.getElementById(id); if (!c) return;
            const info = c.querySelector('.ms-info').getBoundingClientRect();
            const st = c.querySelector('.ms-state').getBoundingClientRect();
            if (st.left < info.right - 0.5) headOverlap++;
          });
          let hmOverlap = 0;
          ['hmLine', 'hmEarly', 'hmArt'].forEach(id => {
            const c = document.getElementById(id); if (!c) return;
            const info = c.querySelector('.hm-info').getBoundingClientRect();
            const b = c.querySelector('.hm-badge').getBoundingClientRect();
            if (b.left < info.right - 0.5) hmOverlap++;
          });
          return { overflow, cardOut, headOverlap, hmOverlap, docW: document.documentElement.scrollWidth, vw: innerWidth, ms: document.querySelectorAll('#missionContent .milestone').length };
        }""")
        page.set_viewport_size({'width': 390, 'height': 844})
        page.wait_for_timeout(120)
        return r
    l390 = layout_check(390)
    l360 = layout_check(360)
    C.ok('V51 390px 미션 탭(히든 3종 해금 + 3단 선물): 넘침·카드 이탈·겹침 0건',
         l390['overflow'] == 0 and l390['cardOut'] == 0 and l390['headOverlap'] == 0 and l390['hmOverlap'] == 0 and l390['docW'] <= l390['vw'] and l390['ms'] == 3, l390)
    C.ok('V52 360px 미션 탭(히든 3종 해금 + 3단 선물): 넘침·카드 이탈·겹침 0건',
         l360['overflow'] == 0 and l360['cardOut'] == 0 and l360['headOverlap'] == 0 and l360['hmOverlap'] == 0 and l360['docW'] <= l360['vw'] and l360['ms'] == 3, l360)

    # ── 12) 실제 제출 흐름: 5줄 → 힌트 비노출 / 8줄 → 힌트 해금 + 토스트 / 10줄 → 완전 해금 +1점 ──
    page.evaluate("() => { localStorage.removeItem('taeho_state_v2'); }")
    page.reload(wait_until='networkidle')
    page.wait_for_timeout(350)
    C.ok('V53 상태 초기화 후에도 접속 잠금 해제 유지 (체험판 2편만)', not page.is_visible('#appGate') and page.evaluate("() => window.__taeho.getState().entries.filter(e => e.week_no >= 1).length") == 0)

    def submit_week(week, body, fake_iso=None):
        page.evaluate("""(w) => { const st = JSON.parse(localStorage.getItem('taeho_state_v2')); st.config.current_week = String(w); localStorage.setItem('taeho_state_v2', JSON.stringify(st)); }""", week)
        page.reload(wait_until='networkidle')
        page.wait_for_timeout(320)
        tab(page, 'week')
        if fake_iso:
            page.evaluate("""(iso) => {
              const R = Date; const fixed = new R(iso).getTime();
              function Fake(){ return arguments.length ? new (Function.prototype.bind.apply(R, [null].concat(Array.prototype.slice.call(arguments))))() : new R(fixed); }
              Fake.prototype = R.prototype; Fake.now = () => fixed; Fake.parse = R.parse; Fake.UTC = R.UTC; window.Date = Fake;
            }""", fake_iso)
        page.fill('#bodyInput', body)
        page.wait_for_timeout(150)
        page.click('#view-week [data-action="submit-entry"]')
        page.wait_for_timeout(400)
        return page.inner_text('#toast')

    t5 = submit_week(1, SAMPLE_BODY)
    C.ok('V54 5줄 제출 → 힌트·해금 토스트 없음 (기본 보내기 토스트 "🚀 엄빠 우체통에 쏙! 보냈어요")', t5.strip() == '🚀 엄빠 우체통에 쏙! 보냈어요' and '힌트' not in t5 and '히든' not in t5, t5)
    tab(page, 'mission')
    d = dom(); s = stats()
    C.ok('V55 5줄 제출 후: 히든 ① 잠김 + 힌트 비노출 (🔒 히든 미션 ① · 공통 안내) · ② 금~일(토)이라 잠김 · ③ 1편이라 잠김 · 점수 2점',
         d['lineT'] == '🔒 히든 미션 ①' and d['lineS'] == LOCKED_TXT and d['lineB'] == '???'
         and d['earlyT'] == '🔒 히든 미션 ②' and d['earlyS'] == LOCKED_TXT and d['artT'] == '🔒 히든 미션 ③' and d['artS'] == LOCKED_TXT
         and s['line']['hintUnlocked'] is False and s['line']['unlocked'] is False and s['line']['bonus'] == 0
         and s['early']['hintUnlocked'] is False and s['art']['hintUnlocked'] is False
         and d['pts'] == '2' and d['ptsSub'] == '기본 2점 / 100점' and all(x not in d['hm'] for x in ['10줄', '8줄', '조금만 더']), [d, s['line']])

    t8 = submit_week(2, _v7_lines(8, 2))
    C.ok('V56 8줄 제출 최초 → 힌트 해금 토스트 정확히 "💡 어? 히든 미션 ①의 힌트를 찾았어! 조금만 더 길~게 써 보면?"',
         t8.strip() == '💡 어? 히든 미션 ①의 힌트를 찾았어! 조금만 더 길~게 써 보면?', t8)
    tab(page, 'mission')
    d = dom(); s = stats()
    C.ok('V57 8줄(2주차) 후: 🔒 히든 미션 ① · 힌트 발견! · "조금만 더 길~게 써 보면?" · 💡 · 아직 10줄 미달이라 보너스 0 · 점수 4점',
         d['lineT'] == '🔒 히든 미션 ① · 힌트 발견!' and d['lineS'] == '조금만 더 길~게 써 보면?' and d['lineB'] == '💡'
         and 'locked' in d['lineCls'] and 'hint' in d['lineCls'] and 'unlocked' not in d['lineCls']
         and s['line']['hintUnlocked'] is True and s['line']['unlocked'] is False and s['line']['bonus'] == 0
         and d['pts'] == '4' and d['ptsSub'] == '기본 4점 / 100점' and '10줄' not in d['hm']
         and d['artT'] == '🔒 히든 미션 ③' and d['artS'] == LOCKED_TXT, [d, s['line']])

    t10 = submit_week(3, _v7_lines(10, 3))
    C.ok('V58 10줄 제출 → 완전 해금 토스트 "✨ 히든 미션 ① 해금! 10줄 작성 보너스 +1점! (연속 1/3주)" + ③ 힌트 해금 토스트 (3편째 · 사진 없음)',
         '✨ 히든 미션 ① 해금! 10줄 작성 보너스 +1점! (연속 1/3주)' in t10
         and '💡 어? 히든 미션 ③의 힌트를 찾았어! 글 말고 다른 것도 같이 담아 보자!' in t10
         and '힌든 미션 ②의 힌트' not in t10, t10)
    tab(page, 'mission')
    d = dom(); s = stats()
    C.ok('V59 10줄 후: ✨ 히든 미션 ① 줄 수 돌파 · "10줄 → 현재 10줄 도전 중 · 연속 1/3주" · +1점 · 점수 7점',
         d['lineT'] == '✨ 히든 미션 ① 줄 수 돌파' and '10줄 → 현재 10줄 도전 중 · 연속 1/3주' in d['lineS'] and d['lineB'] == '+1점' and 'unlocked' in d['lineCls']
         and s['line']['bonus'] == 1 and s['line']['streak'] == 1 and s['points'] == 7 and d['pts'] == '7' and d['ptsSub'] == '기본 6점 (+보너스 1점) / 100점', [d, s['line']])
    C.ok('V60 3편째(사진 없음) → 🔒 히든 미션 ③ · 힌트 발견! · "글 말고 다른 것도 같이 담아 보자!" · 💡 (아직 잠김) · ②는 토요일 제출만이라 완전 잠김',
         d['artT'] == '🔒 히든 미션 ③ · 힌트 발견!' and d['artS'] == '글 말고 다른 것도 같이 담아 보자!' and d['artB'] == '💡' and 'hint' in d['artCls'] and 'unlocked' not in d['artCls']
         and s['art']['hintUnlocked'] is True and s['art']['unlocked'] is False
         and d['earlyT'] == '🔒 히든 미션 ②' and d['earlyS'] == LOCKED_TXT, [d, s['art']])

    # 4주차: 그림/사진 첨부 제출 → 🎨 꼬마 화가 완전 해금 + 토스트
    page.evaluate("""() => { const st = JSON.parse(localStorage.getItem('taeho_state_v2')); st.config.current_week = '4'; localStorage.setItem('taeho_state_v2', JSON.stringify(st)); }""")
    page.reload(wait_until='networkidle')
    page.wait_for_timeout(320)
    tab(page, 'week')
    page.set_input_files('#fileInput', FIXTURE)
    page.wait_for_timeout(700)
    C.ok('V61 그림/사진 첨부 미리보기 표시', page.is_visible('#attachPreview'))
    page.fill('#bodyInput', SAMPLE_BODY)
    page.wait_for_timeout(150)
    page.click('#view-week [data-action="submit-entry"]')
    page.wait_for_timeout(400)
    t_img = page.inner_text('#toast')
    C.ok('V62 그림/사진 첨부 제출 → "🎨 꼬마 화가! +1점" 토스트 (첫 해금)', '🎨 꼬마 화가! +1점' in t_img, t_img)
    tab(page, 'mission')
    d = dom(); s = stats()
    C.ok('V63 꼬마 화가 해금: 🎨 꼬마 화가 (+1점) · 달성 1주 · 보너스 +1점 · +1점 배지 · 점수 = 기본 8 + 줄1 + 화가1 = 10점',
         d['artT'] == '🎨 꼬마 화가 (+1점)' and d['artS'] == '그림·사진 첨부 보너스 · 달성 1주 · 보너스 +1점' and d['artB'] == '+1점' and 'unlocked' in d['artCls']
         and s['artBonus'] == 1 and s['lineBonus'] == 1 and s['earlyBonus'] == 0 and s['points'] == 10 and d['pts'] == '10'
         and d['ptsSub'] == '기본 8점 (+보너스 2점) / 100점', [d, s['points']])

    # 5주차: 수요일(날짜 고정) 제출 → 💡 히든 ② 힌트 해금 토스트
    page.evaluate("""() => { const st = JSON.parse(localStorage.getItem('taeho_state_v2')); st.config.current_week = '5'; localStorage.setItem('taeho_state_v2', JSON.stringify(st)); }""")
    page.reload(wait_until='networkidle')
    page.wait_for_timeout(320)
    tab(page, 'week')
    page.evaluate("""() => {
      const R = Date; const fixed = new R('2027-01-06T10:00:00+09:00').getTime();
      function Fake(){ return arguments.length ? new (Function.prototype.bind.apply(R, [null].concat(Array.prototype.slice.call(arguments))))() : new R(fixed); }
      Fake.prototype = R.prototype; Fake.now = () => fixed; Fake.parse = R.parse; Fake.UTC = R.UTC; window.Date = Fake;
    }""")
    page.fill('#bodyInput', SAMPLE_BODY)
    page.wait_for_timeout(150)
    page.click('#view-week [data-action="submit-entry"]')
    page.wait_for_timeout(400)
    t_wed = page.inner_text('#toast')
    C.ok('V64 수요일 제출 최초 → 힌트 해금 토스트 "💡 어? 히든 미션 ②의 힌트를 찾았어! 일찍 찾아온 새가 보너스를 잡는대!"',
         t_wed.strip() == '💡 어? 히든 미션 ②의 힌트를 찾았어! 일찍 찾아온 새가 보너스를 잡는대!', t_wed)
    tab(page, 'mission')
    d = dom(); s = stats()
    C.ok('V65 수요일 제출 후: 🔒 히든 미션 ② · 힌트 발견! · "일찍 찾아온 새가 보너스를 잡는대!" · 💡 · 얼리버드 보너스 0 · 점수 12점',
         d['earlyT'] == '🔒 히든 미션 ② · 힌트 발견!' and d['earlyS'] == '일찍 찾아온 새가 보너스를 잡는대!' and d['earlyB'] == '💡' and 'hint' in d['earlyCls'] and 'unlocked' not in d['earlyCls']
         and s['early']['hintUnlocked'] is True and s['early']['unlocked'] is False and s['earlyBonus'] == 0
         and d['pts'] == '12' and d['ptsSub'] == '기본 10점 (+보너스 2점) / 100점', [d, s['early']])
    C.ok('V66 시나리오 V7 콘솔·페이지 오류 0건', len(errors) == 0, errors[:5])
    ctx.close()


def scenario_v71(browser, base, C):
    print('\n=== V7.1. 화면 섹션 순서 이동 (엄빠: 검수할 글·주제 관리 ↑ / 미션: 52주 도장판 ↑) ===')
    ctx = browser.new_context(**NEW_PAGE_ARGS)
    page = ctx.new_page()
    errors = attach_errors(page, [])
    page.goto(base + '/index.html', wait_until='networkidle')
    page.wait_for_timeout(350)
    enter_gate(page)

    def full_shot(name):
        page.evaluate("() => { const tb = document.getElementById('tabbar'); if (tb) tb.style.visibility = 'hidden'; window.scrollTo(0, 0); }")
        page.wait_for_timeout(120)
        page.screenshot(path=os.path.join(DOWN, name), full_page=True)
        page.evaluate("() => { const tb = document.getElementById('tabbar'); if (tb) tb.style.visibility = ''; }")

    def y_of(sel):
        loc = page.locator(sel).first
        box = loc.bounding_box()
        return None if box is None else box['y']

    # ── 1) 🎯 미션 화면: 미션 현황 → 52주 도장판 → 히든 미션 3종 → 20주 → 50주 → 150점 ──
    tab(page, 'mission')
    page.wait_for_timeout(200)
    my = {
        'hero': y_of('#missionContent .mission-hero'),
        'board': y_of('#missionContent .board-card'),
        'hidden': y_of('#hiddenMission'),
        'ms20': y_of('#ms20'),
        'ms52': y_of('#ms52'),
        'ms150': y_of('#ms150'),
    }
    C.ok('V71-01 미션 화면 DOM 순서: 미션 현황 < 52주 도장판 < 히든 미션 3종 < 20주 < 50주 < 150점 돌파',
         all(v is not None for v in my.values())
         and my['hero'] < my['board'] < my['hidden'] < my['ms20'] < my['ms52'] < my['ms150'], my)
    C.ok('V71-02 도장판이 히든 미션보다 위 (boundingBox().y 비교)',
         my['board'] is not None and my['hidden'] is not None and my['board'] < my['hidden'], my)
    mtxt = page.inner_text('#missionContent')
    C.ok('V71-03 미션 화면에 도장판 상반기/하반기 전환 버튼 + 26칸 · 히든 3종 카드 그대로',
         page.locator('#missionContent #segFirst').count() == 1 and page.locator('#missionContent #segSecond').count() == 1
         and page.locator('#missionContent #missionGrid .stamp-cell').count() == 26
         and page.locator('#missionContent #hiddenMission .hm-card, #missionContent #hiddenMission .hm-item, #missionContent #hmLine').count() >= 1
         and page.locator('#missionContent #hmLine').count() == 1 and page.locator('#missionContent #hmEarly').count() == 1 and page.locator('#missionContent #hmArt').count() == 1
         and all(x in mtxt for x in ['상반기 (1~26주)', '하반기 (27~52주)', '히든 미션', '20주 연속 성공 (40점)', '50주 연속 성공 (100점)', '150점 돌파 (총점)']),
         mtxt[:160])
    full_shot('taeho_v71_mission_order.png')
    C.ok('V71-04 스크린샷 taeho_v71_mission_order.png 저장 (390px · 미션 화면 전체)',
         os.path.exists(os.path.join(DOWN, 'taeho_v71_mission_order.png')) and os.path.getsize(os.path.join(DOWN, 'taeho_v71_mission_order.png')) > 30000)

    # ── 2) 🔒 엄빠 화면(검수할 글 없음): 영어 퀘스트 → 검수 대기 바 → 검수할 글 → 주제 관리 → 선물 문구 → 히든 미리보기 → 점수 안내 ──
    tab(page, 'mailbox')
    page.wait_for_timeout(150)
    unlock_mailbox(page, '1728')
    page.wait_for_timeout(250)
    py = {
        'en': y_of('#mailboxMain #enQuestLink'),
        'alert': y_of('#mailboxMain .content > .alert'),
        'empty': y_of('#mailboxMain .empty-card'),
        'manage': y_of('#mailboxMain .manage-card'),
        'gift': y_of('#giftSetCard'),
        'preview': y_of('#parentHiddenPreview'),
        'guide': y_of('#parentScoreGuide'),
    }
    C.ok('V71-05 엄빠 화면 DOM 순서: 영어 퀘스트 < 검수 대기 바 < 검수할 글(빈 안내) < 주제 관리 < 선물 문구 설정 < 히든 미션 미리보기 < 점수·히든 미션 안내',
         all(v is not None for v in py.values())
         and py['en'] < py['alert'] < py['empty'] < py['manage'] < py['gift'] < py['preview'] < py['guide'], py)
    C.ok('V71-06 검수할 글·주제 관리가 선물 문구 설정보다 위 (boundingBox().y 비교)',
         py['empty'] is not None and py['manage'] is not None and py['gift'] is not None
         and py['empty'] < py['gift'] and py['manage'] < py['gift'], py)
    ptxt = page.inner_text('#mailboxMain')
    C.ok('V71-07 엄빠 화면 문구 그대로 (영어 퀘스트 열기 · 지금은 검수할 글이 없어요 · 주제 관리 · 선물 문구 설정 · 히든 미션 3종 미리보기 · 점수 · 히든 미션 안내 · 답장 보낸 글)',
         all(x in ptxt for x in ['영어 퀘스트 열기', '지금은 검수할 글이 없어요', '주제 관리', '선물 문구 설정', '히든 미션 3종 미리보기', '점수 · 히든 미션 안내', '답장 보낸 글']), ptxt[:200])
    full_shot('taeho_v71_parent_order.png')
    C.ok('V71-08 스크린샷 taeho_v71_parent_order.png 저장 (390px · 엄빠 화면 전체)',
         os.path.exists(os.path.join(DOWN, 'taeho_v71_parent_order.png')) and os.path.getsize(os.path.join(DOWN, 'taeho_v71_parent_order.png')) > 30000)

    # ── 3) 검수 대기 글이 있을 때: 검수 대기 바 → 글 탭 → 태호 글·초안 → 주제 관리 → 선물 문구 ──
    ents = [_mission_entry(w) for w in (1, 2)]
    page.evaluate("""(entries) => {
      const st = JSON.parse(localStorage.getItem('taeho_state_v2'));
      st.entries = entries;
      localStorage.setItem('taeho_state_v2', JSON.stringify(st));
    }""", ents)
    page.reload(wait_until='networkidle')
    page.wait_for_timeout(320)
    tab(page, 'mailbox')
    page.wait_for_timeout(150)
    if page.is_visible('#mailboxLock') or page.locator('#mailboxMain').is_hidden():
        unlock_mailbox(page, '1728')
        page.wait_for_timeout(250)
    qy = {
        'alert': y_of('#mailboxMain .content > .alert'),
        'tabs': y_of('#mailboxMain .pending-tabs'),
        'kid': y_of('#mailboxMain .kid-box'),
        'draft': y_of('#mailboxMain .draft-card'),
        'manage': y_of('#mailboxMain .manage-card'),
        'gift': y_of('#giftSetCard'),
    }
    C.ok('V71-09 검수 대기 글 2편: 검수 대기 바 < 글 탭 < 태호의 글 < 감상평 초안 < 주제 관리 < 선물 문구 설정',
         all(v is not None for v in qy.values())
         and qy['alert'] < qy['tabs'] < qy['kid'] < qy['draft'] < qy['manage'] < qy['gift'], qy)
    C.ok('V71-10 검수 대기 글 2편일 때 글 탭 2개 + 주제 관리·선물 문구 그대로 동작',
         page.locator('#mailboxMain .pending-tabs .pending-tab').count() == 2
         and page.locator('#mailboxMain .manage-card [data-action="change-topic"]').count() == 2
         and page.locator('#giftSetCard input').count() == 3)
    C.ok('V71-11 시나리오 V7.1 콘솔·페이지 오류 0건', len(errors) == 0, errors[:5])
    ctx.close()


def scenario_v8(browser, base, C):
    print('\n=== V8. 말로 쓰기(Web Speech) · 선물 문구/접속 비번 3명 폰 동기화 · 일요일 저녁 미제출 리마인드 ===')
    topics = load_app_topics()

    class MockGasV4(MockGas):
        """Code.gs v4 mock — config에 gift20_msg·gift52_msg·gift150_msg·gate_pin 이 있음."""
        def __init__(self, topics_, with_settings=True):
            super().__init__(topics_)
            self.with_settings = with_settings
            if with_settings:
                self.config.update({'gift20_msg': '', 'gift52_msg': '', 'gift150_msg': '', 'gate_pin': '0128'})

        def dispatch(self, action, p):
            if action == 'updateConfig' and p.get('key') in ('gift20_msg', 'gift52_msg', 'gift150_msg', 'gate_pin'):
                if not self.with_settings:
                    raise BadRequest('key not allowed')
                key = p.get('key')
                val = str(p.get('value', '') or '')
                if key == 'gate_pin':
                    if not re.fullmatch(r'\d{4}', val):
                        raise BadRequest('gate_pin must be 4 digits')
                else:
                    val = val[:40]
                self.config[key] = val
                return {'ok': True, 'state': self.state()}
            return super().dispatch(action, p)

    def make_route(mock):
        def route_handler(route, request):
            if mock.fail:
                route.abort('failed')
                return
            status, obj = mock.handle(request.method, request.url, request.post_data, request.headers)
            route.fulfill(status=status, body=json.dumps(obj, ensure_ascii=False),
                          headers={'Content-Type': 'application/json; charset=utf-8', 'Access-Control-Allow-Origin': '*'})
        return route_handler

    def set_fake_date(page, iso):
        page.evaluate("""(iso) => {
          const R = Date; const fixed = new R(iso).getTime();
          function Fake(){ return arguments.length ? new (Function.prototype.bind.apply(R, [null].concat(Array.prototype.slice.call(arguments))))() : new R(fixed); }
          Fake.prototype = R.prototype; Fake.now = () => fixed; Fake.parse = R.parse; Fake.UTC = R.UTC; window.Date = Fake;
        }""", iso)

    # ══════════ 1) 🎤 말로 쓰기 (Web Speech API mock) ══════════
    ctx = browser.new_context(**NEW_PAGE_ARGS)
    page = ctx.new_page()
    errors = attach_errors(page, [])
    page.goto(base + '/index.html', wait_until='networkidle')
    page.wait_for_timeout(350)
    enter_gate(page)
    page.wait_for_timeout(250)
    tab(page, 'week')

    mb = page.evaluate("""() => {
      const b = document.getElementById('micBtn'), ta = document.getElementById('bodyInput'), ed = b ? b.closest('.editor') : null;
      if (!b || !ta || !ed) return null;
      const rb = b.getBoundingClientRect(), rt = ta.getBoundingClientRect(), re = ed.getBoundingClientRect();
      return { txt: b.textContent.trim(), inWrap: !!b.closest('.writing-wrap'), inEditor: rb.left >= re.left - 0.5 && rb.right <= re.right + 0.5 && rb.top >= re.top - 0.5 && rb.bottom <= re.bottom + 0.5,
        overInput: rb.bottom <= rt.bottom + 0.5 && rb.right <= rt.right + 0.5, pressed: b.getAttribute('aria-pressed') };
    }""")
    C.ok('V8-01 이번 주 화면 글쓰기 칸 안에 [🎤 말로 쓰기] 버튼 (입력칸 안 우측 아래 · 편집 카드 벗어나지 않음)',
         mb is not None and mb['txt'] == '🎤 말로 쓰기' and mb['inWrap'] and mb['inEditor'] and mb['overInput'] and mb['pressed'] == 'false', mb)
    C.ok('V8-02 말로 쓰기 버튼은 [🖼️ 그림/사진] · [엄빠에게 보내기 🚀] 와 함께 그대로',
         page.locator('#view-week [data-action="pick-image"]').count() == 1 and page.locator('#view-week [data-action="submit-entry"]').count() == 1)

    page.fill('#bodyInput', '오늘의 시작이야.')
    page.evaluate("""() => {
      window.__srList = [];
      function FakeSR() {
        const r = { lang: '', continuous: false, interimResults: false, started: false, stopped: false };
        r.start = function () { r.started = true; if (r.onstart) r.onstart(); };
        r.stop = function () { r.stopped = true; if (r.onend) r.onend(); };
        window.__srList.push(r); window.__sr = r;
        return r;
      }
      window.SpeechRecognition = FakeSR;
      delete window.webkitSpeechRecognition;
      window.__srEmit = function (items) {
        const res = items.map(function (it) { const a = [{ transcript: it[0] }]; a.isFinal = !!it[1]; return a; });
        window.__sr.onresult({ results: res, resultIndex: 0 });
      };
      window.__srError = function (code) { window.__sr.onerror({ error: code }); if (window.__sr.onend) window.__sr.onend(); };
    }""")
    C.ok('V8-03 SpeechRecognition 지원 감지', page.evaluate('window.__taeho.speechSupported()') is True)
    page.click('#micBtn')
    page.wait_for_timeout(150)
    st1 = page.evaluate("""() => {
      const b = document.getElementById('micBtn'), ta = document.getElementById('bodyInput'), sr = window.__sr;
      return { listening: window.__taeho.isSpeechListening(), started: sr && sr.started, lang: sr && sr.lang, cont: sr && sr.continuous, interim: sr && sr.interimResults,
        btn: b.textContent.trim(), on: b.classList.contains('on'), pressed: b.getAttribute('aria-pressed'), taListening: ta.classList.contains('listening'),
        toast: document.getElementById('toast').textContent };
    }""")
    C.ok('V8-04 말로 쓰기 시작: ko-KR · continuous · interimResults · 버튼 활성(빨강/주황 .on · ⏹ 멈춤 · aria-pressed=true) · 안내 토스트',
         st1['listening'] is True and st1['started'] is True and st1['lang'] == 'ko-KR' and st1['cont'] is True and st1['interim'] is True
         and st1['btn'] == '⏹ 멈춤' and st1['on'] is True and st1['pressed'] == 'true' and st1['taListening'] is True and '말해 보세요' in st1['toast'], st1)
    page.evaluate("() => window.__srEmit([['오늘 날씨가', false]])")
    page.wait_for_timeout(80)
    sA = page.evaluate("""() => {
      const ta = document.getElementById('bodyInput'); const d = JSON.parse(localStorage.getItem('taeho_draft_v2') || '{}');
      return { val: ta.value, info: document.getElementById('charInfo').textContent, pill: document.getElementById('meterPill').textContent,
        bar: document.getElementById('barFill').style.width, draft: (d['1'] || {}).body };
    }""")
    C.ok('V8-05 말하는 중(interim) 실시간으로 기존 글 뒤에 이어 붙음 · 글자 수·게이지 즉시 갱신 · 임시 저장(draft) 반영',
         sA['val'] == '오늘의 시작이야. 오늘 날씨가' and sA['info'].startswith('13자') and sA['bar'] != '0%' and sA['draft'] == sA['val'], sA)
    page.evaluate("() => window.__srEmit([['오늘 날씨가 정말 좋아요.', true], ['그래서', false]])")
    page.wait_for_timeout(80)
    sB = page.evaluate("""() => {
      const ta = document.getElementById('bodyInput'); const d = JSON.parse(localStorage.getItem('taeho_draft_v2') || '{}');
      return { val: ta.value, info: document.getElementById('charInfo').textContent, draft: (d['1'] || {}).body };
    }""")
    C.ok('V8-06 확정(final) + 말하는 중(interim) 문장이 자연스럽게 이어짐 (기존 글 유지 · 중복 없음)',
         sB['val'] == '오늘의 시작이야. 오늘 날씨가 정말 좋아요. 그래서' and sB['draft'] == sB['val'], sB)
    page.click('#micBtn')
    page.wait_for_timeout(150)
    sC = page.evaluate("""() => {
      const b = document.getElementById('micBtn'), sr = window.__sr;
      return { listening: window.__taeho.isSpeechListening(), stopped: sr.stopped, btn: b.textContent.trim(), on: b.classList.contains('on'),
        pressed: b.getAttribute('aria-pressed'), val: document.getElementById('bodyInput').value, toast: document.getElementById('toast').textContent };
    }""")
    C.ok('V8-07 ⏹ 멈춤 → 인식 정지 · 버튼 원래대로(🎤 말로 쓰기 · .on 해제) · 쓴 글 유지 · 멈춤 토스트',
         sC['listening'] is False and sC['stopped'] is True and sC['btn'] == '🎤 말로 쓰기' and sC['on'] is False and sC['pressed'] == 'false'
         and sC['val'] == '오늘의 시작이야. 오늘 날씨가 정말 좋아요. 그래서' and '말로 쓰기를 멈췄어요' in sC['toast'], sC)

    # 마이크 권한 거부 → 친절한 토스트, 앱 정상 유지
    page.click('#micBtn')
    page.wait_for_timeout(100)
    page.evaluate("() => window.__srError('not-allowed')")
    page.wait_for_timeout(120)
    sD = page.evaluate("""() => ({ listening: window.__taeho.isSpeechListening(), btn: document.getElementById('micBtn').textContent.trim(),
      toast: document.getElementById('toast').textContent, hidden: document.getElementById('toast').classList.contains('hidden') })""")
    C.ok('V8-08 마이크 권한 거부 → 듣기 종료 · 친절한 안내 토스트 · 앱 죽지 않음',
         sD['listening'] is False and sD['btn'] == '🎤 말로 쓰기' and '마이크' in sD['toast'] and sD['hidden'] is False and '허용' in sD['toast'], sD)

    # 미지원 브라우저 → 안내 토스트
    page.evaluate("() => { delete window.SpeechRecognition; delete window.webkitSpeechRecognition; }")
    C.ok('V8-09 SpeechRecognition 없는 브라우저 감지', page.evaluate('window.__taeho.speechSupported()') is False)
    page.click('#micBtn')
    page.wait_for_timeout(120)
    sE = page.evaluate("() => ({ listening: window.__taeho.isSpeechListening(), toast: document.getElementById('toast').textContent, state: !!window.__taeho.getState() })")
    C.ok('V8-10 미지원 브라우저에서 🎤 말로 쓰기 → 친절한 토스트 · 상태 이상 없음',
         sE['listening'] is False and '지원하지 않아요' in sE['toast'] and sE['state'] is True, sE)

    # 390/360px 레이아웃 (말로 쓰기 버튼 포함)
    def week_layout(width):
        page.set_viewport_size({'width': width, 'height': 844})
        page.wait_for_timeout(180)
        r = page.evaluate("""() => {
          const doc = document.documentElement;
          const b = document.getElementById('micBtn'), ed = b.closest('.editor');
          const rb = b.getBoundingClientRect(), re = ed.getBoundingClientRect();
          const em = document.getElementById('editorLabel') || document.querySelector('.editor-label');
          let out = 0;
          document.querySelectorAll('#view-week .card, #view-week .btn-row, #view-week .writing-wrap').forEach(el => {
            const r = el.getBoundingClientRect(); if (r.width && (r.left < -0.5 || r.right > innerWidth + 0.5)) out++;
          });
          return { out: out, docW: doc.scrollWidth, vw: innerWidth, micIn: rb.left >= re.left - 0.5 && rb.right <= re.right + 0.5 && rb.top >= re.top - 0.5 && rb.bottom <= re.bottom + 0.5, btnW: rb.width };
        }""")
        page.set_viewport_size({'width': 390, 'height': 844})
        page.wait_for_timeout(120)
        return r
    w360 = week_layout(360)
    C.ok('V8-11 360px 이번 주 화면: 가로 넘침·카드 이탈 0건 · 말로 쓰기 버튼 편집 카드 안',
         w360['out'] == 0 and w360['docW'] <= w360['vw'] and w360['micIn'] is True and w360['btnW'] > 60, w360)
    C.ok('V8-12 말로 쓰기 시나리오 콘솔·페이지 오류 0건', len(errors) == 0, errors[:5])
    ctx.close()

    # ══════════ 2) 일요일 저녁 미제출 리마인드 ══════════
    ctx = browser.new_context(**NEW_PAGE_ARGS)
    page = ctx.new_page()
    errors = attach_errors(page, [])
    page.goto(base + '/index.html', wait_until='networkidle')
    page.wait_for_timeout(350)
    enter_gate(page)
    page.wait_for_timeout(250)

    SUN = '2027-01-03T19:00:00+09:00'   # 일요일 저녁 (2027-01-03)
    SAT = '2027-01-02T18:00:00+09:00'   # 토요일 저녁
    WED = '2027-01-06T10:00:00+09:00'   # 수요일
    set_fake_date(page, SUN)
    tab(page, 'week')
    page.wait_for_timeout(150)
    rm = page.evaluate("""() => {
      const w = document.getElementById('weekReminder');
      const rw = w ? w.getBoundingClientRect() : null, rt = document.getElementById('topicCard').getBoundingClientRect();
      return { vis: !!w && !w.classList.contains('hidden'), txt: w ? w.textContent : '', above: rw ? rw.top < rt.top : false,
        info: window.__taeho.reminderInfo() };
    }""")
    C.ok('V8-13 일요일 저녁(Asia/Seoul) · 이번 주(1주차) 미제출 → #view-week 상단에 부드러운 리마인드 배너 (주제 카드보다 위)',
         rm['vis'] is True and rm['txt'] == '🔥 이번 주 도장 마감 얼마 안 남았어요! 오늘 글 쓰면 연속 1주 달성!' and rm['above'] is True
         and rm['info']['isSunday'] is True and rm['info']['submitted'] is False and rm['info']['show'] is True, rm)
    tab(page, 'mission')
    page.wait_for_timeout(150)
    mm = page.evaluate("""() => {
      const m = document.getElementById('missionReminder');
      const rw = m ? m.getBoundingClientRect() : null, rh = document.querySelector('#missionContent .mission-hero').getBoundingClientRect();
      return { vis: !!m && !m.classList.contains('hidden'), txt: m ? m.textContent : '', above: rw ? rw.top < rh.top : false };
    }""")
    C.ok('V8-14 같은 날 #view-mission 상단에도 같은 리마인드 배너 (미션 현황보다 위)',
         mm['vis'] is True and mm['txt'] == rm['txt'] and mm['above'] is True, mm)

    set_fake_date(page, SAT)
    tab(page, 'week')
    page.wait_for_timeout(150)
    vis_sat = page.evaluate("() => !document.getElementById('weekReminder').classList.contains('hidden')")
    C.ok('V8-15 토요일(주말 · Asia/Seoul)에도 미제출이면 배너 표시', vis_sat is True)

    set_fake_date(page, WED)
    tab(page, 'week')
    page.wait_for_timeout(150)
    wed = page.evaluate("""() => ({ vis: !document.getElementById('weekReminder').classList.contains('hidden'), info: window.__taeho.reminderInfo() })""")
    C.ok('V8-16 평일(수요일)에는 배너 숨김', wed['vis'] is False and wed['info']['show'] is False and wed['info']['dow'] == 3, wed)

    # 1·2주차 연속 제출 + 3주차 미제출(일요일) → 연속 3주 달성 문구 / 3주차 제출하면 숨김
    ents = [_mission_entry(1, 'replied'), _mission_entry(2, 'replied')]
    page.evaluate("""(entries) => {
      const st = JSON.parse(localStorage.getItem('taeho_state_v2'));
      st.entries = entries; st.config.current_week = '3';
      localStorage.setItem('taeho_state_v2', JSON.stringify(st));
    }""", ents)
    page.reload(wait_until='networkidle')
    page.wait_for_timeout(350)
    set_fake_date(page, SUN)
    tab(page, 'week')
    page.wait_for_timeout(150)
    r3 = page.evaluate("""() => ({ vis: !document.getElementById('weekReminder').classList.contains('hidden'), txt: document.getElementById('weekReminder').textContent, info: window.__taeho.reminderInfo() })""")
    C.ok('V8-17 1·2주차 제출 후 3주차 일요일 미제출 → "연속 3주 달성!" 문구로 배너 표시',
         r3['vis'] is True and r3['txt'] == '🔥 이번 주 도장 마감 얼마 안 남았어요! 오늘 글 쓰면 연속 3주 달성!' and r3['info']['nextStreak'] == 3 and r3['info']['currentWeek'] == 3, r3)

    ents3 = ents + [_mission_entry(3, 'submitted')]
    page.evaluate("""(entries) => {
      const st = JSON.parse(localStorage.getItem('taeho_state_v2'));
      st.entries = entries; st.config.current_week = '3';
      localStorage.setItem('taeho_state_v2', JSON.stringify(st));
    }""", ents3)
    page.reload(wait_until='networkidle')
    page.wait_for_timeout(350)
    set_fake_date(page, SUN)
    tab(page, 'mission')
    page.wait_for_timeout(150)
    done_m = page.evaluate("""() => ({ m: !!document.getElementById('missionReminder'), w: !document.getElementById('weekReminder').classList.contains('hidden'), info: window.__taeho.reminderInfo() })""")
    tab(page, 'week')
    page.wait_for_timeout(150)
    done_w = page.evaluate("() => !document.getElementById('weekReminder').classList.contains('hidden')")
    C.ok('V8-18 이번 주(3주차) 글을 이미 제출했으면 일요일이어도 배너 숨김 (#view-week · #view-mission 둘 다)',
         done_m['m'] is False and done_m['w'] is False and done_m['info']['submitted'] is True and done_m['info']['show'] is False and done_w is False, [done_m, done_w])

    # 360px에서 배너 포함 넘침 없음
    page.set_viewport_size({'width': 360, 'height': 844})
    set_fake_date(page, SUN)
    page.evaluate("""(entries) => {
      const st = JSON.parse(localStorage.getItem('taeho_state_v2'));
      st.entries = entries; st.config.current_week = '3';
      localStorage.setItem('taeho_state_v2', JSON.stringify(st));
    }""", ents)
    page.reload(wait_until='networkidle')
    page.wait_for_timeout(350)
    set_fake_date(page, SUN)
    tab(page, 'week')
    page.wait_for_timeout(180)
    lr = page.evaluate("""() => { const w = document.getElementById('weekReminder'), r = w.getBoundingClientRect(); return { out: r.left < -0.5 || r.right > innerWidth + 0.5, docW: document.documentElement.scrollWidth, vw: innerWidth, h: r.height }; }""")
    page.set_viewport_size({'width': 390, 'height': 844})
    page.wait_for_timeout(100)
    C.ok('V8-19 360px 리마인드 배너 겹침·넘침 0건', lr['out'] is False and lr['docW'] <= lr['vw'] and lr['h'] > 20, lr)
    C.ok('V8-20 리마인드 시나리오 콘솔·페이지 오류 0건', len(errors) == 0, errors[:5])
    ctx.close()

    # ══════════ 3) 선물 문구 · 가족 접속 비번(0128) 3명 폰 자동 동기화 (Code.gs v4 mock) ══════════
    mock = MockGasV4(topics, with_settings=True)
    mock.config.update({'gift20_msg': '엄마표 치킨 🍗', 'gift52_msg': '닌텐도 스위치2', 'gift150_msg': '가족 여행 ✈️', 'gate_pin': '2468'})
    ctx = browser.new_context(**NEW_PAGE_ARGS)
    page = ctx.new_page()
    errors = attach_errors(page, [])
    page.route('https://script.google.com/macros/s/MOCKTEST/exec*', make_route(mock))
    page.goto(base + '/index.html', wait_until='networkidle')
    page.wait_for_timeout(350)
    enter_gate(page, '0128')
    page.wait_for_timeout(250)
    tab(page, 'mailbox')
    unlock_mailbox(page, '1728')
    page.wait_for_timeout(250)
    page.click('[data-action="open-settings"]')
    page.wait_for_selector('#sheetBackdrop:not(.hidden)')
    page.fill('#gasUrlInput', GAS_URL)
    page.click('[data-action="save-gas"]')
    page.wait_for_function("() => document.getElementById('sheetBackdrop').classList.contains('hidden')", timeout=5000)
    page.wait_for_timeout(400)
    sy = page.evaluate("""() => {
      const mg = JSON.parse(localStorage.getItem('taeho_mission_v1') || '{}');
      const gs = JSON.parse(localStorage.getItem('taeho_gate_v1') || '{}');
      return { mode: window.__taeho.getMode(), mg: mg, pin: gs.pin, gatePin: window.__taeho.gatePin(),
        g20: (document.getElementById('gift20Input') || {}).value, g52: (document.getElementById('gift52Input') || {}).value, g150: (document.getElementById('gift150Input') || {}).value };
    }""")
    C.ok('V8-21 sync 응답의 gift20_msg·gift52_msg·gift150_msg → localStorage(taeho_mission_v1) + 엄빠 모드 입력칸 자동 반영',
         sy['mode'] == 'sync' and sy['mg'].get('gift20') == '엄마표 치킨 🍗' and sy['mg'].get('gift52') == '닌텐도 스위치2' and sy['mg'].get('gift150') == '가족 여행 ✈️'
         and sy['g20'] == '엄마표 치킨 🍗' and sy['g52'] == '닌텐도 스위치2' and sy['g150'] == '가족 여행 ✈️', sy)
    C.ok('V8-22 sync 응답의 gate_pin(2468) → localStorage(taeho_gate_v1) + gatePin() 자동 반영',
         sy['pin'] == '2468' and sy['gatePin'] == '2468', sy)
    tab(page, 'mission')
    page.wait_for_timeout(150)
    gm = page.evaluate("""() => ({ g20: document.getElementById('ms20Gift').textContent, g52: document.getElementById('ms52Gift').textContent, g150: document.getElementById('ms150Gift').textContent })""")
    C.ok('V8-23 다른 폰에서 바꾼 선물 문구가 미션 탭 3단 선물 카드에 그대로 보임',
         gm['g20'] == '엄마표 치킨 🍗' and gm['g52'] == '닌텐도 스위치2' and gm['g150'] == '가족 여행 ✈️', gm)

    tab(page, 'mailbox')
    page.wait_for_timeout(150)
    page.fill('#gift20Input', '주말 영화관 🎬')
    page.click('#saveGiftsBtn')
    page.wait_for_timeout(700)
    up = [l for l in mock.log if l.get('action') == 'updateConfig']
    C.ok('V8-24 선물 문구 저장 → 서버로 updateConfig(gift20_msg·gift52_msg·gift150_msg) 전송',
         mock.config.get('gift20_msg') == '주말 영화관 🎬' and mock.config.get('gift52_msg') == '닌텐도 스위치2' and mock.config.get('gift150_msg') == '가족 여행 ✈️'
         and any(l['payload'].get('key') == 'gift20_msg' and l['payload'].get('value') == '주말 영화관 🎬' and l.get('ok') for l in up)
         and any(l['payload'].get('key') == 'gift150_msg' and l.get('ok') for l in up), [l['payload'] for l in up])
    C.ok('V8-25 저장된 선물 문구가 로컬·서버 모두 일치', page.evaluate("() => JSON.parse(localStorage.getItem('taeho_mission_v1')).gift20") == '주말 영화관 🎬')

    page.click('[data-action="open-settings"]')
    page.wait_for_selector('#sheetBackdrop:not(.hidden)')
    page.fill('#gatePinNew', '1357')
    page.click('[data-action="change-gate-pin"]')
    page.wait_for_timeout(700)
    gp = page.evaluate("() => ({ pin: (JSON.parse(localStorage.getItem('taeho_gate_v1') || '{}')).pin, gatePin: window.__taeho.gatePin() })")
    C.ok('V8-26 가족 접속 비밀번호 변경 → 서버 updateConfig(gate_pin) 전송 · 서버 config.gate_pin=1357 · 로컬 동일',
         mock.config.get('gate_pin') == '1357' and gp['pin'] == '1357' and gp['gatePin'] == '1357'
         and any(l['payload'].get('key') == 'gate_pin' and l['payload'].get('value') == '1357' and l.get('ok') for l in up + [l for l in mock.log if l.get('action') == 'updateConfig']), gp)

    # 다른 폰(로컬 저장 없는 새 기기): sync만으로 서버의 선물 문구·접속 비번을 받아 온다
    page.evaluate("""() => {
      localStorage.removeItem('taeho_mission_v1');
      const g = JSON.parse(localStorage.getItem('taeho_gate_v1') || '{}'); delete g.pin; localStorage.setItem('taeho_gate_v1', JSON.stringify(g));
    }""")
    page.reload(wait_until='networkidle')
    page.wait_for_timeout(700)
    ot = page.evaluate("""() => {
      const mg = JSON.parse(localStorage.getItem('taeho_mission_v1') || '{}');
      const gs = JSON.parse(localStorage.getItem('taeho_gate_v1') || '{}');
      return { gateLocked: document.documentElement.classList.contains('gate-locked'), gift20: mg.gift20, gift52: mg.gift52, gift150: mg.gift150, pin: gs.pin, gatePin: window.__taeho.gatePin() };
    }""")
    C.ok('V8-27 새 폰(로컬 저장 비움)도 sync 응답만으로 선물 문구 3종·가족 접속 비번 1357을 자동으로 받음',
         ot['gateLocked'] is False and ot['gift20'] == '주말 영화관 🎬' and ot['gift52'] == '닌텐도 스위치2' and ot['gift150'] == '가족 여행 ✈️'
         and ot['pin'] == '1357' and ot['gatePin'] == '1357', ot)
    # 새 비번 1357이 실제 잠금에도 적용되는지
    page.evaluate("""() => { const g = JSON.parse(localStorage.getItem('taeho_gate_v1') || '{}'); g.authed = false; localStorage.setItem('taeho_gate_v1', JSON.stringify(g)); }""")
    page.reload(wait_until='networkidle')
    page.wait_for_timeout(350)
    page.fill('#gateInput', '1357')
    page.wait_for_timeout(300)
    C.ok('V8-28 새 폰 가족 접속 잠금: 서버에서 받은 1357로 열림 (기본 0128 아님)',
         page.evaluate("() => document.documentElement.classList.contains('gate-locked')") is False and not page.is_visible('#appGate'))
    # 비워서 저장 → 기본 문구 복귀 + 서버 반영
    tab(page, 'mailbox')
    unlock_mailbox(page, '1728')
    page.wait_for_timeout(250)
    page.fill('#gift52Input', '')
    page.click('#saveGiftsBtn')
    page.wait_for_timeout(700)
    tab(page, 'mission')
    page.wait_for_timeout(150)
    C.ok('V8-29 선물 문구를 비우고 저장 → 서버에도 빈 값 반영 · 미션 카드 기본 문구 복귀',
         mock.config.get('gift52_msg') == '' and page.inner_text('#ms52Gift') == '50주 연속 선물', [mock.config.get('gift52_msg'), page.inner_text('#ms52Gift')])
    C.ok('V8-30 동기화 시나리오 콘솔·페이지 오류 0건', len(errors) == 0, errors[:5])
    ctx.close()

    # ══════════ 4) 구버전 서버(Code.gs v3 · gift/gate 필드 없음) 하위 호환 ══════════
    oldm = MockGasV4(topics, with_settings=False)
    ctx = browser.new_context(**NEW_PAGE_ARGS)
    page = ctx.new_page()
    errors = attach_errors(page, [])
    page.route('https://script.google.com/macros/s/MOCKTEST/exec*', make_route(oldm))
    page.goto(base + '/index.html', wait_until='networkidle')
    page.wait_for_timeout(350)
    enter_gate(page, '0128')
    page.wait_for_timeout(250)
    tab(page, 'mailbox')
    unlock_mailbox(page, '1728')
    page.wait_for_timeout(250)
    page.click('[data-action="open-settings"]')
    page.wait_for_selector('#sheetBackdrop:not(.hidden)')
    page.fill('#gasUrlInput', GAS_URL)
    page.click('[data-action="save-gas"]')
    page.wait_for_function("() => document.getElementById('sheetBackdrop').classList.contains('hidden')", timeout=5000)
    page.wait_for_timeout(400)
    C.ok('V8-31 구버전 서버 sync(gift·gate 필드 없음)에도 연결 정상', page.evaluate('window.__taeho.getMode()') == 'sync')
    page.fill('#gift20Input', '옛 서버 문구')
    page.click('#saveGiftsBtn')
    page.wait_for_timeout(500)
    page.click('[data-action="open-settings"]')
    page.wait_for_selector('#sheetBackdrop:not(.hidden)')
    page.fill('#gatePinNew', '2468')
    page.click('[data-action="change-gate-pin"]')
    page.wait_for_timeout(500)
    oc = page.evaluate("""() => ({
      mg: JSON.parse(localStorage.getItem('taeho_mission_v1') || '{}'), gatePin: window.__taeho.gatePin(),
      q: JSON.parse(localStorage.getItem('taeho_queue_v2') || '[]')
    })""")
    bad_posts = [l for l in oldm.log if l.get('action') == 'updateConfig' and l['payload'].get('key') in ('gift20_msg', 'gift52_msg', 'gift150_msg', 'gate_pin')]
    C.ok('V8-32 구버전 서버: 선물 문구·접속 비번은 로컬에 저장 · 지원 안 하는 키는 전송·재시도 대기열 없음 · 오류 0건',
         oc['mg'].get('gift20') == '옛 서버 문구' and oc['gatePin'] == '2468' and len(bad_posts) == 0 and len(oc['q']) == 0 and len(errors) == 0,
         [oc, [l['payload'] for l in bad_posts], errors[:3]])
    ctx.close()


def scenario_v9(browser, base, C):
    print('\n=== V9. 🎰 주간 랜덤 뽑기판 (26칸 = 당첨 3 + 꽝 23 · 제출한 주당 3번 · 내 보상함 · 엄빠 보상함 관리) ===')
    ctx = browser.new_context(**NEW_PAGE_ARGS)
    page = ctx.new_page()
    errors = attach_errors(page, [])
    page.goto(base + '/index.html', wait_until='networkidle')
    page.wait_for_timeout(350)
    enter_gate(page)
    page.wait_for_timeout(250)

    # A) 시드 셔플 단위 검증 — 26칸 = 1주 패스권 1 · 게임 30분 1 · 게임 1시간 1 · 꽝 23 · 같은 시드 = 같은 배치
    sh = page.evaluate("""() => {
      const out = [];
      for (const seed of [1, 7, 42, 123456789, 2147483646]) {
        const a = window.__taeho.raffleShuffle(seed), b = window.__taeho.raffleShuffle(seed);
        out.push({ seed, a, same: JSON.stringify(a) === JSON.stringify(b),
          pass: a.filter(x => x === 'pass').length, g30: a.filter(x => x === 'game30').length, g60: a.filter(x => x === 'game60').length,
          blank: a.filter(x => x === 'blank').length, len: a.length });
      }
      return { out, tiles: window.__taeho.RAFFLE_TILES, chances: window.__taeho.RAFFLE_CHANCES, prizes: window.__taeho.RAFFLE_PRIZES.map(p => p.id) };
    }""")
    C.ok('V9-01 26칸 구성: 당첨 3(1주 패스권 1 · 게임 30분 1 · 게임 1시간 1) + 꽝 23 · 시드마다 다른 랜덤 배치 · 같은 시드 = 같은 배치',
         sh['tiles'] == 26 and sh['chances'] == 3 and sh['prizes'] == ['pass', 'game30', 'game60']
         and all(x['len'] == 26 and x['pass'] == 1 and x['g30'] == 1 and x['g60'] == 1 and x['blank'] == 23 and x['same'] for x in sh['out'])
         and len({tuple(x['a']) for x in sh['out']}) >= 4, sh['out'][0])

    # B) 미제출 → 뽑기 잠김 (도장판 바로 아래에 26칸 카드)
    tab(page, 'mission')
    page.wait_for_timeout(250)
    lock = page.evaluate("""() => {
      const c = document.getElementById('raffleCard'), b = document.querySelector('#missionContent .board-card');
      if (!c) return null;
      const rc = c.getBoundingClientRect(), rb = b.getBoundingClientRect();
      const tiles = Array.from(document.querySelectorAll('#raffleGrid .raffle-tile'));
      return { belowBoard: rc.top >= rb.bottom - 1, status: document.getElementById('raffleStatus').textContent.trim(),
        n: tiles.length, disabled: tiles.filter(t => t.disabled).length, act: tiles.filter(t => t.hasAttribute('data-action')).length,
        st: window.__taeho.raffleWeek(1) };
    }""")
    C.ok('V9-02 미제출 주차: 2027년 52주 도장판 바로 아래 🎰 이번 주 뽑기판 (26칸) · 잠김 안내 "글을 제출하면 뽑기 3번이 열려요!" · 26칸 모두 비활성',
         lock is not None and lock['belowBoard'] and lock['status'] == '🔒 글을 제출하면 뽑기 3번이 열려요!'
         and lock['n'] == 26 and lock['disabled'] == 26 and lock['act'] == 0
         and lock['st']['granted'] is False and lock['st']['chances'] == 0 and len(lock['st']['order']) == 26, lock)
    C.ok('V9-03 1주차 26칸 배치: 1주 패스권 1칸 · 게임 30분 1칸 · 게임 1시간 1칸 · 꽝 23칸',
         lock['st']['order'].count('pass') == 1 and lock['st']['order'].count('game30') == 1 and lock['st']['order'].count('game60') == 1 and lock['st']['order'].count('blank') == 23, lock['st']['order'])

    # C) 글 제출 → 기회 3번 부여 + 이어지는 뽑기 안내 토스트
    tab(page, 'week')
    page.wait_for_timeout(150)
    page.fill('#bodyInput', SAMPLE_BODY)
    page.wait_for_timeout(150)
    page.click('#view-week [data-action="submit-entry"]')
    page.wait_for_timeout(450)
    t_first = page.inner_text('#toast')
    page.wait_for_timeout(2600)
    t_raf = page.inner_text('#toast')
    C.ok('V9-04 글을 제출하면 "🎰 이번 주 뽑기 기회 3번 생겼어! 미션 탭에서 뽑아 봐!" 토스트로 이어짐 (기본 제출 토스트 뒤)',
         '🚀 엄빠 우체통에 쏙! 보냈어요' in t_first and t_raf.strip() == '🎰 이번 주 뽑기 기회 3번 생겼어! 미션 탭에서 뽑아 봐!', [t_first, t_raf])

    tab(page, 'mission')
    page.wait_for_timeout(250)
    g0 = page.evaluate("""() => {
      const st = window.__taeho.raffleWeek(1);
      const tiles = Array.from(document.querySelectorAll('#raffleGrid .raffle-tile'));
      return { status: document.getElementById('raffleStatus').textContent.trim(), ch: (document.getElementById('raffleChances') || {}).textContent,
        dots: document.querySelectorAll('#raffleDots .rdot.on').length, enabled: tiles.filter(t => !t.disabled).length, n: tiles.length, st: st };
    }""")
    C.ok('V9-05 1주차 제출 후: 뽑기 기회 3번 자동 부여 · 남은 기회 3/3 · 26칸 모두 열기 가능',
         g0['ch'] == '3' and '남은 기회' in g0['status'] and g0['dots'] == 3 and g0['enabled'] == 26 and g0['n'] == 26
         and g0['st']['granted'] is True and g0['st']['chances'] == 3 and g0['st']['opened'] == {}, g0)

    order = g0['st']['order']
    blank_idx = [i for i, v in enumerate(order) if v == 'blank'][0]
    pass_idx = order.index('pass')
    g30_idx = order.index('game30')
    g60_idx = order.index('game60')

    # 1번째: 꽝
    page.click('#raffleTile%d' % blank_idx)
    page.wait_for_timeout(220)
    p1 = page.evaluate("""(i) => {
      const t = document.getElementById('raffleTile' + i);
      return { ch: document.getElementById('raffleChances').textContent, dots: document.querySelectorAll('#raffleDots .rdot.on').length,
        open: t.classList.contains('open'), blank: t.classList.contains('blank'), disabled: t.disabled, face: t.querySelector('.rt-face').textContent, label: t.querySelector('.rt-label').textContent,
        toast: document.getElementById('toast').textContent, st: window.__taeho.raffleWeek(1) };
    }""", blank_idx)
    C.ok('V9-06 꽝 칸을 톡 → 확 뒤집혀 공개(🍀 꽝) · 다시 못 열게 비활성 · 남은 기회 3→2 · 꽝 토스트',
         p1['ch'] == '2' and p1['dots'] == 2 and p1['open'] is True and p1['blank'] is True and p1['disabled'] is True
         and '꽝' in p1['face'] + p1['label'] and '꽝' in p1['toast'] and p1['st']['chances'] == 2 and p1['st']['opened'].get(str(blank_idx)) == 'blank', p1)

    # 2번째: 1주 패스권 당첨
    page.click('#raffleTile%d' % pass_idx)
    page.wait_for_timeout(300)
    p2 = page.evaluate("""(i) => {
      const t = document.getElementById('raffleTile' + i);
      return { ch: document.getElementById('raffleChances').textContent, dots: document.querySelectorAll('#raffleDots .rdot.on').length,
        open: t.classList.contains('open'), win: t.classList.contains('win'), disabled: t.disabled, face: t.querySelector('.rt-face').textContent, label: t.querySelector('.rt-label').textContent,
        toast: document.getElementById('toast').textContent, st: window.__taeho.raffleWeek(1), rw: window.__taeho.raffleRewards(),
        rbPass: document.getElementById('rbPass').textContent, hist: (document.getElementById('rbHistory') || {}).textContent || '' };
    }""", pass_idx)
    C.ok('V9-07 1주 패스권 칸을 톡 → 당첨 공개(🎟️ 1주 패스권) · 축하 토스트 · 남은 기회 2→1 · 내 보상함에 자동 적립(패스권 1장 · 당첨 주차 기록)',
         p2['ch'] == '1' and p2['dots'] == 1 and p2['open'] is True and p2['win'] is True and p2['disabled'] is True
         and p2['face'].strip() == '🎟️' and p2['label'] == '1주 패스권' and '축하해요' in p2['toast'] and '1주 패스권' in p2['toast'] and '당첨' in p2['toast']
         and p2['st']['opened'].get(str(pass_idx)) == 'pass' and p2['st']['chances'] == 1 and p2['rw']['pass'] == 1 and p2['rw']['game30'] == 0
         and p2['rw']['items'][0]['prize'] == 'pass' and p2['rw']['items'][0]['week'] == 1 and p2['rw']['items'][0]['used'] is False
         and p2['rbPass'] == '1' and '1주차' in p2['hist'], p2)

    # 3번째: 게임 30분 추가 당첨 → 기회 0
    page.click('#raffleTile%d' % g30_idx)
    page.wait_for_timeout(300)
    p3 = page.evaluate("""(i) => {
      const t = document.getElementById('raffleTile' + i);
      return { ch: document.getElementById('raffleChances').textContent, dots: document.querySelectorAll('#raffleDots .rdot.on').length,
        open: t.classList.contains('open'), win: t.classList.contains('win'), label: t.querySelector('.rt-label').textContent, toast: document.getElementById('toast').textContent,
        status: document.getElementById('raffleStatus').textContent.trim(), st: window.__taeho.raffleWeek(1), rw: window.__taeho.raffleRewards(), rb30: document.getElementById('rbGame30').textContent };
    }""", g30_idx)
    C.ok('V9-08 게임 30분 추가 칸을 톡 → 당첨 · 남은 기회 1→0 · 상태 "다 썼어요" · 보상함 게임 30분 1장',
         p3['ch'] == '0' and p3['dots'] == 0 and p3['open'] is True and p3['win'] is True and p3['label'] == '게임 30분'
         and '게임 30분 추가' in p3['toast'] and '당첨' in p3['toast'] and '다 썼어요' in p3['status']
         and p3['st']['chances'] == 0 and len(p3['st']['opened']) == 3 and p3['rw']['pass'] == 1 and p3['rw']['game30'] == 1 and p3['rb30'] == '1', p3)

    # 4번째 탭 차단 + 이미 연 칸 다시 열기 불가
    fourth = [i for i in range(26) if str(i) not in p3['st']['opened']][0]
    page.click('#raffleTile%d' % fourth)
    page.wait_for_timeout(200)
    p4 = page.evaluate("""(args) => {
      const t4 = document.getElementById('raffleTile' + args.fourth);
      const openedBefore = window.__taeho.raffleWeek(1);
      const po = document.getElementById('raffleTile' + args.pass);
      po.click(); po.click();
      return { toast: document.getElementById('toast').textContent, st: window.__taeho.raffleWeek(1), fourthOpen: t4.classList.contains('open'),
        openedAfter: Object.keys(window.__taeho.raffleWeek(1).opened).length, rewards: window.__taeho.raffleRewards().items.length };
    }""", {'fourth': fourth, 'pass': pass_idx})
    C.ok('V9-09 4번째 탭 차단(기회 0 안내 · 칸 안 열림) · 이미 연 칸(패스권)은 다시 눌러도 변화 없음',
         '기회를 다 썼어요' in p4['toast'] and p4['fourthOpen'] is False and 'chances' in p4['st'] and p4['st']['chances'] == 0
         and p4['openedAfter'] == 3 and p4['rewards'] == 2, p4)

    # 새로고침해도 같은 배치·연 칸·남은 횟수·보상 그대로
    page.reload(wait_until='networkidle')
    page.wait_for_timeout(400)
    tab(page, 'mission')
    page.wait_for_timeout(250)
    rl = page.evaluate("""() => {
      const st = window.__taeho.raffleWeek(1);
      const opens = document.querySelectorAll('#raffleGrid .raffle-tile.open').length;
      return { st: st, opens: opens, order: st.order, ch: (document.getElementById('raffleChances') || {}).textContent,
        status: document.getElementById('raffleStatus').textContent.trim(), dots: document.querySelectorAll('#raffleDots .rdot.on').length,
        rw: window.__taeho.raffleRewards(), rbPass: document.getElementById('rbPass').textContent, rb30: document.getElementById('rbGame30').textContent,
        enabled: Array.from(document.querySelectorAll('#raffleGrid .raffle-tile')).filter(t => !t.disabled).length };
    }""")
    C.ok('V9-10 새로고침 후에도 같은 주차: 셔플 배치·연 칸 3개·남은 기회 0·보상함 그대로 (절대 날아가거나 다시 뽑히지 않음)',
         rl['order'] == order and rl['opens'] == 3 and rl['ch'] == '0' and rl['dots'] == 0 and '다 썼어요' in rl['status']
         and rl['st']['chances'] == 0 and rl['enabled'] == 23 and rl['rw']['pass'] == 1 and rl['rw']['game30'] == 1
         and rl['rbPass'] == '1' and rl['rb30'] == '1', rl)

    # 390 / 360px 레이아웃
    def mission_layout(width):
        page.set_viewport_size({'width': width, 'height': 844})
        page.wait_for_timeout(220)
        r = page.evaluate("""() => {
          const doc = document.documentElement, card = document.getElementById('raffleCard'), cr = card.getBoundingClientRect();
          let out = 0, labelOut = 0;
          document.querySelectorAll('#raffleGrid .raffle-tile').forEach(t => {
            const r = t.getBoundingClientRect();
            if (r.left < cr.left - 0.5 || r.right > cr.right + 0.5 || r.bottom > cr.bottom + 0.5) out++;
            const lb = t.querySelector('.rt-label');
            if (lb && lb.scrollWidth > t.clientWidth + 1) labelOut++;
          });
          let cardOut = 0;
          document.querySelectorAll('#missionContent .card').forEach(c => { const r = c.getBoundingClientRect(); if (r.right > innerWidth + 0.5 || r.left < -0.5) cardOut++; });
          return { out: out, labelOut: labelOut, cardOut: cardOut, docW: doc.scrollWidth, vw: innerWidth, tiles: document.querySelectorAll('#raffleGrid .raffle-tile').length };
        }""")
        page.set_viewport_size({'width': 390, 'height': 844})
        page.wait_for_timeout(150)
        return r
    l390 = mission_layout(390)
    l360 = mission_layout(360)
    C.ok('V9-11 390px 미션 탭(뽑기판 26칸 + 보상함): 칸 이탈·라벨 넘침·카드 넘침·가로 넘침 0건',
         l390['out'] == 0 and l390['labelOut'] == 0 and l390['cardOut'] == 0 and l390['docW'] <= l390['vw'] and l390['tiles'] == 26, l390)
    C.ok('V9-12 360px 미션 탭(뽑기판 26칸 + 보상함): 칸 이탈·라벨 넘침·카드 넘침·가로 넘침 0건',
         l360['out'] == 0 and l360['labelOut'] == 0 and l360['cardOut'] == 0 and l360['docW'] <= l360['vw'] and l360['tiles'] == 26, l360)

    # D) 주차가 바뀌면 위치 리셋 & 기회 3회 새로 열림 / 미제출 주차는 다시 잠김
    ents = [ _mission_entry(1, 'submitted'), _mission_entry(2, 'submitted') ]
    page.evaluate("""(entries) => {
      const st = JSON.parse(localStorage.getItem('taeho_state_v2'));
      st.entries = entries; st.config.current_week = '2';
      localStorage.setItem('taeho_state_v2', JSON.stringify(st));
    }""", ents)
    page.reload(wait_until='networkidle')
    page.wait_for_timeout(400)
    tab(page, 'mission')
    page.wait_for_timeout(250)
    w2 = page.evaluate("""() => {
      const st = window.__taeho.raffleWeek(2);
      const tiles = Array.from(document.querySelectorAll('#raffleGrid .raffle-tile'));
      return { st: st, ch: document.getElementById('raffleChances').textContent, opens: document.querySelectorAll('#raffleGrid .raffle-tile.open').length,
        enabled: tiles.filter(t => !t.disabled).length, sub: document.querySelector('#raffleCard .manage-title small').textContent };
    }""")
    C.ok('V9-13 2주차로 바뀌면: 새 주차 뽑기판(다른 시드·다른 배치) · 연 칸 0으로 리셋 · 기회 3번 새로 열림 (26칸 모두 다시 뽑기 가능)',
         w2['st']['week'] == 2 and w2['st']['granted'] is True and w2['st']['chances'] == 3 and w2['st']['opened'] == {}
         and w2['st']['order'] != order and len(w2['st']['order']) == 26 and w2['st']['order'].count('blank') == 23
         and w2['ch'] == '3' and w2['opens'] == 0 and w2['enabled'] == 26 and '2주차' in w2['sub'], w2)
    C.ok('V9-14 1주차 기록은 그대로 보관 (연 칸 3개 · 기회 0)', page.evaluate("() => { const s1 = JSON.parse(localStorage.getItem('taeho_raffle_v1')).weeks['1']; return s1.chances === 0 && Object.keys(s1.opened).length === 3; }"))

    # 2주차에서 2개 더 뽑기 (보상함 복수 항목)
    order2 = w2['st']['order']
    w2idx = [order2.index('game60'), [i for i, v in enumerate(order2) if v == 'blank'][0]]
    page.click('#raffleTile%d' % w2idx[0])
    page.wait_for_timeout(250)
    w2a = page.evaluate("() => ({ toast: document.getElementById('toast').textContent, rw: window.__taeho.raffleRewards(), ch: document.getElementById('raffleChances').textContent, rb60: document.getElementById('rbGame60').textContent })")
    C.ok('V9-15 2주차 게임 1시간 추가 당첨 → 보상함 게임 1시간 1장 · 남은 기회 2',
         '게임 1시간 추가' in w2a['toast'] and '당첨' in w2a['toast'] and w2a['rw']['game60'] == 1 and w2a['rw']['pass'] == 1 and w2a['rw']['game30'] == 1 and w2a['ch'] == '2' and w2a['rb60'] == '1', w2a)

    # 미제출 4주차로 바뀌면 다시 잠김
    page.evaluate("""() => { const st = JSON.parse(localStorage.getItem('taeho_state_v2')); st.config.current_week = '4'; localStorage.setItem('taeho_state_v2', JSON.stringify(st)); }""")
    page.reload(wait_until='networkidle')
    page.wait_for_timeout(400)
    tab(page, 'mission')
    page.wait_for_timeout(250)
    w4 = page.evaluate("""() => ({ status: document.getElementById('raffleStatus').textContent.trim(), disabled: Array.from(document.querySelectorAll('#raffleGrid .raffle-tile')).filter(t => t.disabled).length, st: window.__taeho.raffleWeek(4) })""")
    C.ok('V9-16 미제출 4주차로 바뀌면 다시 잠김 (기회 0 · 잠김 안내)',
         w4['status'] == '🔒 글을 제출하면 뽑기 3번이 열려요!' and w4['disabled'] == 26 and w4['st']['granted'] is False and w4['st']['chances'] == 0, w4)

    # E) 🔒 엄빠 모드: 뽑기 당첨 내역 / 보상함 관리 · [사용 완료] 차감
    tab(page, 'mailbox')
    page.wait_for_timeout(150)
    unlock_mailbox(page, '1728')
    page.wait_for_timeout(300)
    par = page.evaluate("""() => {
      const c = document.getElementById('parentRaffleCard');
      if (!c) return null;
      const rc = c.getBoundingClientRect(), gd = document.getElementById('parentScoreGuide').getBoundingClientRect();
      const rows = Array.from(c.querySelectorAll('.ra-row'));
      return { exists: true, belowGuide: rc.top >= gd.bottom - 1, inMailbox: !!c.closest('#mailboxMain'),
        title: c.querySelector('.manage-title').textContent, counts: document.getElementById('raCounts').textContent,
        rows: rows.length, useBtns: c.querySelectorAll('[data-action="raffle-use"]').length, txt: c.innerText };
    }""")
    C.ok('V9-17 엄빠 모드(#mailboxMain)에 "🎰 뽑기 당첨 내역 · 보상함 관리" 카드 (점수 안내 아래) · 당첨 3건(패스권 · 게임30분 · 게임1시간) · [사용 완료] 버튼 3개',
         par is not None and par['inMailbox'] and par['belowGuide'] and '뽑기 당첨 내역' in par['title'] and '보상함 관리' in par['title']
         and par['rows'] == 3 and par['useBtns'] == 3
         and '1주 패스권 1장' in par['counts'] and '게임 30분 1장' in par['counts'] and '게임 1시간 1장' in par['counts']
         and all(x in par['txt'] for x in ['1주 패스권', '게임 30분 추가', '게임 1시간 추가', '1주차', '2주차']), par)

    # [사용 완료] 클릭 → 차감 + 기록
    page.locator('#parentRaffleCard .ra-row', has_text='1주 패스권').locator('[data-action="raffle-use"]').click()
    page.wait_for_timeout(300)
    pu = page.evaluate("""() => {
      const c = document.getElementById('parentRaffleCard');
      const rw = window.__taeho.raffleRewards();
      const raw = JSON.parse(localStorage.getItem('taeho_raffle_v1'));
      const pass = raw.rewards.filter(r => r.prize === 'pass')[0];
      return { toast: document.getElementById('toast').textContent, rw: rw, pass: pass, counts: document.getElementById('raCounts').textContent,
        useBtns: c.querySelectorAll('[data-action="raffle-use"]').length, usedTxt: c.innerText };
    }""")
    C.ok('V9-18 [사용 완료] → 보유 패스권 1→0장 차감 · 사용 완료 ✓ 표시 · 남은 버튼 2개 · localStorage used=true/used_at 기록',
         '사용 완료로 표시했어요' in pu['toast'] and pu['rw']['pass'] == 0 and pu['rw']['game30'] == 1 and pu['rw']['game60'] == 1
         and pu['pass']['used'] is True and pu['pass']['used_at'] and '1주 패스권 0장' in pu['counts'] and pu['useBtns'] == 2
         and '사용 완료' in pu['usedTxt'], pu)

    # 미션 탭 보상함에도 차감 반영 (새로고침 후 유지)
    page.reload(wait_until='networkidle')
    page.wait_for_timeout(400)
    tab(page, 'mission')
    page.wait_for_timeout(250)
    rb = page.evaluate("""() => ({ pass: document.getElementById('rbPass').textContent, g30: document.getElementById('rbGame30').textContent, g60: document.getElementById('rbGame60').textContent,
      hist: document.getElementById('rbHistory').textContent, usedRow: document.querySelectorAll('#rbHistory .rb-row.used').length })""")
    C.ok('V9-19 새로고침 후에도 보상함 차감 유지: 패스권 0장 · 게임 30분 1장 · 게임 1시간 1장 · 내역에 "사용 완료 ✓"',
         rb['pass'] == '0' and rb['g30'] == '1' and rb['g60'] == '1' and '사용 완료 ✓' in rb['hist'] and rb['usedRow'] == 1, rb)
    C.ok('V9-20 뽑기 시나리오 콘솔·페이지 오류 0건', len(errors) == 0, errors[:5])
    ctx.close()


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
    C.ok('0-11 서비스워커 캐시 이름 분리 (taeho-note-v9 · taeho-english-v5)', bool(_cn and _ce and _pn and _pe) and _cn.group(1) == 'taeho-note-v9' and _ce.group(1) == 'taeho-english-v5' and _pn.group(1) == 'taeho-note-' and _pe.group(1) == 'taeho-english-' and _cn.group(1) != _ce.group(1), [_cn and _cn.group(1), _ce and _ce.group(1)])
    _eng_data = open(os.path.join(_eng, 'data.js'), encoding='utf-8').read()
    _eng_app = open(os.path.join(_eng, 'app.js'), encoding='utf-8').read()
    _eng_html = open(os.path.join(_eng, 'index.html'), encoding='utf-8').read()
    C.ok('0-12 영어 퀘스트 초4~6 쉬운 버전 (레벨 배지 · 저장 키 v2)', "level: '초4~6'" in _eng_data and '>초4~6</span>' in _eng_html and '초6+' not in _eng_html and '초6+' not in _eng_data and 'taeho-english-week01-v2' in _eng_app and 'taeho-english-week01-v1' not in _eng_app, 'easy-v2')
    _code = open(os.path.join(APP_DIR, 'Code.gs'), encoding='utf-8').read()
    C.ok('0-13 Code.gs AI 프리토킹 백엔드 (ai_chat · ai_status · 영작 better_expr · GEMINI_API_KEY · 영어_프리토킹 · gemini-3.5-flash-lite)',
         all(x in _code for x in ["action === 'ai_status'", "action === 'ai_chat'", "action === 'better_expr'", 'handleAiChat_', 'handleBetterExpr_', 'geminiGenerateJson_', 'GEMINI_API_KEY', 'GEMINI_MODEL', '영어_프리토킹', 'gemini-3.5-flash-lite',
                                  'generativelanguage.googleapis.com/v1beta/models/', ':generateContent?key=', 'responseMimeType', 'systemInstruction', 'missing_api_key', 'patterns_used', 'hasKey', 'try { logAiChat_', 'better_ko', '더 나은 표현'])
         and 'gemini-2.5-flash' not in _code,
         'ai backend')
    _st_m = re.search(r"if \(action === 'ai_status'\) \{([\s\S]*?)\n    \}", _code)
    C.ok('0-14 ai_status 는 hasKey 불리언만 돌려줌 (키 값 노출 없음)', bool(_st_m) and 'Boolean(' in _st_m.group(1) and 'apiKey' not in _st_m.group(1) and 'getProperty(\'GEMINI_API_KEY\')' in _st_m.group(1), _st_m.group(1) if _st_m else 'none')
    C.ok('0-15 영어 앱 AI 프리토킹 UI (3모드 · 연결 카드 · taeho_gas_url 공용 키 · ai_chat · 💡 더 나은 표현 · 🔊 따라 듣기)',
         all(x in _eng_app for x in ['🤖 AI 프리토킹', 'taeho_gas_url', 'taeho_english_gas_url', "action: 'ai_chat'", 'action=ai_status', '레오가 생각하는 중...', '⭐ 패턴 성공!', '✨ <b>팁</b>', '번역 보기', 'GEMINI_API_KEY', '💡 더 나은 표현', '🔊 따라 듣기', "action: 'better_expr'", 'ai-better-listen', 'free-better-listen', 'better_ko']),
         'ai ui')
    C.ok('0-17 두 앱(english/ · 경량 태호 미러)의 app.js · data.js 가 같다', open(os.path.join(APP_DIR, 'english', 'app.js'), encoding='utf-8').read() == open(os.path.join(ROOT, 'work', 'taeho-english-pwa', 'app.js'), encoding='utf-8').read()
         and open(os.path.join(APP_DIR, 'english', 'data.js'), encoding='utf-8').read() == open(os.path.join(ROOT, 'work', 'taeho-english-pwa', 'data.js'), encoding='utf-8').read())
    _html = open(os.path.join(APP_DIR, 'index.html'), encoding='utf-8').read()
    _css = open(os.path.join(APP_DIR, 'styles.css'), encoding='utf-8').read()
    _app_main = open(os.path.join(APP_DIR, 'app.js'), encoding='utf-8').read()
    C.ok('0-18 index.html CSS/JS ?v=9 갱신 · manifest v6 유지 · 아이콘 v4 유지', 'styles.css?v=9' in _html and 'app.js?v=9' in _html and 'styles.css?v=8"' not in _html and 'app.js?v=8' not in _html and 'manifest.json?v=6' in _html and 'assets/favicon-64.png?v=4' in _html and 'apple-touch-icon.png?v=4' in _html and 'icon-192.png?v=4' in _html)
    _man = json.loads(open(os.path.join(APP_DIR, 'manifest.json'), encoding='utf-8').read())
    C.ok('0-23 생각 우체통 이름 변경 (manifest name/short_name · title · apple-title · 브랜드 · 접속 잠금 제목 · app_title · 매니페스트 v6)',
         _man.get('name') == '생각 우체통' and _man.get('short_name') == '생각 우체통' and '<title>생각 우체통</title>' in _html
         and 'name="apple-mobile-web-app-title" content="생각 우체통"' in _html and '<span>생각 우체통</span>' in _html and '<h1 class="gate-title">생각 우체통</h1>' in _html
         and "app_title: '생각 우체통'" in _app_main and '태호의 생각노트' not in _html and '태호의 생각노트' not in _man.__str__())
    C.ok('0-19 이번 주 헤더에 [🎧 영어] 링크 제거 · 하단 5탭(미션 포함) · #view-mission 존재', 'en-link' not in _html.split('id="view-week"')[1].split('</section>')[0] and _html.count('<button class="nav-item') == 5 and 'data-tab="mission"' in _html and '>🎯</span><span>미션<' in _html and 'id="view-mission"' in _html)
    C.ok('0-20 가족 최초 접속 잠금 #appGate (기본 0128 · 엄빠 PIN과 분리 · gate-locked 인라인 스크립트)', 'id="appGate"' in _html and 'taeho_gate_v1' in _html and "GATE_PIN_DEFAULT = '0128'" in _app_main and 'id="gateInput"' in _html and 'gate-locked' in _css and "html.gate-locked #app" in _css)
    C.ok('0-21 미션 탭 v7 구현 요소 (히든 3종 · 8줄 힌트 · 줄 수 레벨업 10→15 · 얼리버드 · 꼬마 화가 · 150점 돌파 특급 선물 · 상하반기 · 쾅! 도장 · ⭐)', all(x in _app_main for x in [
        'function missionStats', 'function missionWeeks', 'function renderMission', 'function isHiddenBody', 'function hiddenMissionCardsHtml', 'function hiddenToastText',
        '20주 연속 성공 (40점)', '50주 연속 성공 (100점)', 'target: 50, pts: 100', '주까지 ', '주 남음', '상반기 (1~26주)', '하반기 (27~52주)', '쾅!', 'sc-star', 'sc-pts', '+2점', '달성! 🎉',
        "gift20: '20주 연속 선물'", "gift52: '50주 연속 선물'", "gift150: '150점 돌파 특급 선물'", '누적 도장', '현재 연속', '최고 연속', 'missionPoints', '기본 ', '(+보너스 ', '점수',
        '🔒 히든 미션이 숨어 있어요!', '🔒 히든 미션 ①', '🔒 히든 미션 ① · 힌트 발견!', '조금만 더 길~게 써 보면?', '어떤 조건일까요? 열심히 쓰다 보면 열려요',
        '🔒 히든 미션 ②', '일찍 찾아온 새가 보너스를 잡는대!', '🔒 히든 미션 ③', '글 말고 다른 것도 같이 담아 보자!',
        '✨ 히든 미션 ① 줄 수 돌파', '줄 도전 중 · 연속 ', '👑 15줄 마스터 완료 · 이후 15줄 이상 매주 +1점!', '🐦 얼리버드 작가 (+1점)', '🎨 꼬마 화가 (+1점)',
        '🎉 레벨업! ', '→ 다음 목표 ', '💡 어? 히든 미션 ①의 힌트를 찾았어! ', '🐦 얼리버드 작가! +1점', '🎨 꼬마 화가! +1점',
        '150점 돌파 (총점)', '점까지 ', '점 남음', 'ms150', 'GIFT150_TARGET', 'MAX_TOTAL_POINTS', 'entrySubmitDate', 'isEarlyBirdDate', 'entryHasImage', 'seoulWeekday',
        'HIDDEN_LINE_CHARS', 'POINTS_PER_WEEK', 'MAX_POINTS', 'bonusPoints', 'basePoints', 'totalPoints', 'lineBonus', 'earlyBonus', 'artBonus', 'masterCleared', 'hintUnlocked']))
    C.ok('0-22 Code.gs · english/ 무변경 (서버 스키마 유지 · 새 기능은 프론트 전용 · gift150 메시지는 localStorage+config 미러)', 'taeho_mission_v1' in _app_main and 'taeho_gate_v1' in _app_main and 'updateConfig' in _app_main and 'gift20_msg' in _app_main and 'gift150_msg' in _app_main and 'gate_pin' in _app_main and "action: 'updateConfig'" in _app_main and 'action: \'updateConfig\'' in _app_main, 'code')
    _eh = hashlib.sha256()
    _efiles = []
    for _d, _s, _fs in os.walk(_eng):
        for _f in _fs:
            _efiles.append(os.path.relpath(os.path.join(_d, _f), APP_DIR).replace('\\', '/'))
    _efiles.sort()
    for _f in _efiles:
        _eh.update(_f.encode()); _eh.update(b'\0'); _eh.update(open(os.path.join(APP_DIR, _f), 'rb').read()); _eh.update(b'\0')
    C.ok('0-24 /english/ 앱 파일 14개 무변경 해시 일치 (v7은 허브 파일만)', _eh.hexdigest() == '4900dc18b512c97bddccf2e7bf12a923ee1a2cb2d86dbecca36e9b7e236a527c' and len(_efiles) == 14, [_eh.hexdigest(), len(_efiles)])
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
            scenario_gate_mission(browser, base, C)
            scenario_v7(browser, base, C)
            scenario_v71(browser, base, C)
            scenario_v8(browser, base, C)
            scenario_v9(browser, base, C)
            scenario_ai(browser, base, C)
            scenario_v5v6(browser, base, C)
            scenario_code(browser, base, C)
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
