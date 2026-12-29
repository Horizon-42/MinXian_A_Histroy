"""网站地图的坐标：1450×1019 画布，Web 墨卡托投影。经纬度与画布互换都在这里。"""
import math
W, H = 1450, 1019
L, R, T, B = 103.60, 105.05, 34.86, 34.02
KM = 133.2 / W                       # 画布一个单位合多少公里
GX0, GY0, STEP = -60, -65, 2.5       # 推算古道用的格子，比画布四周稍宽，一格约 230 米
NX, NY = 616, 476
merc_x = lambda lon: (lon + 180) / 360
merc_y = lambda lat: (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2
_x0, _x1, _y0, _y1 = merc_x(L), merc_x(R), merc_y(T), merc_y(B)
xy = lambda lon, lat: ((merc_x(lon) - _x0) / (_x1 - _x0) * W, (merc_y(lat) - _y0) / (_y1 - _y0) * H)
canvas_to_merc = lambda x, y: (_x0 + x / W * (_x1 - _x0), _y0 + y / H * (_y1 - _y0))
def lonlat(x, y):
    mx, my = canvas_to_merc(x, y)
    return mx * 360 - 180, math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * my))))
# 人口密度的色阶：1 → 3000 人／平方公里，取对数后的位置 0—1 与颜色 (红, 绿, 蓝, 不透明度 0—255)
DENSITY_MAX = 3000
RAMP = [(0, (62, 74, 62, 130)), (.29, (92, 80, 52, 165)), (.5, (134, 95, 45, 190)), (.72, (190, 125, 50, 210)), (.87, (240, 182, 90, 230)), (1, (255, 240, 205, 245))]
