# -*- coding: utf-8 -*-
"""
v2: 更精确识别描边色
home描边=暗红色(128,32,32), search/mine描边=深棕色(32-64,0-32,0-32)
统一标准：R+G+B < 350 且非透明 → 描边色
选中版描边→酒红(184,48,58), 未选中版描边→灰咖(184,165,149)
"""
from PIL import Image
import os

NAV = r"C:\Users\keikei\WorkBuddy\2026-12-06-16-35-36\zhiyue\mini-program\assets\nav"
WINE = (184, 48, 58)
GRAY_BROWN = (184, 165, 149)

def recolor(img, target):
    if img.mode != "RGBA":
        img = img.convert("RGBA")
    data = list(img.getdata())
    new = []
    tr, tg, tb = target
    for p in data:
        r, g, b, a = p[:4]
        if a < 10:
            new.append((0, 0, 0, 0))
        elif r + g + b < 350:
            # 描边色 → 替换
            new.append((tr, tg, tb, a))
        else:
            # 填充/装饰 → 保留
            new.append((r, g, b, a))
    img.putdata(new)
    return img

files = [
    ("home_user.png", "home.png", "home_active.png"),
    ("search_user.png", "search.png", "search_active.png"),
    ("mine_user.png", "mine.png", "mine_active.png"),
]

for src, inactive, active in files:
    img = Image.open(os.path.join(NAV, src)).convert("RGBA")
    data = list(img.getdata())
    stroke = sum(1 for p in data if p[3] > 10 and p[0]+p[1]+p[2] < 350)
    visible = sum(1 for p in data if p[3] > 10)
    print(f"{src}: 描边{stroke}/{visible} ({stroke/visible*100:.0f}%)")
    
    recolor(img.copy(), GRAY_BROWN).save(os.path.join(NAV, inactive), "PNG")
    recolor(img.copy(), WINE).save(os.path.join(NAV, active), "PNG")
    print(f"  {inactive} (灰咖) + {active} (酒红) 已生成")
