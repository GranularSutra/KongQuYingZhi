#!/usr/bin/env python3
"""网页服务：把 指针内核.py 直接跑在浏览器后面（同一套代码），并带耗时统计。

运行：
    python3 网页服务.py            # 默认 http://127.0.0.1:8765
    python3 网页服务.py 9000       # 指定端口

接口：
    POST /parse  {"text": "..."}              → 切词、标注、命中、读法 + 耗时
    POST /ask    {"text": "...", "q": "..."}  → 材料入库后回答 + 耗时
    GET  /stats                                → 词库加载耗时、累计次数、平均

口径：服务端只算内核计算时间（不含网络往返），页面另显示含往返的墙钟时间。
"""
import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import importlib.util

spec = importlib.util.spec_from_file_location('内核', os.path.join(HERE, '指针内核.py'))
k = importlib.util.module_from_spec(spec)
spec.loader.exec_module(k)

T0 = time.perf_counter()
LEX = k.build_lexicon(os.path.join(HERE, '词库_清洗版.csv'))
LOAD_MS = (time.perf_counter() - T0) * 1000.0

STAT = {'parse': {'n': 0, 'total': 0.0, 'min': None, 'max': None},
        'ask': {'n': 0, 'total': 0.0, 'min': None, 'max': None}}


def record(kind, ms):
    s = STAT[kind]
    s['n'] += 1
    s['total'] += ms
    s['min'] = ms if s['min'] is None else min(s['min'], ms)
    s['max'] = ms if s['max'] is None else max(s['max'], ms)
    avg = s['total'] / s['n']
    return {'ms': round(ms, 3), 'n': s['n'], 'avg_ms': round(avg, 3),
            'min_ms': round(s['min'], 3), 'max_ms': round(s['max'], 3),
            'per_sec': round(1000.0 / avg, 1) if avg else 0}


def parse(text: str):
    t0 = time.perf_counter()
    st = k.Store(LEX)
    st.add_text(text, '输入')
    t_tok = (time.perf_counter() - t0) * 1000.0
    out = []
    for e in st.entries:
        toks = []
        for t in e.tokens:
            toks.append({
                'w': t['w'],
                'tags': t['tags'],
                'roles': t['roles'],
                'unknown': t['unknown'],
                'amb': t.get('amb', False),
                'senses': t.get('senses', []),
                'cuts': t.get('cuts', []),
                'in_lex': LEX.has(t['w']),
            })
        facts = []
        for f in k.interpret_with_cuts(e, st):
            facts.append({'subj': f.subj, 'rel': f.rel, 'obj': f.obj, 'topic': f.topic,
                          'cond': f.cond, 'neg': f.neg, 'quant': f.quant,
                          'deg': f.deg, 'deg_pos': f.deg_pos, 'mode': f.mode,
                          'reading': f.reading})
        out.append({'text': e.text, 'tokens': toks, 'facts': facts,
                    'patterns': e.patterns[:6]})
    ms = (time.perf_counter() - t0) * 1000.0
    perf = record('parse', ms)
    perf['tokenize_ms'] = round(t_tok, 3)
    perf['read_ms'] = round(ms - t_tok, 3)
    return {'ok': True, 'entries': out, 'stats': st.stats(), 'perf': perf}


def ask(text: str, q: str):
    t0 = time.perf_counter()
    st = k.Store(LEX)
    if text.strip():
        st.add_text(text, '材料')
    t_load = (time.perf_counter() - t0) * 1000.0
    ctx = k.SessionCtx()
    a = k.answer(st, q, ctx=ctx)
    ms = (time.perf_counter() - t0) * 1000.0
    perf = record('ask', ms)
    perf['load_ms'] = round(t_load, 3)
    perf['answer_ms'] = round(ms - t_load, 3)
    return {'ok': True, 'answer': a, 'perf': perf}


PAGE = os.path.join(HERE, '网页.html')


def stats():
    def pack(s):
        return {'n': s['n'],
                'avg_ms': round(s['total'] / s['n'], 3) if s['n'] else 0,
                'min_ms': round(s['min'], 3) if s['min'] is not None else 0,
                'max_ms': round(s['max'], 3) if s['max'] is not None else 0}
    return {'ok': True, 'load_ms': round(LOAD_MS, 3), 'words': len(LEX.tags),
            'parse': pack(STAT['parse']), 'ask': pack(STAT['ask'])}


class H(BaseHTTPRequestHandler):
    def _send(self, code, body: bytes, ctype: str):
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split('?')[0]
        if path in ('/', '/index.html'):
            with open(PAGE, encoding='utf-8') as fh:
                self._send(200, fh.read().encode(), 'text/html; charset=utf-8')
        elif path == '/stats':
            self._send(200, json.dumps(stats(), ensure_ascii=False).encode(),
                       'application/json; charset=utf-8')
        else:
            self._send(404, b'not found', 'text/plain')

    def do_POST(self):
        try:
            n = int(self.headers.get('Content-Length') or 0)
            data = json.loads(self.rfile.read(n) or b'{}')
        except Exception as e:
            self._send(400, json.dumps({'ok': False, 'err': str(e)}).encode(), 'application/json')
            return
        try:
            if self.path.startswith('/parse'):
                res = parse(data.get('text', ''))
            elif self.path.startswith('/ask'):
                res = ask(data.get('text', ''), data.get('q', ''))
            else:
                res = {'ok': False, 'err': 'unknown path'}
        except Exception as e:
            res = {'ok': False, 'err': '%s: %s' % (type(e).__name__, e)}
        self._send(200, json.dumps(res, ensure_ascii=False).encode(), 'application/json; charset=utf-8')

    def log_message(self, *a):
        pass


if __name__ == '__main__':
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    print('词库加载：%d 词，%.1f ms' % (len(LEX.tags), LOAD_MS))
    print('打开 http://127.0.0.1:%d/' % port)
    ThreadingHTTPServer(('127.0.0.1', port), H).serve_forever()
