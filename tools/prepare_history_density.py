#!/usr/bin/env python3
"""推算两汉到民国的人口分布，生成 web/density-时代.webp（平时不用跑；改了历代密度.csv、推算权重.csv 或人文图的地点后要重跑）。

用法：python3 tools/build_maps.py && python3 tools/build_population.py && python3 tools/prepare_history_density.py      需要 numpy、Pillow
做法：
1. 用 2020 年 18 个乡镇的普查人口，求出“离主要河流多远、比谷底高多少”与人口疏密的关系（泊松回归，只用乡镇总数）。
2. 每代先按 推算权重.csv 把一部分人放到当时的治所、集镇、寨堡等地点，其余按第 1 步的关系铺到全县。总数取自 历代密度.csv。
检验：轮流去掉一个乡镇来预测它；再看今天的村庄是否落在推算较密的地方。
"""
import csv, gzip, json, math, re, struct, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from mapgrid import DENSITY_MAX, GX0, GY0, H, KM, NX, NY, RAMP, STEP, W, xy
ROOT = Path(__file__).resolve().parent.parent; B = ROOT / '00_总资料/人文图/底图'; D = ROOT / '00_总资料/人口'
rows = lambda n: list(csv.DictReader(open(D / n, encoding='utf-8')))
cell = STEP * KM; gx = lambda x: (x - GX0) / STEP; gy = lambda y: (y - GY0) / STEP

Z = np.array(struct.unpack(f'<{NX * NY}h', gzip.decompress((B / '高程.bin.gz').read_bytes())), float).reshape(NY, NX)
low = Z
for ax in (0, 1): low = np.min([np.roll(low, d, ax) for d in range(-9, 10)], 0)
rel = Z - low                                                     # 比周围 2 公里内的谷底高多少米
geo = (ROOT / 'web/geo.js').read_text(encoding='utf-8'); hum = (ROOT / 'web/human.js').read_text(encoding='utf-8')
grab = lambda name: json.JSONDecoder().raw_decode(hum[hum.index(f'const {name}=') + len(name) + 7:])[0]
HUMAN = grab('HUMAN'); big = [re.search(r'"?tao"?:"(M[^"]+)"', geo)[1], *grab('LAND')['rivers'].values()]
im = Image.new('L', (NX, NY), 0)
for d in big:
    for g in d[1:].split('M'): ImageDraw.Draw(im).line([(gx(float(a)), gy(float(b))) for a, b in (q.split(',') for q in g.split())], fill=1)
river = np.asarray(im) > 0; col = np.full((NY, NX), 1e6)
for x in range(NX):
    ys = np.where(river[:, x])[0]
    if len(ys): col[:, x] = np.abs(np.arange(NY)[:, None] - ys).min(1)
far = np.stack([np.sqrt((col ** 2 + (np.arange(NX) - x) ** 2).min(1)) for x in range(NX)], 1) * cell      # 离主要河流多少公里
T = json.loads((B / '界线.json').read_text(encoding='utf-8'))['towns']; tid = np.full((NY, NX), -1)
for i, t in enumerate(T):
    im = Image.new('L', (NX, NY), 0)
    for r in t[3]: ImageDraw.Draw(im).polygon([(gx(x), gy(y)) for x, y in r], fill=1)
    tid[np.asarray(im) > 0] = i
inside = tid >= 0; pop = {r['乡镇']: int(r['2020年普查']) for r in rows('乡镇人口.csv')}; P = np.array([pop[t[0]] for t in T], float); N = len(T)
F = np.stack([np.ones_like(Z), rel / 150, np.log1p(far)], -1); X = [F[tid == i] for i in range(N)]

def fit(use):
    b = np.array([math.log(P[use].sum() / sum(len(X[i]) for i in use)), 0, 0])
    for _ in range(80):
        A = np.diag([1e-6, .5, .5]); g = -A @ [0, b[1], b[2]]
        for i in use:
            e = np.exp(X[i] @ b); mu = e.sum(); J = e @ X[i]; g += (P[i] - mu) / mu ** 2 * J * 4; A += np.outer(J, J) / mu ** 2 * 4
        s = np.clip(np.linalg.solve(A, g), -.5, .5); b = b + s
        if abs(s).max() < 1e-6: break
    return b
