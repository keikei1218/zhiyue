# -*- coding: utf-8 -*-
"""
补齐缺失设备图标：投影仪、白板、无线网络、电脑终端、电源插座
统一深咖色 #653D30 手绘线条风格
"""
import os
from PIL import Image, ImageDraw

ASSETS = r"C:\Users\keikei\WorkBuddy\2026-12-06-16-35-36\zhiyue\mini-program\assets\icons"
COLOR = (101, 77, 64)  # #653D30 深咖
SIZE = 100
SW = 3  # stroke width

def new_canvas():
    return Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))

# 投影仪
def draw_projector():
    img = new_canvas()
    d = ImageDraw.Draw(img)
    cx, cy = SIZE // 2, SIZE // 2
    # 主体（梯形/矩形）
    bw, bh = 44, 28
    d.rounded_rectangle([cx-bw//2, cy-bh//2-5, cx+bw//2, cy+bh//2+5], radius=4, outline=COLOR, width=SW)
    # 镜头（圆形）
    d.ellipse([cx-8, cy-8, cx+8, cy+8], outline=COLOR, width=SW)
    d.ellipse([cx-3, cy-3, cx+3, cy+3], fill=COLOR)
    # 支架（底部短线）
    d.line([cx-10, cy+bh//2+5, cx-10, cy+bh//2+12], fill=COLOR, width=SW)
    d.line([cx+10, cy+bh//2+5, cx+10, cy+bh//2+12], fill=COLOR, width=SW)
    # 光线（左侧斜线）
    d.line([cx-bw//2-2, cy-2, cx-bw//2-12, cy-8], fill=COLOR, width=SW-1)
    d.line([cx-bw//2-2, cy+2, cx-bw//2-12, cy+8], fill=COLOR, width=SW-1)
    return img

# 白板
def draw_whiteboard():
    img = new_canvas()
    d = ImageDraw.Draw(img)
    cx, cy = SIZE // 2, SIZE // 2
    # 板面（矩形）
    bw, bh = 50, 36
    d.rounded_rectangle([cx-bw//2, cy-bh//2-3, cx+bw//2, cy+bh//2-3], radius=3, outline=COLOR, width=SW)
    # 板上的线（手写内容）
    d.line([cx-bw//2+8, cy-8, cx-4, cy-8], fill=COLOR, width=SW-1)
    d.line([cx-bw//2+8, cy-2, cx+4, cy-2], fill=COLOR, width=SW-1)
    d.line([cx-bw//2+8, cy+4, cx-8, cy+4], fill=COLOR, width=SW-1)
    # 支架
    d.line([cx-bw//2+4, cy+bh//2-3, cx-bw//2-4, cy+bh//2+12], fill=COLOR, width=SW)
    d.line([cx+bw//2-4, cy+bh//2-3, cx+bw//2+4, cy+bh//2+12], fill=COLOR, width=SW)
    # 底座
    d.line([cx-bw//2-8, cy+bh//2+12, cx-bw//2, cy+bh//2+12], fill=COLOR, width=SW)
    d.line([cx+bw//2, cy+bh//2+12, cx+bw//2+8, cy+bh//2+12], fill=COLOR, width=SW)
    return img

# 无线网络
def draw_wifi():
    img = new_canvas()
    d = ImageDraw.Draw(img)
    cx, cy = SIZE // 2, SIZE // 2 + 8
    # 三层弧线
    for i, r in enumerate([35, 24, 13]):
        d.arc([cx-r, cy-r-5, cx+r, cy+r-5], 200, 340, fill=COLOR, width=SW)
    # 底部点
    d.ellipse([cx-4, cy-4, cx+4, cy+4], fill=COLOR)
    return img

# 电脑终端
def draw_computer():
    img = new_canvas()
    d = ImageDraw.Draw(img)
    cx, cy = SIZE // 2, SIZE // 2
    # 屏幕（矩形）
    sw, sh = 44, 32
    d.rounded_rectangle([cx-sw//2, cy-sh//2-5, cx+sw//2, cy+sh//2-5], radius=3, outline=COLOR, width=SW)
    # 屏幕内容线
    d.line([cx-sw//2+6, cy-10, cx-6, cy-10], fill=COLOR, width=SW-1)
    d.line([cx-sw//2+6, cy-4, cx+2, cy-4], fill=COLOR, width=SW-1)
    d.line([cx-sw//2+6, cy+2, cx-8, cy+2], fill=COLOR, width=SW-1)
    # 底座（颈+底）
    d.line([cx, cy+sh//2-5, cx, cy+sh//2+5], fill=COLOR, width=SW)
    d.line([cx-12, cy+sh//2+5, cx+12, cy+sh//2+5], fill=COLOR, width=SW)
    return img

# 电源插座
def draw_power():
    img = new_canvas()
    d = ImageDraw.Draw(img)
    cx, cy = SIZE // 2, SIZE // 2
    # 外框（圆角矩形）
    d.rounded_rectangle([cx-22, cy-22, cx+22, cy+22], radius=6, outline=COLOR, width=SW)
    # 两个插孔（竖线）
    d.line([cx-8, cy-6, cx-8, cy+6], fill=COLOR, width=SW)
    d.line([cx+8, cy-6, cx+8, cy+6], fill=COLOR, width=SW)
    # 接地孔（下方圆弧）
    d.arc([cx-6, cy+4, cx+6, cy+14], 0, 180, fill=COLOR, width=SW)
    return img

# 生成所有设备图标
devices = [
    ("projector", draw_projector),
    ("whiteboard", draw_whiteboard),
    ("wifi", draw_wifi),
    ("computer_terminal", draw_computer),
    ("power_outlet", draw_power),
]

print("=== 补齐设备图标 ===")
for name, fn in devices:
    img = fn()
    path = os.path.join(ASSETS, f"{name}.png")
    img.save(path, "PNG")
    print(f"  {name}.png: {img.size} ({os.path.getsize(path)}B)")

print("\n=== icons 目录完整清单 ===")
for f in sorted(os.listdir(ASSETS)):
    if f.endswith(".png"):
        p = os.path.join(ASSETS, f)
        img = Image.open(p)
        print(f"  {f}: {img.size[0]}x{img.size[1]} ({os.path.getsize(p)}B)")
