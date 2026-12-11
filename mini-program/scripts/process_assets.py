# -*- coding: utf-8 -*-
"""
智约 UI 素材处理脚本
1. 变体对比（02/13/20）
2. 背景处理（仅处理需要去底的素材）
3. 导航图标处理（生成灰咖色未选中版 + 从Logo截取小猪头替代小熊）
"""
import os
from PIL import Image, ImageDraw, ImageFilter

ASSETS = r"C:\Users\keikei\WorkBuddy\2026-12-06-16-35-36\zhiyue\mini-program\assets"
SRC = r"C:\Users\keikei\Desktop\智约_UI素材包_解压\智约_UI独立素材包"

def info(path):
    """返回图片基本信息"""
    img = Image.open(path)
    return f"{img.size[0]}x{img.size[1]} {img.mode} {os.path.getsize(path)}B"

# ============ 1. 变体对比 ============
print("=" * 60)
print("一、变体对比")
print("=" * 60)

variants = [
    ("02_首页双猪阅读插画.png", "02_首页双猪阅读插画 (2).png", "reading_duo"),
    ("13_导航我的图标.png", "13_导航我的图标 (2).png", "mine"),
    ("20_预约列表电脑猪.png", "20_预约列表电脑猪 (2).png", "computer_pig"),
]
for a, b, name in variants:
    pa = os.path.join(SRC, a)
    pb = os.path.join(SRC, b)
    print(f"\n--- {name} ---")
    print(f"  主版本 {a}: {info(pa)}")
    print(f"  变体   {b}: {info(pb)}")
    ia, ib = Image.open(pa), Image.open(pb)
    # 清晰度对比：计算边缘像素差异（拉普拉斯方差）
    def laplacian_variance(img):
        gray = img.convert("L")
        import math
        kernel = ImageFilter.Kernel((3,3), [0,1,0,1,-4,1,0,1,0], 1)
        conv = gray.filter(kernel)
        px = list(conv.getdata())
        mean = sum(px) / len(px)
        var = sum((p - mean) ** 2 for p in px) / len(px)
        return var
    try:
        va = laplacian_variance(ia)
        vb = laplacian_variance(ib)
        print(f"  清晰度(拉普拉斯方差): 主={va:.1f} 变体={vb:.1f}  → {'主版本更清晰' if va > vb else '变体更清晰'}")
    except Exception as e:
        print(f"  清晰度计算失败: {e}")

# ============ 2. 背景处理 ============
print("\n" + "=" * 60)
print("二、背景处理（仅处理需要去底的素材）")
print("=" * 60)

def remove_bg_by_color(img, bg_color, tolerance=30):
    """将接近 bg_color 的像素变为透明"""
    if img.mode != "RGBA":
        img = img.convert("RGBA")
    data = img.getdata()
    new_data = []
    br, bg, bb = bg_color[:3]
    for item in data:
        r, g, b, a = item[:4]
        if abs(r - br) <= tolerance and abs(g - bg) <= tolerance and abs(b - bb) <= tolerance:
            new_data.append((r, g, b, 0))
        else:
            # 边缘羽化：如果接近背景色但超出容差，半透明
            dist = max(abs(r - br), abs(g - bg), abs(b - bb))
            if dist <= tolerance + 15:
                alpha = int(255 * (dist - tolerance) / 15)
                new_data.append((r, g, b, min(alpha, a)))
            else:
                new_data.append((r, g, b, a))
    img.putdata(new_data)
    return img

def remove_bg_flood(img, bg_sample_pos=(0, 0), tolerance=32):
    """从角落开始的洪水填充式去底（去除连通的背景区域）"""
    if img.mode != "RGBA":
        img = img.convert("RGBA")
    w, h = img.size
    px = img.load()
    # 采样背景色
    bg_color = px[bg_sample_pos[0], bg_sample_pos[1]][:3]
    br, bg, bb = bg_color
    
    visited = set()
    from collections import deque
    queue = deque()
    # 从四角开始
    corners = [(0, 0), (w-1, 0), (0, h-1), (w-1, h-1)]
    for cx, cy in corners:
        if (cx, cy) not in visited:
            r, g, b = px[cx, cy][:3]
            if abs(r-br)<=tolerance and abs(g-bg)<=tolerance and abs(b-bb)<=tolerance:
                queue.append((cx, cy))
                visited.add((cx, cy))
    
    while queue:
        x, y = queue.popleft()
        r, g, b, a = px[x, y]
        px[x, y] = (r, g, b, 0)
        for dx, dy in [(-1,0),(1,0),(0,-1),(0,1)]:
            nx, ny = x+dx, y+dy
            if 0<=nx<w and 0<=ny<h and (nx,ny) not in visited:
                visited.add((nx,ny))
                nr, ng, nb = px[nx, ny][:3]
                if abs(nr-br)<=tolerance and abs(ng-bg)<=tolerance and abs(nb-bb)<=tolerance:
                    queue.append((nx, ny))
    return img

