#!/usr/bin/env python3
"""生成人口密度热力图 web/density.webp（平时不用跑）。

用法：python3 tools/prepare_density.py WorldPop格网.tif      需要 numpy、Pillow
格网：WorldPop 2020 年中国 1 公里人口（UN 调整版），https://hub.worldpop.org/ ，CC BY 4.0
做法：格网只用来决定人在乡镇内部怎么分布；每个乡镇的总数按 2020 年普查数调准。
"""
import csv, json, math, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from mapgrid import H, KM, W
ROOT = Path(__file__).resolve().parent.parent
Image.MAX_IMAGE_PIXELS = None
S, X0, Y0 = 1 / 120, 73.55708304727315, 53.56624996993054          # 格网分辨率与左上角
c0, r0, c1, r1 = int((103.5 - X0) / S), int((Y0 - 34.95) / S), int((105.15 - X0) / S), int((Y0 - 33.95) / S)
im = Image.open(sys.argv[1]); im.load(); g = np.clip(np.asarray(im.crop((c0, r0, c1, r1)), float), 0, None)
# 画布每个像素对应的经纬度 → 在格网里双线性取值
merc = lambda lat: math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))
from mapgrid import lonlat
lon = np.array([lonlat(x + .5, 0)[0] for x in range(W)]); lat = np.array([lonlat(0, y + .5)[1] for y in range(H)])
cx = (lon - X0) / S - c0 - .5; cy = (Y0 - lat) / S - r0 - .5
ix, iy = np.floor(cx).astype(int), np.floor(cy).astype(int); fx, fy = cx - ix, (cy - iy)[:, None]
at = lambda a, b: g[np.ix_(iy + a, ix + b)]
D = (at(0, 0) * (1 - fx) + at(0, 1) * fx) * (1 - fy) + (at(1, 0) * (1 - fx) + at(1, 1) * fx) * fy
pop = {r['乡镇']: int(r['2020年普查']) for r in csv.DictReader(open(ROOT / '00_总资料/人口/乡镇人口.csv', encoding='utf-8'))}
out = np.zeros((H, W)); county = Image.new('L', (W, H), 0)
for n, tone, area, rings in json.loads((ROOT / '00_总资料/人文图/底图/界线.json').read_text())['towns']:
    m = Image.new('L', (W, H), 0)
    for r in rings:
        ImageDraw.Draw(m).polygon([tuple(p) for p in r], fill=1); ImageDraw.Draw(county).polygon([tuple(p) for p in r], fill=255)
    m = np.asarray(m) > 0; v = D * m; out[m] = (v * pop[n] / v.sum() / KM ** 2)[m]      # 人／平方公里
    print(n, '普查', pop[n], '格网原值', round(v.sum() * KM ** 2 / (S * 111.2) ** 2 / math.cos(math.radians(34.4))), '最高', round(out[m].max()))
b = out                                                                                    # 约 400 米的平滑
k = np.exp(-np.arange(-12, 13) ** 2 / 32.); k /= k.sum()
for ax in (0, 1): b = np.apply_along_axis(lambda a: np.convolve(a, k, 'same'), ax, b)
t = np.clip(np.log(np.maximum(b, 1) / 10) / math.log(300), 0, 1)                          # 10 → 3000 人，对数
stops = np.array([[31, 72, 68, 0], [110, 84, 44, 150], [190, 125, 50, 205], [240, 182, 90, 230], [255, 240, 205, 245]], float)
rgba = np.stack([np.interp(t, [0, .25, .5, .75, 1], stops[:, i]) for i in range(4)], -1)
rgba[..., 3] *= np.asarray(county.filter(ImageFilter.GaussianBlur(1))) / 255.
Image.fromarray(rgba.astype('uint8'), 'RGBA').save(ROOT / 'web/density.webp', quality=82, method=6)
print('合计', round((out * KM ** 2).sum()), '最高', round(b.max()))
