#!/usr/bin/env python3
"""准备乡镇边界、邻县界线、河名和地形浮雕（平时不用跑）。

用法：python3 tools/prepare_borders.py 缓存目录      先跑过 prepare_basemap.py，瓦片才齐
需要：numpy、Pillow、网络。产出：底图/界线.json、web/geo.js、web/relief.jpg、web/relief-hi.jpg
"""
import json, math, sys, urllib.parse, urllib.request
from collections import Counter
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from mapgrid import H, KM, W, canvas_to_merc, xy

ROOT = Path(__file__).resolve().parent.parent
cache = Path(sys.argv[1])
TOWN = {21494605: '岷阳镇', 21494594: '禾驮镇', 11897412: '闾井镇', 21494595: '麻子川镇', 21494591: '申都乡', 21494596: '寺沟镇', 11897413: '锁龙乡', 21494598: '蒲麻镇', 21494600: '茶埠镇',
        21494603: '梅川镇', 21494593: '维新镇', 21494604: '西寨镇', 21494592: '秦许乡', 21494601: '十里镇', 21494602: '西江镇', 21494597: '清水镇', 21494599: '中寨镇', 11897414: '马坞镇'}
COUNTY = [2693952, 2693953, 2693954, 2697236, 2697239, 2697475, 2701704, 2701705, 2701708]
Q = {'towns': f"relation(id:{','.join(map(str, TOWN))});out body;way(r);out geom;",
     'counties': f"relation(id:{','.join(map(str, COUNTY))});out tags;way(r)(34.0,103.55,34.9,105.1);out geom;",
     'rivers': 'way[waterway=river](33.98,103.55,34.9,105.1);out tags geom;'}

def load(k):
    f = cache / f'{k}.json'
    if not f.exists():
        r = urllib.request.Request('https://overpass.kumi.systems/api/interpreter', data=urllib.parse.urlencode({'data': '[out:json][timeout:60];' + Q[k]}).encode(), headers={'User-Agent': 'Mozilla/5.0'})
        f.write_bytes(urllib.request.urlopen(r, timeout=90).read())
    return json.loads(f.read_text())['elements']

def rdp(p, t):
    keep = {0, len(p) - 1}; todo = [(0, len(p) - 1)]
    while todo:
        a, b = todo.pop()
        if b - a < 2: continue
        (ax, ay), (bx, by) = p[a], p[b]; L = math.hypot(bx - ax, by - ay)
        d = [abs((bx - ax) * (ay - y) - (ax - x) * (by - ay)) / L if L > 1e-9 else math.hypot(x - ax, y - ay) for x, y in p[a + 1:b]]
        m = max(range(len(d)), key=d.__getitem__)
        if d[m] >= t: m += a + 1; keep.add(m); todo += [(a, m), (m, b)]
    return [p[i] for i in sorted(keep)]

def line(e, t): return [(round(a, 1), round(b, 1)) for a, b in rdp([xy(g['lon'], g['lat']) for g in e['geometry'] if g], t)]

def rings(parts):
    """把首尾相接的线段拼成环。"""
    parts = [list(p) for p in parts]; out = []
    while parts:
        r = parts.pop(0)
        while r[0] != r[-1]:
            for i, p in enumerate(parts):
                if p[0] == r[-1]: r += p[1:]; break
                if p[-1] == r[-1]: r += p[-2::-1]; break
            else: raise SystemExit('边界没有闭合')
            parts.pop(i)
        out.append(r)
    return out

el = load('towns'); ways = {e['id']: line(e, .45) for e in el if e['type'] == 'way'}
rel = {e['id']: [m['ref'] for m in e['members'] if m['type'] == 'way'] for e in el if e['type'] == 'relation'}
area = lambda r: abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(r, r[1:]))) / 2 * KM * KM
towns = {TOWN[i]: rings([ways[w] for w in ws]) for i, ws in rel.items()}
use = Counter(w for ws in rel.values() for w in ws)
county = rings([ways[w] for w, n in use.items() if n == 1])
near = [line(e, .8) for e in load('counties') if e['type'] == 'way' and e['id'] not in ways]
# 相邻乡镇用不同深浅：0—3
nb = {a: {b for b in rel if b != a and set(rel[a]) & set(rel[b])} for a in rel}; tone = {}
for a in sorted(rel, key=lambda a: -len(nb[a])): tone[a] = min(set(range(9)) - {tone.get(b) for b in nb[a]})