b = fit(list(range(N))); base = np.exp(F @ b) * inside; base /= base.sum()
cv = np.array([np.exp(X[i] @ fit([j for j in range(N) if j != i])).sum() for i in range(N)]); cv *= P.sum() / cv.sum()
A = np.array([len(x) for x in X], float); wrong = lambda q: abs(q / q.sum() * P.sum() - P).sum() / 2 / P.sum()
print('系数', b.round(2), f'｜检验：放错乡镇的人，均匀铺 {wrong(A):.0%}，推算 {wrong(cv):.0%}；密度相关 {np.corrcoef(np.log(cv / A), np.log(P / A))[0, 1]:.2f}')
top = np.sort(base[inside])[::-1]; cut = top[int(len(top) * .25)]; v = [xy(o[2], o[3]) for o in json.loads((B / '今地名.json').read_text(encoding='utf-8')) if o[1] in ('village', 'hamlet')]
v = [(round(gy(y)), round(gx(x))) for x, y in v]; v = [q for q in v if 0 <= q[0] < NY and 0 <= q[1] < NX and inside[q]]
print(f'今天的村庄 {len(v)} 个，落在推算最密的四分之一土地上的 {sum(base[q] >= cut for q in v) / len(v):.0%}；这些土地推算住着 {base[base >= cut].sum():.0%} 的人')

mask = Image.new('L', (W, H), 0)
for t in T:
    for r in t[3]: ImageDraw.Draw(mask).polygon([tuple(p) for p in r], fill=255)
mask = np.asarray(mask.filter(ImageFilter.GaussianBlur(1))) / 255.
wt = {r['类别']: (float(r['份额']) / 100, float(r['范围公里'])) for r in rows('推算权重.csv')}
people = json.JSONDecoder().raw_decode((ROOT / 'web/population.js').read_text(encoding='utf-8').split('const POPD=')[1])[0]
area = sum(t[2] for t in T); jj, ii = np.mgrid[0:NY, 0:NX]
box = lambda a: sum(np.roll(np.roll(a, i, 0), j, 1) for i in (-1, 0, 1) for j in (-1, 0, 1)) / 9
gi = (np.arange(W) + .5 - GX0) / STEP; gj = (np.arange(H) + .5 - GY0) / STEP; i0, j0 = gi.astype(int), gj.astype(int); fx, fy = gi - i0, (gj - j0)[:, None]
for r in rows('历代密度.csv'):
    if r['算法'] not in ('记载', '折算', '推算'): continue
    era = r['时代']; put = np.zeros((NY, NX)); used = 0; n = 0
    for c, name, x, y, *_ in HUMAN[era]['p']:
        i, j = round(gx(x)), round(gy(y))
        if c not in wt or not (0 <= i < NX and 0 <= j < NY and inside[j, i]): continue
        s, km = wt[c]; k = np.exp(-((ii - i) ** 2 + (jj - j) ** 2) * cell ** 2 / 2 / km ** 2) * inside; put += k / k.sum() * s; used += s; n += 1
    if used > .5: put *= .5 / used; used = .5                     # 地点最多分去一半的人
    q = (put + box(base) * inside / (box(base) * inside).sum() * (1 - used)) * people[era][0] * area / cell ** 2
    # 县界外沿用最近的值，免得边缘发暗
    q = np.where(inside, q, 0); w = inside.astype(float)
    for _ in range(3): q, w = np.where(w > 0, q, box(q) / np.maximum(box(w), 1e-9)), np.maximum(w, (box(w) > 0) * 1.)
    at = lambda a, c: q[np.ix_(j0 + a, i0 + c)]
    f = (at(0, 0) * (1 - fx) + at(0, 1) * fx) * (1 - fy) + (at(1, 0) * (1 - fx) + at(1, 1) * fx) * fy
    t = np.clip(np.log(np.maximum(f, 1)) / math.log(DENSITY_MAX), 0, 1)
    a = np.stack([np.interp(t, [p for p, _ in RAMP], [c[i] for _, c in RAMP]) for i in range(4)], -1); a[..., 3] *= mask
    out = ROOT / f'web/density-{era}.webp'; Image.fromarray(a.astype('uint8'), 'RGBA').save(out, quality=78, method=6)
    print(era, f'地点 {n} 个，分去 {used:.0%}；最密 {f[mask > .5].max():.0f}，中位 {np.median(f[mask > .5]):.1f} 人／平方公里；合计 {(f * (mask > .5)).sum() * KM ** 2:.0f} 人；{out.stat().st_size // 1024} KB')
