#!/usr/bin/env python3
"""把 Markdown 传记生成网页数据 web/people.js 和 web/people-count.js。
原传：各卷 02_人物小传/史书原传/*.md    近人记述：各卷 02_人物小传/近人记述/*.md
新撰：各卷 03_正文/*.md（文件头写了“上线: 是”才会出现）
需要：pip install opencc-python-reimplemented==0.1.7"""
import json, pathlib, re, sys
from opencc import OpenCC

ROOT = pathlib.Path(__file__).resolve().parent.parent
IDS = 'prehistory pre-qin qin han three-kingdoms northern sui tang tibet song jin yuan ming qing republic today'.split()
cc = OpenCC('t2s')

def read(path):
    m = re.match(r'---\n(.*?)\n---\n(.*)', path.read_text(encoding='utf-8'), re.S)
    if not m: return None
    head = dict(re.split(r'[:：]\s*', l, maxsplit=1) for l in m[1].splitlines() if re.search('[:：]', l))
    if head.get('上线', '').strip() != '是': return None
    if not head.get('人名', '').strip(): sys.exit(f'{path}: 缺少“人名”')
    body, zan = [], []
    for p in re.split(r'\n\s*\n|\n>\s*\n', m[2]):
        p = p.strip()
        if not p or p.startswith(('#', '<!--')): continue
        if p == '---': break                      # 分隔线以下是史实对照，不上网页
        (zan if p.startswith('>') else body).append(re.sub(r'\n>?\s*', '', p.lstrip('> ')))
    if not body: sys.exit(f'{path}: 没有正文')
    return head, body, zan

def simp(x):
    return [cc.convert(i) for i in x] if isinstance(x, list) else cc.convert(x).replace('「', '“').replace('」', '”').replace('『', '‘').replace('』', '’')

out = []
for kind, sub in (('old', '02_人物小传/史书原传'), ('near', '02_人物小传/近人记述'), ('new', '03_正文')):
    for era, d in zip(IDS, sorted(p for p in ROOT.iterdir() if re.match(r'\d\d_', p.name) and p.name[:2] != '00')):
        for f in sorted((d / sub).glob('*.md')):
            r = read(f)
            if not r: continue
            h, body, zan = r
            e = dict(kind=kind, era=era, name=h['人名'], rel=h.get('与岷县', ''), url=h.get('链接', ''))
            if kind != 'new':
                e |= dict(title=h['原题'], book=h['出处'], scan=h['底本'] == '影印辨读', base=h['底本'], body=body, zan=zan,
                          sbook=simp(h['出处']), sbody=[simp(p) for p in body], szan=[simp(p) for p in zan])
            else:
                e |= dict(title=h['人名'], book=h.get('文体', ''), scan=False, body=body, zan=zan)
            out.append(e)
keys = [(e['kind'], e['era'], e['name']) for e in out]
if len(set(keys)) != len(keys): sys.exit('同一时代有重名的传')
count = {}
for e in out: count.setdefault(e['era'], {'old': 0, 'near': 0, 'new': 0})[e['kind']] += 1
J = lambda v: json.dumps(v, ensure_ascii=False, separators=(',', ':'))
(ROOT / 'web/people.js').write_text('const PEOPLE=' + J(out) + ';\n', encoding='utf-8')
(ROOT / 'web/people-count.js').write_text('const PCOUNT=' + J(count) + ';\n', encoding='utf-8')
print(f'{len(out)} 篇', J(count))