def feather_edges(img, passes=1):
    """轻微羽化边缘，减少锯齿"""
    for _ in range(passes):
        img = img.filter(ImageFilter.SMOOTH)
    return img

# 需要处理背景的素材列表
# (源文件, 目标文件, 处理方式, 背景色/采样点, 容差)
bg_tasks = [
    # Logo 去白底
    ("mascot/logo.png", "mascot/logo.png", "flood", (0, 0), 35),
    # AI猪去酒红底（谨慎处理）
    ("mascot/ai_search.png", "mascot/ai_search.png", "flood", (0, 0), 40),
    # 找空间双猪去浅粉底
    ("mascot/find_pigs.png", "mascot/find_pigs.png", "flood", (0, 0), 35),
    # 场地详情阅读猪（检查背景）
    ("mascot/reading_pig.png", "mascot/reading_pig.png", "flood", (0, 0), 35),
    # 电脑猪去白底
    ("mascot/computer_pig.png", "mascot/computer_pig.png", "flood", (0, 0), 35),
    # 导航首页图标去白圆底
    ("nav/home_active.png", "nav/home_active.png", "flood", (0, 0), 40),
    # 导航找空间图标
    ("nav/search_active.png", "nav/search_active.png", "flood", (0, 0), 35),
]

for rel_in, rel_out, method, sample, tol in bg_tasks:
    path_in = os.path.join(ASSETS, rel_in.replace("/", os.sep))
    path_out = os.path.join(ASSETS, rel_out.replace("/", os.sep))
    if not os.path.exists(path_in):
        print(f"  [跳过] {rel_in} 不存在")
        continue
    img = Image.open(path_in)
    orig_mode = img.mode
    orig_size = img.size
    print(f"\n  处理: {rel_in} ({orig_size[0]}x{orig_size[1]} {orig_mode})")
    # 先备份原始（保留原始文件在解压目录）
    if method == "flood":
        img = remove_bg_flood(img, sample, tol)
    elif method == "color":
        img = remove_bg_by_color(img, sample, tol)
    # 保存
    img.save(path_out, "PNG")
    # 验证
    img2 = Image.open(path_out)
    transparent_pct = 0
    if img2.mode == "RGBA":
        data = list(img2.getdata())
        transparent_px = sum(1 for p in data if p[3] < 10)
        transparent_pct = transparent_px / len(data) * 100
    print(f"    → 完成: {img2.size[0]}x{img2.size[1]} {img2.mode}, 透明像素: {transparent_pct:.1f}%")

# ============ 3. 导航图标处理 ============
print("\n" + "=" * 60)
print("三、导航图标处理")
print("=" * 60)

# 3.1 从 Logo 截取小猪头作为"我的"导航图标（替代小熊）
print("\n--- 从 Logo 截取小猪头替代小熊 ---")
logo_path = os.path.join(SRC, "01_智约双猪标识.png")
logo = Image.open(logo_path)
lw, lh = logo.size
print(f"  Logo 原始尺寸: {lw}x{lh}")

# 先去白底
logo_rgba = logo.convert("RGBA")
logo_rgba = remove_bg_flood(logo_rgba, (0, 0), 35)

