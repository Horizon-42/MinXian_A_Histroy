#!/usr/bin/env python3
"""由 00_总资料/人文图/*.csv 生成 web/human.js 和 校核表.md。只用标准库。

用法：python3 tools/build_maps.py        （约半分钟）
做法见 00_总资料/人文图/方法.md。
"""
import csv, gzip, heapq, json, math, struct, sys
from collections import defaultdict
from pathlib import Path
from mapgrid import GX0, GY0, H, KM, NX, NY, STEP, W, xy

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / '00_总资料/人文图'
SEAT = {'岷阳镇': (104.0342, 34.4394)}   # 乡镇驻地：同名地点取今地名.json，查不到的写在这里
LI = .576   # 清代一里合公里
errors = []
rows = lambda f: list(csv.DictReader(open(D / f, encoding='utf-8')))

# ---------- 底图 ----------
raw = gzip.decompress((D / '底图/高程.bin.gz').read_bytes())
dem = struct.unpack(f'<{NX * NY}h', raw)
today = json.loads((D / '底图/今路.json').read_text())
cell = lambda x, y: (min(NX - 1, max(0, round((x - GX0) / STEP))), min(NY - 1, max(0, round((y - GY0) / STEP))))
near_road = bytearray(NX * NY)
for cls, ref, name, p in today:
    if cls in ('motorway', 'rail'): continue            # 高速、铁路多走隧道，不能代表旧路
    for (ax, ay), (bx, by) in zip(p, p[1:]):
        n = max(1, int(math.hypot(bx - ax, by - ay) / STEP * 2))
        for k in range(n + 1):
            i, j = cell(ax + (bx - ax) * k / n, ay + (by - ay) * k / n); near_road[j * NX + i] = 1