riv = [(e['tags'].get('name', '').split(' ')[0], line(e, .5)) for e in load('rivers') if e['type'] == 'way']
def chain(n):
    """把同名河段接起来，取最长的一条，用来沿河写河名。"""
    parts = [p for m, p in riv if m == n]; best = []
    while parts:
        r = list(parts.pop(0)); go = True
        while go:
            go = False
            for i, p in enumerate(parts):
                for a, b in ((r, p), (p, r)):
                    if math.dist(a[-1], b[0]) < 1.5: r = a + b[1:]; parts.pop(i); go = True; break
                if go: break
        if len(r) > len(best): best = r
    return best
names = {n: chain(n) for n in sorted({m for m, _ in riv if m})}
js = dict(ensure_ascii=False, separators=(',', ':'))
(ROOT / '00_总资料/人文图/底图/界线.json').write_text(json.dumps(dict(
    towns=[[TOWN[i], tone[i], round(sum(map(area, towns[TOWN[i]]))), towns[TOWN[i]]] for i in rel], near=near, rivers=names), **js))
d = lambda p: 'M' + ' '.join(f'{a:g},{b:g}' for a, b in p)
tao = ''.join(d(p) for n, p in riv if n == '洮河'); rest = ''.join(d(p) for n, p in riv if n != '洮河')
(ROOT / 'web/geo.js').write_text('// 由 tools/prepare_borders.py 生成。河流与县界 © OpenStreetMap 贡献者\nconst GEO=' + json.dumps(dict(w=W, h=H, county=''.join(d(r) + 'Z' for r in county), tao=tao, rivers=rest), **js) + ';\n')
print('乡镇', len(towns), '合计平方公里', round(sum(area(r) for t in towns.values() for r in t)), '县界环', len(county), '深浅', max(tone.values()) + 1, '河名', list(names))

# ---------- 地形浮雕：县内清楚，县外压暗，边上柔和过渡 ----------
Z, TX, TY, NTX, NTY = 12, 3226, 1622, 18, 16
A = np.zeros((NTY * 256, NTX * 256))
for i in range(NTX):
    for j in range(NTY):
        t = np.asarray(Image.open(cache / 't12' / f'{TX + i}_{TY + j}.png').convert('RGB')).astype(float)
        A[j * 256:j * 256 + 256, i * 256:i * 256 + 256] = t[..., 0] * 256 + t[..., 1] + t[..., 2] / 256 - 32768
n = 2 ** Z * 256; (x0, y0), (x1, y1) = canvas_to_merc(0, 0), canvas_to_merc(W, H)
D = A[int(y0 * n) - TY * 256:int(y1 * n) - TY * 256, int(x0 * n) - TX * 256:int(x1 * n) - TX * 256]
m = 156543 * math.cos(math.radians(34.4)) / 2 ** Z
def shade(az, alt, z):
    gy, gx = np.gradient(D * z, m); s = np.arctan(np.hypot(gx, gy)); a = np.arctan2(-gx, gy); az, alt = math.radians(az), math.radians(alt)
    return np.clip(np.sin(alt) * np.cos(s) + np.cos(alt) * np.sin(s) * np.cos(az - a), 0, 1)
s = .7 * shade(315, 42, 1.5) + .3 * shade(250, 55, 1.2)     # 两个方向的光，山谷两侧都看得清
e = np.clip((D - 1900) / 2000, 0, 1)
stops = np.array([[22, 58, 54], [44, 98, 88], [110, 150, 128], [205, 216, 190], [250, 250, 240]], float)
C = np.stack([np.interp(e, [0, .25, .5, .78, 1], stops[:, k]) for k in range(3)], -1) * (.32 + s)[..., None]
k = D.shape[1] / W; mask = Image.new('L', D.shape[::-1], 0)
for r in county: ImageDraw.Draw(mask).polygon([(a * k, b * k) for a, b in r], fill=255)
M = np.asarray(mask.filter(ImageFilter.GaussianBlur(5))) / 255.; M = M[..., None]
C = C * M + (C * .42 + np.array([20, 44, 42.]) * .5) * (1 - M)
im = Image.fromarray(np.clip(C, 0, 255).astype('uint8'))
im.resize((1800, round(1800 * H / W)), Image.LANCZOS).save(ROOT / 'web/relief.jpg', quality=82)
im.resize((3900, round(3900 * H / W)), Image.LANCZOS).save(ROOT / 'web/relief-hi.jpg', quality=74)