# 截取右猪（白厨师帽版，更圆润可爱）作为头像
# 假设双猪并排，右猪在右半部分
# 先尝试截取右半部分
right_pig = logo_rgba.crop((lw // 2, 0, lw, lh))
# 也截取左半部分备用
left_pig = logo_rgba.crop((0, 0, lw // 2, lh))

# 裁剪到有效区域（去除透明边距）
def trim_to_content(img):
    bbox = img.getbbox()
    if bbox:
        return img.crop(bbox)
    return img

right_pig = trim_to_content(right_pig)
left_pig = trim_to_content(left_pig)
print(f"  右猪裁剪后: {right_pig.size}")
print(f"  左猪裁剪后: {left_pig.size}")

# 调整为正方形（居中），目标 120x120
def to_square(img, size=120):
    w, h = img.size
    square = Image.new("RGBA", (max(w, h), max(w, h)), (0, 0, 0, 0))
    square.paste(img, ((max(w, h) - w) // 2, (max(w, h) - h) // 2))
    return square.resize((size, size), Image.LANCZOS)

# 使用右猪（白厨师帽）作为"我的"图标 - 选中版（酒红色调）
mine_active = to_square(right_pig, 120)
# 选中版：保持原色（小猪本身粉白色 + 厨师帽白色），但给整体加一层酒红色调
# 实际上 tabBar 选中图标应该是单色酒红
# 将小猪转为酒红色单色版
def to_single_color(img, color):
    """将非透明像素转为指定颜色"""
    img = img.copy()
    data = img.getdata()
    new_data = []
    r, g, b = color
    for item in data:
        cr, cg, cb, ca = item[:4]
        if ca > 10:
            new_data.append((r, g, b, ca))
        else:
            new_data.append((0, 0, 0, 0))
    img.putdata(new_data)
    return img

# 酒红色选中版
WINE = (184, 48, 58)  # #B8303A
GRAY_BROWN = (101, 77, 64)  # #653D30 深咖灰

mine_active_red = to_single_color(mine_active, WINE)
mine_inactive_gray = to_single_color(mine_active, GRAY_BROWN)

mine_active_red.save(os.path.join(ASSETS, "nav", "mine_active.png"), "PNG")
mine_inactive_gray.save(os.path.join(ASSETS, "nav", "mine.png"), "PNG")
print(f"  mine_active.png: {mine_active_red.size} (酒红色小猪头)")
print(f"  mine.png: {mine_inactive_gray.size} (灰咖色小猪头)")

# 3.2 处理 home 和 search 的选中/未选中版本
print("\n--- 处理 home / search 选中+未选中版本 ---")

# home（房子图标，原图已是酒红色）→ 选中版保持，未选中版转灰
home_active = Image.open(os.path.join(ASSETS, "nav", "home_active.png"))
home_active_rgba = home_active.convert("RGBA")
home_active_rgba = remove_bg_flood(home_active_rgba, (0, 0), 40)
home_active_rgba = trim_to_content(home_active_rgba)
home_active_sq = to_square(home_active_rgba, 120)
home_active_red = to_single_color(home_active_sq, WINE)
home_inactive_gray = to_single_color(home_active_sq, GRAY_BROWN)
home_active_red.save(os.path.join(ASSETS, "nav", "home_active.png"), "PNG")
home_inactive_gray.save(os.path.join(ASSETS, "nav", "home.png"), "PNG")
print(f"  home_active.png: {home_active_red.size}")
print(f"  home.png: {home_inactive_gray.size}")

# search（放大镜图标）→ 选中版酒红，未选中版灰咖
search_active = Image.open(os.path.join(ASSETS, "nav", "search_active.png"))
search_active_rgba = search_active.convert("RGBA")
search_active_rgba = remove_bg_flood(search_active_rgba, (0, 0), 35)
search_active_rgba = trim_to_content(search_active_rgba)
search_active_sq = to_square(search_active_rgba, 120)
search_active_red = to_single_color(search_active_sq, WINE)
search_inactive_gray = to_single_color(search_active_sq, GRAY_BROWN)
search_active_red.save(os.path.join(ASSETS, "nav", "search_active.png"), "PNG")
search_inactive_gray.save(os.path.join(ASSETS, "nav", "search.png"), "PNG")
print(f"  search_active.png: {search_active_red.size}")
print(f"  search.png: {search_inactive_gray.size}")

# 删除临时小熊文件
bear_temp = os.path.join(ASSETS, "nav", "mine_bear_temp.png")
if os.path.exists(bear_temp):
    os.remove(bear_temp)
    print(f"  已删除临时小熊文件: mine_bear_temp.png")

# ============ 汇总 ============
print("\n" + "=" * 60)
print("四、处理完成汇总")
print("=" * 60)
for root, dirs, files in os.walk(ASSETS):
    for f in sorted(files):
        if f.endswith(".png"):
            p = os.path.join(root, f)
            rel = os.path.relpath(p, ASSETS)
            try:
                img = Image.open(p)
                print(f"  {rel}: {img.size[0]}x{img.size[1]} {img.mode} {os.path.getsize(p)}B")
            except:
                print(f"  {rel}: {os.path.getsize(p)}B (读取失败)")