def walk(a, b):
    """两点之间最省力的走法：坡越陡越费力；今天仍有公路的河谷略占便宜。A* 搜索。"""
    s, t = cell(*a), cell(*b); S, T = s[1] * NX + s[0], t[1] * NX + t[0]
    km = STEP * KM; best = {S: 0}; prev = {}; ROADK = .6
    h = lambda q: math.hypot(q % NX - t[0], q // NX - t[1]) * km * ROADK
    heap = [(h(S), S)]; done = set()
    while heap:
        _, q = heapq.heappop(heap)
        if q == T: break
        if q in done: continue
        done.add(q); i, j = q % NX, q // NX; g = best[q]
        for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1), (1, 2), (2, 1), (-1, 2), (-2, 1), (1, -2), (2, -1), (-1, -2), (-2, -1)):
            x, y = i + di, j + dj
            if not (0 <= x < NX and 0 <= y < NY): continue
            r = y * NX + x; L = math.hypot(di, dj) * km; slope = abs(dem[r] - dem[q]) / (L * 1000)
            c = g + L * (1 + 5 * slope + 40 * slope * slope) * (ROADK if near_road[r] and near_road[q] else 1)
            if c < best.get(r, 1e18): best[r] = c; prev[r] = q; heapq.heappush(heap, (c + h(r), r))
    o = [T]
    while o[-1] != S: o.append(prev[o[-1]])
    p = [(GX0 + q % NX * STEP, GY0 + q // NX * STEP) for q in reversed(o)]
    p[0], p[-1] = a, b
    return p

def smooth(p):
    for _ in range(2):
        p = [p[0]] + [((a[0] + 2 * b[0] + c[0]) / 4, (a[1] + 2 * b[1] + c[1]) / 4) for a, b, c in zip(p, p[1:], p[2:])] + [p[-1]]
    return p

length = lambda p: sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(p, p[1:])) * KM
def along(p, f):
    """折线上从起点算起占比 f 处的点，以及从哪一段断开。"""
    want = length(p) * f / KM
    for i, (a, b) in enumerate(zip(p, p[1:])):
        d = math.hypot(b[0] - a[0], b[1] - a[1])
        if want <= d: k = want / d if d else 0; return (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k), i
        want -= d
    return p[-1], len(p) - 2

# ---------- 地点与路线 ----------
P = {r['地点']: xy(float(r['经度']), float(r['纬度'])) for r in rows('地点.csv')}
fixed = set(P)
routes, guess = defaultdict(list), set()    # guess：“约N”是估的里数，只用来排站，不进校核表
for r in rows('路程.csv'):
    li = r['距上站里']
    if li.startswith('约'): guess.add((r['路线'], r['站'])); li = li[1:]
    routes[r['路线']].append((r['站'], float(li) if li else None))
geom, checks, cache = {}, [], {}   # geom[路线] = [(站, 从上一站来的折线)]

for name, st in routes.items():
    if st[0][0] not in fixed or st[-1][0] not in fixed: errors.append(f'{name} 的首尾两站都要在 地点.csv 里有坐标'); continue
    legs = [(st[0][0], [P[st[0][0]]])]; i = 0
    while i < len(st) - 1:
        j = i + 1
        while st[j][0] not in fixed: j += 1
        a, b = st[i][0], st[j][0]
        path = cache.get((a, b)) or smooth(walk(P[a], P[b])); cache[a, b] = path
        lis = [st[k][1] for k in range(i + 1, j + 1)]
        if None in lis and j > i + 1: errors.append(f'{name}：{a} 到 {b} 之间有推算的站，里数不能空')
        km = length(path)
        if None not in lis:
            s = sum(lis)
            if not any((name, st[k][0]) in guess for k in range(i + 1, j + 1)): checks.append((name, a, b, s, km, km / s / LI))
            c = 0; prev_i, prev_pt = -1, path[0]
            for k in range(i + 1, j + 1):
                c += lis[k - i - 1]; pt, ix = along(path, c / s)
                legs.append((st[k][0], [prev_pt] + path[prev_i + 1:ix + 1] + [pt])); prev_i, prev_pt = ix, pt
                P.setdefault(st[k][0], pt)
        else:
            legs.append((b, path))
        i = j
    geom[name] = legs

def at(name, li):
    """路线上离起点 li 里的地方。"""
    legs, d = geom[name], dict(routes[name]); c = 0
    for s, p in legs[1:]:
        l = d[s]
        if l is None: continue
        if li <= c + l: return along(p, (li - c) / l)[0]
        c += l
    raise ValueError(f'{name} 没有 {li} 里那么长')

def place(s):
    if s in P: return P[s]
    if '@' in s: n, li = s.split('@'); return at(n, float(li))
    if ';' in s: return xy(*map(float, s.split(';')))
    raise KeyError(s)

def rdp(p, t=.5):
    if len(p) < 3: return p
    (ax, ay), (bx, by) = p[0], p[-1]; L = math.hypot(bx - ax, by - ay)
    d = [abs((bx - ax) * (ay - y) - (ax - x) * (by - ay)) / L if L > 1e-9 else math.hypot(x - ax, y - ay) for x, y in p]
    m = max(range(len(p)), key=d.__getitem__)
    return [p[0], p[-1]] if d[m] < t else rdp(p[:m + 1], t)[:-1] + rdp(p[m:], t)
def chaikin(p, n=2):
    """削角，让折线变圆顺。"""
    for _ in range(n):
        q = [p[0]]
        for a, b in zip(p, p[1:]): q += [(a[0] * .75 + b[0] * .25, a[1] * .75 + b[1] * .25), (a[0] * .25 + b[0] * .75, a[1] * .25 + b[1] * .75)]
        p = q + [p[-1]]
    return p
num = lambda v: f'{v:.1f}'.rstrip('0').rstrip('.')
path_d = lambda p: 'M' + ' '.join(f'{num(a)},{num(b)}' for a, b in p)

def road_paths(spec):
    out = []
    for part in spec.split('+'):
        n, _, cut = part.partition(':'); legs = geom[n]
        if cut:
            a, b = cut.split('>'); ns = [s for s, _ in legs]; legs = legs[ns.index(a):ns.index(b) + 1]; legs = [(legs[0][0], [P[legs[0][0]]])] + legs[1:]
        p = []
        for _, q in legs: p += q if not p else q[1:]
        out.append(rdp(chaikin(rdp(p, .9)), .15))
    return out

# ---------- 出处 ----------
SRC = {r['代号']: (r['书名'], r['链接']) for r in rows('出处.csv')}
used = {}
def source(s):
    out = []
    for c in s.split(';'):
        code = c.rstrip('0123456789'); page = c[len(code):]
        if code not in SRC: errors.append(f'出处代号 {c} 不在 出处.csv 里'); continue
        t, u = SRC[code]
        if ('#' in t) != bool(page): errors.append(f'出处 {c} 的页码不对')
        used.setdefault(c, [t.replace('#', page), u.replace('#', page)]); out.append(c)
    return out

ERA = ['prehistory', 'pre-qin', 'qin', 'han', 'three-kingdoms', 'northern', 'sui', 'tang', 'tibet', 'song', 'jin', 'yuan', 'ming', 'qing', 'republic', 'today']
CATS = {'治所', '邻治', '官署', '驿站', '递运所', '递铺', '关寨', '集镇', '桥渡', '车站', '遗址', '族地', '寺院'}
KINDS = {'公路', '驿路', '大路', '小路'}
H_ = {e: {'t': '', 'p': [], 'r': []} for e in ERA}
for r in rows('各代说明.csv'): H_[r['时代']]['t'] = r['说明']
for r in rows('图层.csv'):
    try: x, y = place(r['地点'])
    except Exception as e: errors.append(f"图层 {r['时代']} {r['名称']}：地点 {r['地点']} 找不到"); continue
    if r['类别'] not in CATS or r['时代'] not in H_ or r['把握'] not in '实约' or None in r: errors.append(f'图层这一行有误：{r}'); continue
    H_[r['时代']]['p'].append([r['类别'], r['名称'], round(x, 1), round(y, 1), int(r['把握'] == '约'), r['说明'], source(r['出处'])])
for r in rows('道路.csv'):
    if r['类别'] not in KINDS or None in r: errors.append(f'道路这一行有误：{r}'); continue
    try: ps = road_paths(r['路线段'])
    except Exception as e: errors.append(f"道路 {r['时代']} {r['名称']}：{e!r}"); continue
    ends = []                                           # 路的去向，写在它离开图面的地方
    for txt, q in zip(r['去向'].split(';'), ps):
        if txt: inn = [a for a in q if 0 <= a[0] <= W and 0 <= a[1] <= H]; ends.append([txt, round(inn[-1][0]), round(inn[-1][1])])
    H_[r['时代']]['r'].append([r['类别'], r['名称'], ''.join(map(path_d, ps)), r['说明'], source(r['出处']), ends])

# ---------- 乡镇：边界、面积，以及历代落在这片地方的地名 ----------
def inside(x, y, ring):
    c = False
    for (ax, ay), (bx, by) in zip(ring, ring[1:]):
        if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax: c = not c
    return c
border = json.loads((D / '底图/界线.json').read_text()); places = {n: (a, b) for n, k, a, b in json.loads((D / '底图/今地名.json').read_text()) if k == 'town'}
towns = []
for n, tone, area, rings in border['towns']:
    lon, lat = SEAT.get(n) or places[n]; x, y = xy(lon, lat); hist = {}
    for e in ERA[-2::-1]:
        for i, p in enumerate(H_[e]['p']):
            if any(inside(p[2], p[3], g) for g in rings): hist.setdefault(e, []).append([p[1], i])
    cx, cy = P['县政府']; far = math.hypot(x - cx, y - cy) * KM
    towns.append([n, round(x, 1), round(y, 1), tone, area, round(far), ''.join(path_d(rdp(g, .4)) + 'Z' for g in rings), hist])
# 河名顺着拉平后的河道写，弯太多字会挤在一起
river_names = {n: path_d(rdp(chaikin(rdp(p if p[0][0] < p[-1][0] else p[::-1], 14), 3), .3)) for n, p in border['rivers'].items() if n in ('岷江', '迭藏河', '漳河', '榜沙河', '耳阳河', '燕子河', '龙川河', '白龙江')}
near = ''.join(path_d(rdp(p, .8)) for p in border['near'])

# ---------- 今天的路 ----------
NAME = {'motorway': '高速公路', 'trunk': '国道', 'primary': '省道', 'secondary': '县道', 'tertiary': '乡道', 'rail': '铁路'}
now, ref = defaultdict(str), defaultdict(list)
for cls, rf, name, p in today:
    if cls not in NAME or not any(-5 < a < W + 5 and -5 < b < H + 5 for a, b in p): continue
    now[NAME[cls]] += path_d(rdp(p, .5))
    if rf and cls in ('motorway', 'trunk', 'primary'):
        ref[rf.split(';')[0].split(' ')[0]] += [q for q in p if 30 < q[0] < W - 30 and 30 < q[1] < H - 30]
shields = []
for k, p in sorted(ref.items()):
    if len(p) < 12: continue
    n = 0
    for f in (.5, .2, .8, .35, .65, .1, .9, .05, .95):
        q = p[int(len(p) * f)]
        if n < (2 if len(p) > 150 else 1) and all(math.hypot(q[0] - s[1], q[1] - s[2]) > (200 if s[0] == k else 45) for s in shields): shields.append([k, *q]); n += 1

uniq = {(a, b, s): k for _, a, b, s, _, k in checks}
fit = sum(.7 <= k <= 1.4 for k in uniq.values())
if errors: sys.exit('有错，没有生成：\n' + '\n'.join(dict.fromkeys(errors)))
js = dict(ensure_ascii=False, separators=(',', ':'))
(ROOT / 'web/human.js').write_text('// 由 tools/build_maps.py 从 00_总资料/人文图/*.csv 生成，不要手改\nconst HUMAN=' + json.dumps(H_, **js) + ';\nconst HFIT=' + json.dumps([fit, len(uniq)]) + ';\nconst HSRC=' + json.dumps(used, **js) + ';\nconst TOWNS=' + json.dumps(towns, **js) + ';\nconst LAND=' + json.dumps(dict(near=near, rivers=river_names), **js) + ';\nconst NOW=' + json.dumps(dict(roads=now, refs=shields), **js) + ';\n', encoding='utf-8')

# ---------- 校核表 ----------
t = ['# 里程校核表', '', '由 `tools/build_maps.py` 生成，不要手改。', '', '把志书里数同图上推算路线的长度对比。清代一里按 0.576 公里算；“比值”是图上长度除以志书里数折合的长度。', '',
     '0.7—1.4 算相合。偏离较大的，可能是里数抄错、地名定错，或者走了另一条谷，值得回头查。', '', '| 路线 | 从 | 到 | 志书里数 | 合公里 | 图上公里 | 比值 | |', '|---|---|---|--:|--:|--:|--:|---|']
seen = set()
for n, a, b, s, km, k in checks:
    if (a, b, s) in seen: continue
    seen.add((a, b, s)); t.append(f"| {n} | {a} | {b} | {s:g} | {s * LI:.1f} | {km:.1f} | {k:.2f} | {'' if .7 <= k <= 1.4 else '⚠️ 待查'} |")
(D / '校核表.md').write_text('\n'.join(t) + '\n', encoding='utf-8')
print('点', sum(len(v['p']) for v in H_.values()), '路', sum(len(v['r']) for v in H_.values()), '待查里程', sum('⚠️' in l for l in t), 'human.js', (ROOT / 'web/human.js').stat().st_size // 1024, 'KB')
