# -*- coding: utf-8 -*-
"""
智约 UI 素材修复脚本 v2
修复问题：
1. Logo/AI猪去底失败 → 改用阈值法直接去除指定颜色范围
2. "我的"导航图标丢失猪特征 → 用 PIL 直接绘制手绘小猪头线条图标
"""
import os
import math
from PIL import Image, ImageDraw, ImageFilter

ASSETS = r"C:\Users\keikei\WorkBuddy\2026-12-06-16-35-36\zhiyue\mini-program\assets"

# ============ 1. 修复去底 ============
print("=" * 60)
print("一、修复去底（阈值法）")
print("=" * 60)

def remove_bg_threshold(img, is_white_bg=False, is_wine_bg=False, tolerance=40):
    """用阈值法去除背景"""
    if img.mode != "RGBA":
        img = img.convert("RGBA")
    data = list(img.getdata())
    new_data = []
    for item in data:
        r, g, b, a = item[:4]
        if is_white_bg:
            # 白底：R,G,B 都很高
            if r > 235 - tolerance and g > 235 - tolerance and b > 235 - tolerance:
                new_data.append((r, g, b, 0))
                continue
        if is_wine_bg:
            # 酒红底：R高，G低，B低 (B8303A = 184,48,58)
            if r > 140 and g < 90 + tolerance and b < 100 + tolerance:
                # 计算与酒红色的距离
                dist = math.sqrt((r-184)**2 + (g-48)**2 + (b-58)**2)
                if dist < 80 + tolerance:
                    new_data.append((r, g, b, 0))
                    continue
        # 保留原图像素
        new_data.append((r, g, b, a))
    img.putdata(new_data)
    return img

