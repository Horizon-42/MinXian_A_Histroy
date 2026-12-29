#!/usr/bin/env python3
"""发布前给网页引用的脚本和图片加上版本号（内容指纹），免得浏览器拿旧文件配新页面。

用法：python3 tools/stamp.py web      只在自动部署时运行，不要提交改动后的网页
"""
import hashlib, re, sys
from pathlib import Path
W = Path(sys.argv[1])
ver = lambda n: hashlib.sha256((W / n).read_bytes()).hexdigest()[:10]
pat = re.compile(r'(["\'(])([\w-]+\.(?:js|jpg|webp))(?=["\')])')
fix = lambda t: pat.sub(lambda m: f'{m[1]}{m[2]}?v={ver(m[2])}' if (W / m[2]).exists() else m[0], t)
for f in [*sorted(W.glob('*.js')), *sorted(W.glob('*.html'))]:     # 先脚本后网页，网页里记的才是脚本最终的指纹
    a = f.read_text(encoding='utf-8'); b = fix(a)
    if a != b: f.write_text(b, encoding='utf-8'); print(f.name, len(re.findall(r'\?v=', b)))
