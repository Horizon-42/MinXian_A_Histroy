#!/usr/bin/env python3
"""准备人文图的底图（平时不用跑，只有想换新的高程或今天的路网时才跑）。

用法：python3 tools/prepare_basemap.py 缓存目录
需要：numpy、Pillow、网络。缓存目录里已有的瓦片和 osm.json 不会重新下载。
产出：00_总资料/人文图/底图/高程.bin.gz、今路.json、今地名.json
"""
import gzip, json, math, struct, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from PIL import Image
from mapgrid import GX0, GY0, NX, NY, STEP, xy, merc_x, merc_y

OUT = Path(__file__).resolve().parent.parent / '00_总资料/人文图/底图'
cache = Path(sys.argv[1]); (cache / 't12').mkdir(parents=True, exist_ok=True)
Z = 12; TX, TY, NTX, NTY = 3226, 1622, 18, 16
UA = {'User-Agent': 'Mozilla/5.0'}

def tile(ij):
    f = cache / 't12' / f'{ij[0]}_{ij[1]}.png'
    if not f.exists():
        u = f'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{Z}/{ij[0]}/{ij[1]}.png'
        f.write_bytes(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60).read())
    a = np.asarray(Image.open(f).convert('RGB')).astype(float)
    return ij, a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768

H = np.zeros((NTY * 256, NTX * 256))
with ThreadPoolExecutor(8) as ex:
    for (i, j), a in ex.map(tile, [(TX + i, TY + j) for i in range(NTX) for j in range(NTY)]):
        H[(j - TY) * 256:(j - TY + 1) * 256, (i - TX) * 256:(i - TX + 1) * 256] = a

# 画布格子 → 瓦片像素。每格取较低的四分位数，代表谷底而不是山腰
n = 2 ** Z * 256
from mapgrid import canvas_to_merc
rows = []
for j in range(NY):
    y0 = canvas_to_merc(0, GY0 + (j - .5) * STEP)[1] * n - TY * 256; y1 = canvas_to_merc(0, GY0 + (j + .5) * STEP)[1] * n - TY * 256
    row = []
    for i in range(NX):
        x0 = canvas_to_merc(GX0 + (i - .5) * STEP, 0)[0] * n - TX * 256; x1 = canvas_to_merc(GX0 + (i + .5) * STEP, 0)[0] * n - TX * 256
        a = H[max(0, int(y0)):max(1, int(y1)) + 1, max(0, int(x0)):max(1, int(x1)) + 1]
        row.append(int(np.percentile(a, 25)) if a.size else 9000)
    rows.append(row)
flat = [v for r in rows for v in r]
(OUT / '高程.bin.gz').write_bytes(gzip.compress(struct.pack(f'<{len(flat)}h', *flat), 9, mtime=0))
print('高程', NX, NY, min(flat), max(flat))

osm = cache / 'osm.json'
if not osm.exists():
    q = '''[out:json][timeout:180][bbox:33.9,103.5,34.9,105.0];(way[highway~"^(motorway|trunk|primary|secondary|tertiary)$"];way[railway=rail];node[railway~"station|halt"];node[place];);out geom tags;'''
    r = urllib.request.Request('https://overpass-api.de/api/interpreter', data=urllib.parse.urlencode({'data': q}).encode(), headers=UA)
    osm.write_bytes(urllib.request.urlopen(r, timeout=300).read())

def simplify(p, t):
    if len(p) < 3: return p
    (ax, ay), (bx, by) = p[0], p[-1]; L = math.hypot(bx - ax, by - ay)
    d = [abs((bx - ax) * (ay - y) - (ax - x) * (by - ay)) / L if L > 1e-9 else math.hypot(x - ax, y - ay) for x, y in p]
    m = max(range(len(p)), key=d.__getitem__)
    return [p[0], p[-1]] if d[m] < t else simplify(p[:m + 1], t)[:-1] + simplify(p[m:], t)

roads, places = [], []
for e in json.loads(osm.read_text())['elements']:
    t = e.get('tags', {})
    if e['type'] == 'way' and e.get('geometry') and (t.get('railway') == 'rail' or 'highway' in t):
        if t.get('service'): continue
        p = [xy(g['lon'], g['lat']) for g in e['geometry'] if g]
        p = [(round(a, 1), round(b, 1)) for a, b in simplify(p, .35)]
        roads.append([t.get('highway') or 'rail', t.get('ref', ''), t.get('name', ''), p])
    if e['type'] == 'node' and 'lat' in e and (t.get('place') or t.get('railway') in ('station', 'halt')) and t.get('name'):
        places.append([t['name'].split(' ')[0], t.get('place') or 'station', round(e['lon'], 5), round(e['lat'], 5)])
j = dict(ensure_ascii=False, separators=(',', ':'))
(OUT / '今路.json').write_text(json.dumps(roads, **j)); (OUT / '今地名.json').write_text(json.dumps(sorted(places), **j))
print('今路', len(roads), '今地名', len(places))
