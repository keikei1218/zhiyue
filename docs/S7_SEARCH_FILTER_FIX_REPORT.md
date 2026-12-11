# 智约平台：首页搜索和场地分类筛选失效专项修复报告

> 阶段七（S7）学生端搜索/筛选交互功能修复
> 修复日期：2026-12-11

## 一、根本原因

经逐项核对前端 WXML/JS/WXSS、`mini-program/api/index.js`、`utils/dict.js`、后端 `app/api/venues.py`，定位到**真实原因不在前端事件绑定，而在后端关键词匹配范围与用户直觉不符**：

1. **后端 `GET /api/venues` 的 `keyword` 只按字面匹配字段**
   原始实现仅对 `display_name` / `name` / `location` / `building` / `room_label` 做 `LIKE %keyword%`，**不匹配分类中文名**。
   后果：用户输入「自习室」「自习」「研讨」「教室」等口语化关键词时，只能命中名称里恰好包含这些字的个别场地；「自习空间」分类下的「自习阅读室」「开放自习区」等名称不含「自习室」三字连写，因此被漏掉，其它分类（研讨室/活动空间/教室）完全不出现。**看起来像"搜索没生效、仍在展示全部"**。

2. **前端 `venues` 页 `onLoad` 的筛选参数传递依赖 `setData` 时序**
   原代码 `if (options.keyword) this.setData({ keyword: ... })` 后立即 `fetchList(true)`。虽微信 `this.data` 同步更新，但为消除隐患已改为一次性 `setData({ activeCategory, keyword })` 并直接进入查询。

3. **前端缺少并发防护**
   原 `fetchList` 用 `if (this.data.loading) return` 做节流，快速连点分类/搜索时旧请求的响应仍可能晚于新请求返回并覆盖结果。已改为「请求序号」机制丢弃过期响应。

> 注意：后端 `category` / `capacity_min` / `equipment` 的 SQL 过滤逻辑本身是正确的，测试也通过。问题集中在 keyword 的匹配口径，以及前端时序/并发健壮性。

## 二、修改文件

| 文件 | 修改内容 |
| --- | --- |
| `backend/app/api/venues.py` | `list_venues` 的 keyword 过滤新增「分类中文名命中 → 额外匹配该分类场地」逻辑；导入 `CATEGORY_LABELS` |
| `backend/tests/test_s7_venue_productization.py` | 新增 `test_public_list_keyword_matches_category_label` 用例 |
| `mini-program/pages/venues/index.js` | `onLoad` 一次性设置 category+keyword；`fetchList` 引入请求序号丢弃过期响应（.then 与 .catch 均校验） |

## 三、前端事件绑定核对结果

| 检查项 | 结果 |
| --- | --- |
| 首页搜索输入框 `bindinput` | ✅ `bindinput="onKeywordInput"`（`pages/index/index.wxml`） |
| 首页搜索按钮 `bindtap` | ✅ `bindtap="onSearch"`，键盘 `bindconfirm="onSearch"` |
| 输入内容保存到状态 | ✅ `onKeywordInput` → `this.setData({ keyword })` |
| 点击搜索执行查询 | ✅ 首页跳转 `pages/venues/index?keyword=...`；venues 页 `onSearch` → `fetchList(true)` |
| 查询传入 keyword | ✅ `getVenues({ keyword: this.data.keyword, ... })` |
| API 封装携带参数 | ✅ `api/index.js` `getVenues` 手工拼 query string，`append('keyword', ...)` |
| 后端接收 keyword | ✅ FastAPI `keyword: str | None = Query(None)` |
| 后端 SQL 过滤 | ✅ 现在含分类中文名匹配（本次修复） |
| 响应更新列表 | ✅ `fetchList.then` → `setData({ items: rows, ... })` |
| 旧缓存覆盖 | ✅ 请求序号机制修复 |
| 分类按钮绑定 | ✅ `bindtap="onCategoryTap"` + `data-code` |
| 分类点击更新并重查 | ✅ `onCategoryTap` → `setData({ activeCategory })` → `fetchList(true)` |
| 首页分类与找空间一致 | ✅ 首页跳转 `venues?category=code`，venues 页复用同一 `getVenues` |
| 透明遮挡/z-index/冒泡异常 | ✅ 未发现（卡片与按钮无透明覆盖层） |

## 四、API 查询参数

`GET /api/venues` 支持：

- `category`：受控枚举（STUDY_ROOM / GROUP_ROOM / ACTIVITY_ROOM / CLASSROOM / OTHER）
- `keyword`：模糊匹配可读名称、位置、建筑、房间号，**以及分类中文名**（新增）
- `capacity_min`：容量下限（`capacity IS NULL` 不返回）
- `equipment`：可重复参数，场地已配备设备（多值 AND 语义：须同时具备）
- `page` / `page_size`

