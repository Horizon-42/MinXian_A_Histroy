#!/usr/bin/env python3
"""把 00_总资料/人口 的两张表变成网站用的 web/population.js。只用标准库；数据有错就停下。"""
import csv, json, math, re, sys
from pathlib import Path
from mapgrid import DENSITY_MAX, RAMP
ROOT = Path(__file__).resolve().parent.parent; D = ROOT / '00_总资料/人口'
rows = lambda n: list(csv.DictReader(open(D / n, encoding='utf-8')))
num = lambda s: int(s) if s else None
bad, hist, last = [], [], -999
eras = set(re.findall(r"\bid:'([a-z-]+)'", (ROOT / 'web/data.js').read_text(encoding='utf-8')))
for r in rows('历代户口.csv'):
    y, hu, kou, n = int(r['年']), num(r['户']), num(r['口']), num(r['县数'])
    if y < last: bad.append(f'{r["年份写法"]}：年份没有按先后排')
    if eras and r['时代'] not in eras: bad.append(f'{r["年份写法"]}：时代代号 {r["时代"]} 不存在')
    if r['画法'] not in ('实', '均', '表'): bad.append(f'{r["年份写法"]}：画法只能填 实、均、表')
    if r['画法'] != '表' and not kou: bad.append(f'{r["年份写法"]}：要画的行必须有口数')
    if r['画法'] == '均' and not n: bad.append(f'{r["年份写法"]}：按县平均要填县数')
    if not r['出处'] or not r['链接'].startswith('https://'): bad.append(f'{r["年份写法"]}：缺出处或链接')
    last = y
    v = None if bad or r['画法'] == '表' else kou if r['画法'] == '实' else round(kou / n)
    hist.append([y, r['年份写法'], r['时代'], r['范围'], hu, kou, v, r['画法'] == '均', r['说明'], r['出处'], r['链接']])
towns = {r['乡镇']: [int(r['2010年普查']), int(r['2020年普查'])] for r in rows('乡镇人口.csv')}
borders = json.loads((ROOT / '00_总资料/人文图/底图/界线.json').read_text(encoding='utf-8'))['towns']
names, area = [t[0] for t in borders], sum(t[2] for t in borders)
if set(names) != set(towns): bad.append(f'乡镇名对不上：{set(names) ^ set(towns)}')
for i, y in enumerate((2010, 2020)):
    s = sum(t[i] for t in towns.values()); c = next((h[5] for h in hist if h[0] == y), None)
    if s != c: bad.append(f'{y} 年乡镇合计 {s}，与全县 {c} 不符')
# 历代密度：没有数字的朝代，按年份在前后两次数字之间取值（对数内插），只用来定颜色
hum = (ROOT / 'web/human.js').read_text(encoding='utf-8'); HUMAN = json.JSONDecoder().raw_decode(hum[hum.index('const HUMAN=') + 12:])[0]
cats = {r['类别'] for r in rows('推算权重.csv')}
def inside(x, y):                                                  # 点是否在今天的县界内
    for t in borders:
        for g in t[3]:
            c = False
            for (ax, ay), (bx, by) in zip(g, g[1:] + g[:1]):
                if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax: c = not c
            if c: return True
    return False
R = rows('历代密度.csv'); known = [(int(r['年']), int(r['人数']), r['时代']) for r in R if r['人数']]; density = {}
if [r['时代'] for r in R] != re.findall(r"\bid:'([a-z-]+)'", (ROOT / 'web/data.js').read_text(encoding='utf-8')): bad.append('历代密度.csv 的时代与网站不一致')
known = sorted(known + [(h[0], h[5], h[2]) for h in hist if h[0] == 1996])
for r in R:
    y, how, n = int(r['年']), r['算法'], num(r['人数'])
    if how not in ('不详', '借用', '记载', '折算', '推算', '普查'): bad.append(f'{r["时代"]}：算法不认识')
    if (how in ('不详', '推算')) == bool(n): bad.append(f'{r["时代"]}：人数与算法不符')
    ends = None
    if how == '推算':
        a, b = max(k for k in known if k[0] < y), min(k for k in known if k[0] > y); ends = [a, b]
        n = math.exp(math.log(a[1]) + (math.log(b[1]) - math.log(a[1])) * (y - a[0]) / (b[0] - a[0]))
    density[r['时代']] = [round(n / area, 1) if n else 1, how, num(r['人数']), r['说明'], ends]
    if how in ('记载', '折算', '推算'):                           # 有推算热力图的朝代：图名，和参与推算的地点
        img = f'density-{r["时代"]}.webp'
        if not (ROOT / 'web' / img).exists(): bad.append(f'缺 web/{img}，先跑 tools/prepare_history_density.py')
        density[r['时代']] += [img, [i for i, p in enumerate(HUMAN[r['时代']]['p']) if p[0] in cats and inside(p[2], p[3])]]
if bad: sys.exit('\n'.join(bad))
js = dict(ensure_ascii=False, separators=(',', ':'))
(ROOT / 'web/population.js').write_text('// 由 tools/build_population.py 生成，不要手改\nconst POPH=' + json.dumps(hist, **js) + ';\nconst POPT=' + json.dumps(towns, **js) + ';\nconst POPD=' + json.dumps(density, **js) + ';\nconst RAMP=' + json.dumps([DENSITY_MAX, RAMP], **js) + ';\n', encoding='utf-8')
print('历代', len(hist), '条，其中画在图上', sum(h[6] is not None for h in hist), '条；乡镇', len(towns))
