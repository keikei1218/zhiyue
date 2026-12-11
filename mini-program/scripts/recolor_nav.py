# -*- coding: utf-8 -*-
"""
用用户提供的导航素材生成选中/未选中版本
只替换深色描边颜色，不改变形状和填充
选中版：酒红 #B8303A (184,48,58)
未选中版：灰咖 #B8A595 (184,165,149)
"""
from PIL import Image
import os

NAV = r"C:\Users\keikei\WorkBuddy\2026-12-06-16-35-36\zhiyue\mini-program\assets\nav"

WINE = (184, 48, 58)        # 选中·酒红
GRAY_BROWN = (184, 165, 149) # 未选中·灰咖（较浅，tabBar未选中常用浅色）

# 也可以用更深的灰咖
GRAY_BROWN_DARK = (101, 77, 64)  # #653D30

def recolor_stroke(img, target_color, dark_threshold=100):
    """把深色描边像素替换为目标颜色，保留浅色填充和装饰"""
    if img.mode != "RGBA":
        img = img.convert("RGBA")
    data = list(img.getdata())
    new_data = []
    tr, tg, tb = target_color
    for item in data:
        r, g, b, a = item[:4]
        if a < 10:
            # 透明像素保持透明
            new_data.append((0, 0, 0, 0))
        elif r < dark_threshold and g < dark_threshold and b < dark_threshold:
            # 深色描边 → 替换为目标颜色
            new_data.append((tr, tg, tb, a))
        else:
            # 浅色填充/装饰 → 保留原色
            new_data.append((r, g, b, a))
    img.putdata(new_data)
    return img

# 三个素材
files = [
    ("home_user.png", "home.png", "home_active.png"),
    ("search_user.png", "search.png", "search_active.png"),
    ("mine_user.png", "mine.png", "mine_active.png"),
]

print("=== 生成导航图标选中/未选中版本 ===")
for src_name, inactive_name, active_name in files:
    src_path = os.path.join(NAV, src_name)
    img = Image.open(src_path).convert("RGBA")
    print(f"\n--- {src_name} ({img.size}) ---")
    
    # 采样深色像素数量
    data = list(img.getdata())
    dark_count = sum(1 for p in data if p[3] > 10 and p[0] < 100 and p[1] < 100 and p[2] < 100)
    total_visible = sum(1 for p in data if p[3] > 10)
    print(f"  深色描边像素: {dark_count}/{total_visible} ({dark_count/total_visible*100:.1f}%)")
    
    # 生成未选中版（灰咖色描边）
    inactive = recolor_stroke(img.copy(), GRAY_BROWN)
    inactive_path = os.path.join(NAV, inactive_name)
    inactive.save(inactive_path, "PNG")
    print(f"  {inactive_name}: {inactive.size} ({os.path.getsize(inactive_path)}B) 灰咖描边")
    
    # 生成选中版（酒红色描边）
    active = recolor_stroke(img.copy(), WINE)
    active_path = os.path.join(NAV, active_name)
    active.save(active_path, "PNG")
    print(f"  {active_name}: {active.size} ({os.path.getsize(active_path)}B) 酒红描边")

print("\n=== 完成 ===")
print("选中版 = 酒红色描边 + 原始填充/装饰")
print("未选中版 = 灰咖色描边 + 原始填充/装饰")
print("形状/比例完全不变，只替换描边颜色")