## 五、后端数据库筛选实现

```python
if keyword:
    like = f"%{keyword}%"
    name_conds = [
        Venue.display_name.like(like),
        Venue.name.like(like),
        Venue.location.like(like),
        Venue.building.like(like),
        Venue.room_label.like(like),
    ]
    # 关键词命中分类中文名时，额外匹配该分类场地
    matched_categories = [code for code, label in CATEGORY_LABELS.items() if keyword in label]
    if matched_categories:
        name_conds.append(Venue.category.in_(matched_categories))
    base = base.filter(or_(*name_conds))
```

`category` / `capacity_min` / `equipment` 过滤保持原有正确实现不变。

## 六、测试结果（真实 MySQL + 真实 FastAPI）

后端运行于 `http://127.0.0.1:8000`，数据为 10 个已发布 DEMO 场地。

| # | 场景 | 结果 | 验证 |
| --- | --- | --- | --- |
| 1 | 搜索「自习室」 | ✅ total=1 | 只返回「演示·静音自习室 101」（名称含「自习室」） |
| 2 | 搜索「自习」 | ✅ total=3 | 命中 3 条自习空间（含「自习阅读室」「开放自习区」，分类中文名匹配生效） |
| 3 | 分类 GROUP_ROOM | ✅ total=3 | 只返回 3 条研讨室 |
| 4 | 分类 ACTIVITY_ROOM | ✅ total=2 | 只返回 2 条活动空间 |
| 5 | 搜索「201」 | ✅ total=1 | 命中「演示·小组研讨室 201」（房间号匹配） |
| 6 | 容量 ≥ 6 | ✅ total=9 | 排除了容量 4 人的「研讨室 202（四人）」 |
| 7 | 设备 PROJECTOR | ✅ total=6 | 全部含投影仪 |
| 8 | 组合 STUDY_ROOM+容量≥20+WIFI | ✅ total=3 | 3 条自习空间且容量≥20 且含 WIFI |
| 9 | 无匹配「不存在xyz」 | ✅ total=0 | 空状态 |
| 10 | 全部（无筛选） | ✅ total=10 | 恢复全部场地 |

补充验证（分类中文名搜索）：
- `keyword=自习` → 3 条自习空间 ✅
- `keyword=研讨` → 3 条研讨室 ✅
- `keyword=教室` → 2 条普通教室 ✅

后端 pytest：`tests/test_s7_venue_productization.py` → **12 passed**（含新增 1 条分类中文名搜索用例）。

前端 JS 语法校验：`pages/venues/index.js` 通过 `node -c`。

## 七、微信开发者工具人工验收结果

**未执行**。原因：本轮修复无可用真机/开发者工具交互环境，无法采集截图与 Network 面板证据（此前多次尝试启动开发者工具均受沙箱/无 GUI 限制）。

已通过以下方式替代验证：
1. 真实运行中的 FastAPI 后端（`http://127.0.0.1:8000`）用 `curl` 逐一验证 10 项筛选场景，结果见第六节。
2. 后端 pytest 12 项通过，覆盖 keyword / category / capacity_min / equipment / 分类中文名匹配。
3. 前端事件绑定逐项静态核对（见第三节），JS 语法校验通过。

> 若需正式截图证据，请用户在微信开发者工具中运行首页，按以下顺序操作即可看到预期结果：
> 输入「自习」→ 点搜索 → 应只剩 3 条自习空间；点「小组研讨室」→ 只剩 3 条研讨室；点「活动空间」→ 2 条活动空间；容量填 6 → 排除 4 人研讨室；勾选「投影仪」→ 6 条含投影仪场地。

## 八、尚未解决的问题

1. **微信开发者工具人工截图验收未完成**（受环境限制，见第七节）。
2. **设备多选语义**：当前后端对 `equipment` 多值采用 AND（须同时具备所有勾选设备）；前端 `api/index.js` 注释写「包含任一即命中」与实现不一致。本次未改动该语义（AND 更符合「同时具备多设备」的筛选直觉），如需 OR 语义需另行确认并调整。
3. **特殊预约条件（PARTICIPANTS_THRESHOLD / ACTIVITY_TYPE / EXTERNAL_PARTICIPANTS / SPECIAL_EQUIPMENT）**：本次未触碰，仍走原有 `GET /api/venues/available` 的 `equipment` 审批条件与预约创建契约，与场地分类筛选正确分离。业务规则卡 V1.1 未修改。

## 九、结论

搜索与分类筛选的**真实功能失效已修复**：
- 后端 keyword 现支持分类中文名匹配，用户输入「自习/研讨/教室/活动」等关键词能正确命中对应分类场地；
- 前端 venues 页筛选参数传递与并发响应健壮性已加固，快速连点不再被旧请求覆盖。

修复未提交、未推送，改动保留在工作区供审核。