def flood_fill_remove(img, sample_pos=(0,0), tolerance=45):
    """改进的洪水填充去底：从角落扩散，处理渐变"""
    if img.mode != "RGBA":
        img = img.convert("RGBA")
    w, h = img.size
    px = img.load()
    bg_r, bg_g, bg_b = px[sample_pos[0], sample_pos[1]][:3]
    
    from collections import deque
    visited = set()
    queue = deque()
    
    # 从四角和边缘开始
    seeds = [(0,0), (w-1,0), (0,h-1), (w-1,h-1)]
    # 加入边缘点
    for x in range(0, w, max(1, w//20)):
        seeds.append((x, 0))
        seeds.append((x, h-1))
    for y in range(0, h, max(1, h//20)):
        seeds.append((0, y))
        seeds.append((w-1, y))
    
    for sx, sy in seeds:
        if (sx, sy) in visited:
            continue
        r, g, b = px[sx, sy][:3]
        if abs(r-bg_r)<=tolerance and abs(g-bg_g)<=tolerance and abs(b-bg_b)<=tolerance:
            queue.append((sx, sy))
            visited.add((sx, sy))
    
    while queue:
        x, y = queue.popleft()
        r, g, b, a = px[x, y]
        px[x, y] = (r, g, b, 0)
        for dx, dy in [(-1,0),(1,0),(0,-1),(0,1),(-1,-1),(1,-1),(-1,1),(1,1)]:
            nx, ny = x+dx, y+dy
            if 0<=nx<w and 0<=ny<h and (nx,ny) not in visited:
                visited.add((nx,ny))
                nr, ng, nb = px[nx, ny][:3]
                if abs(nr-bg_r)<=tolerance and abs(ng-bg_g)<=tolerance and abs(nb-bg_b)<=tolerance:
                    queue.append((nx, ny))
    return img

def trim(img):
    """裁剪到有效内容区域"""
    bbox = img.getbbox()
    if bbox:
        return img.crop(bbox)
    return img

# 从原始解压目录重新复制并处理
SRC = r"C:\Users\keikei\Desktop\智约_UI素材包_解压\智约_UI独立素材包"

# 1.1 Logo 去白底
print("\n--- Logo 去白底 ---")
logo = Image.open(os.path.join(SRC, "01_智约双猪标识.png")).convert("RGBA")
logo = flood_fill_remove(logo, (0, 0), 50)
logo.save(os.path.join(ASSETS, "mascot", "logo.png"), "PNG")
# 验证
v = Image.open(os.path.join(ASSETS, "mascot", "logo.png"))
tp = sum(1 for p in list(v.getdata()) if p[3] < 10) / len(list(v.getdata())) * 100
print(f"  Logo: {v.size}, 透明像素: {tp:.1f}%")

# 1.2 AI猪去酒红底（先用阈值法，再洪水填充）
print("\n--- AI猪去酒红底 ---")
ai = Image.open(os.path.join(SRC, "03_AI智能找位猪.png")).convert("RGBA")
# 先用阈值法去除大面积酒红色
ai = remove_bg_threshold(ai, is_wine_bg=True, tolerance=35)
# 再用洪水填充处理残留
ai = flood_fill_remove(ai, (0, 0), 50)
ai.save(os.path.join(ASSETS, "mascot", "ai_search.png"), "PNG")
v = Image.open(os.path.join(ASSETS, "mascot", "ai_search.png"))
tp = sum(1 for p in list(v.getdata()) if p[3] < 10) / len(list(v.getdata())) * 100
print(f"  AI猪: {v.size}, 透明像素: {tp:.1f}%")

# 1.3 其他素材重新去底
for name, fname, tol in [
    ("find_pigs", "14_找空间页双猪.png", 50),
    ("reading_pig", "15_场地详情阅读猪.png", 45),
    ("computer_pig", "20_预约列表电脑猪.png", 50),
]:
    print(f"\n--- {name} 去底 ---")
    img = Image.open(os.path.join(SRC, fname)).convert("RGBA")
    img = flood_fill_remove(img, (0, 0), tol)
    img.save(os.path.join(ASSETS, "mascot", f"{name}.png"), "PNG")
    v = Image.open(os.path.join(ASSETS, "mascot", f"{name}.png"))
    tp = sum(1 for p in list(v.getdata()) if p[3] < 10) / len(list(v.getdata())) * 100
    print(f"  {name}: {v.size}, 透明像素: {tp:.1f}%")

# ============ 2. 用 PIL 绘制手绘小猪头导航图标 ============
print("\n" + "=" * 60)
print("二、绘制手绘小猪头导航图标")
print("=" * 60)

def draw_pig_head(size=120, color=(184, 48, 58), stroke_width=3):
    """绘制手绘风格小猪头图标"""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    
    cx, cy = size // 2, size // 2 + 5
    # 脸部大椭圆
    face_w, face_h = int(size * 0.5), int(size * 0.42)
    draw.ellipse(
        [cx - face_w, cy - face_h, cx + face_w, cy + face_h],
        fill=None, outline=color, width=stroke_width
    )
    
    # 左猪耳朵（大三角形，贴在头上方两侧）
    ear_size = int(size * 0.18)
    ear_y = cy - face_h + int(size * 0.02)
    # 左耳
    draw.polygon(
        [(cx - face_w + 5, ear_y),
         (cx - face_w - ear_size, ear_y - ear_size),
         (cx - face_w + ear_size - 5, ear_y + ear_size // 2)],
        fill=color, outline=color
    )
    # 右耳
    draw.polygon(
        [(cx + face_w - 5, ear_y),
         (cx + face_w + ear_size, ear_y - ear_size),
         (cx + face_w - ear_size + 5, ear_y + ear_size // 2)],
        fill=color, outline=color
    )
    
    # 猪鼻子（大椭圆，在脸部下方）
    nose_w, nose_h = int(size * 0.22), int(size * 0.15)
    nose_y = cy + int(size * 0.08)
    draw.ellipse(
        [cx - nose_w, nose_y - nose_h, cx + nose_w, nose_y + nose_h],
        fill=None, outline=color, width=stroke_width
    )
    # 两个鼻孔
    nostril_r = max(2, stroke_width - 1)
    nostril_offset = int(size * 0.08)
    draw.ellipse(
        [cx - nostril_offset - nostril_r, nose_y - nostril_r,
         cx - nostril_offset + nostril_r, nose_y + nostril_r],
        fill=color
    )
    draw.ellipse(
        [cx + nostril_offset - nostril_r, nose_y - nostril_r,
         cx + nostril_offset + nostril_r, nose_y + nostril_r],
        fill=color
    )
    
    # 眼睛（两个小圆点）
    eye_y = cy - int(size * 0.05)
    eye_offset = int(size * 0.12)
    eye_r = max(2, stroke_width - 1)
    draw.ellipse(
        [cx - eye_offset - eye_r, eye_y - eye_r,
         cx - eye_offset + eye_r, eye_y + eye_r],
        fill=color
    )
    draw.ellipse(
        [cx + eye_offset - eye_r, eye_y - eye_r,
         cx + eye_offset + eye_r, eye_y + eye_r],
        fill=color
    )
    
    # 腮红（两个小圆弧）
    cheek_y = cy + int(size * 0.02)
    cheek_offset = int(size * 0.28)
    cheek_r = int(size * 0.04)
    draw.arc(
        [cx - cheek_offset - cheek_r, cheek_y - cheek_r,
         cx - cheek_offset + cheek_r, cheek_y + cheek_r],
        0, 360, fill=color, width=max(1, stroke_width - 1)
    )
    draw.arc(
        [cx + cheek_offset - cheek_r, cheek_y - cheek_r,
         cx + cheek_offset + cheek_r, cheek_y + cheek_r],
        0, 360, fill=color, width=max(1, stroke_width - 1)
    )
    
    return img

# 绘制手绘房子图标
def draw_home(size=120, color=(184, 48, 58), stroke_width=3):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    
    cx = size // 2
    # 屋顶（三角形）
    roof_top = int(size * 0.15)
    roof_bot = int(size * 0.5)
    roof_w = int(size * 0.35)
    draw.polygon(
        [(cx, roof_top),
         (cx - roof_w, roof_bot),
         (cx + roof_w, roof_bot)],
        fill=None, outline=color, width=stroke_width
    )
    # 房身（矩形）
    body_top = roof_bot - 2
    body_bot = int(size * 0.82)
    body_w = int(size * 0.28)
    draw.rectangle(
        [cx - body_w, body_top, cx + body_w, body_bot],
        fill=None, outline=color, width=stroke_width
    )
    # 门
    door_w = int(size * 0.08)
    door_h = int(size * 0.15)
    draw.rectangle(
        [cx - door_w, body_bot - door_h, cx + door_w, body_bot],
        fill=None, outline=color, width=max(1, stroke_width - 1)
    )
    return img

# 绘制手绘放大镜图标
def draw_search(size=120, color=(184, 48, 58), stroke_width=3):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    
    # 镜框（圆形）
    lens_cx = int(size * 0.42)
    lens_cy = int(size * 0.42)
    lens_r = int(size * 0.22)
    draw.ellipse(
        [lens_cx - lens_r, lens_cy - lens_r,
         lens_cx + lens_r, lens_cy + lens_r],
        fill=None, outline=color, width=stroke_width
    )
    # 镜柄（斜线）
    handle_start = (lens_cx + int(lens_r * 0.7), lens_cy + int(lens_r * 0.7))
    handle_end = (int(size * 0.82), int(size * 0.82))
    draw.line([handle_start, handle_end], fill=color, width=stroke_width + 1)
    # 柄端圆点
    draw.ellipse(
        [handle_end[0] - stroke_width, handle_end[1] - stroke_width,
         handle_end[0] + stroke_width, handle_end[1] + stroke_width],
        fill=color
    )
    return img

WINE = (184, 48, 58)       # #B8303A 酒红
GRAY_BROWN = (101, 77, 64) # #653D30 深咖灰

# 生成三组导航图标（选中酒红 + 未选中灰咖）
icons = [
    ("home", draw_home),
    ("search", draw_search),
    ("mine", draw_pig_head),
]

for name, draw_fn in icons:
    active = draw_fn(120, WINE, 3)
    inactive = draw_fn(120, GRAY_BROWN, 3)
    active_path = os.path.join(ASSETS, "nav", f"{name}_active.png")
    inactive_path = os.path.join(ASSETS, "nav", f"{name}.png")
    active.save(active_path, "PNG")
    inactive.save(inactive_path, "PNG")
    print(f"  {name}_active.png: {active.size} (酒红)")
    print(f"  {name}.png: {inactive.size} (灰咖)")

print("\n--- 导航图标绘制完成 ---")
print("三组图标风格统一（手绘线条），选中=酒红，未选中=灰咖")
print("mine 图标为小猪头（圆脸+大三角猪耳+椭圆猪鼻+双鼻孔+眼睛+腮红）")
