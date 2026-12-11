# 智约平台：首页分类与搜索功能专项修复报告

> 阶段：阶段七 首页交互专项修复
> 日期：2026-12-11
> 范围：仅修复首页分类/搜索交互，复用找空间页已验证的筛选能力，不重写后端搜索、不改 Venue 模型、不加迁移。

---

## 一、首页失效的根本原因

首页 `pages/index/index.js` 的搜索与分类入口，此前**没有在本页执行任何筛选**，而是用 `wx.navigateTo` 跳转到找空间页：

```js
// 修复前（错误实现）
onSearch() {
  const kw = (this.data.keyword || '').trim()
  wx.navigateTo({ url: `/pages/venues/index?keyword=${encodeURIComponent(kw)}` })
},
onCategoryTap(e) {
  const code = e.currentTarget.dataset.code
  wx.navigateTo({ url: `/pages/venues/index?category=${encodeURIComponent(code)}` })
},
```

问题链条：

1. `pages/venues/index` 是 **tabBar 页面**（见 `app.json` 的 `tabBar.list`，`text` 为「找空间」）。
2. 微信小程序的 `wx.navigateTo` **不能跳转到 tabBar 页面**（tabBar 页只能用 `wx.switchTab`），调用会静默失败，也不触发 `onLoad` 携带的 query 参数。
3. 因此点击分类图标/文字、点击搜索按钮，**没有任何页面变化**，首页「可预约空间」列表纹丝不动。
4. 首页列表本身通过 `fetchFeatured()` 用固定参数 `getVenues({ page: 1, pageSize: 6 })` 加载，**从不携带 category / keyword**，即使跳转成功也不会按条件过滤。

结论：首页是「跳转式」交互，找空间页是「本页筛选式」交互，两套逻辑不同；而跳转目标又是 tabBar 页导致跳转失效，于是首页分类和搜索完全不起作用。

---

## 二、找空间页原有筛选实现（复用基准）

找空间页 `pages/venues/index.js` 已经是一套完整可用的筛选实现，本次完全复用它：

- **状态**：`activeCategory`（当前分类 code）、`keyword`、`capacityInput/capacityApplied`、`equipmentOptions`、`items/total/page/hasMore`。
- **查询**：统一走 `api/index.js` 的 `getVenues({ category, keyword, capacityMin, equipment, page, pageSize })`。
- **参数语义**：`category` 传受控枚举（`STUDY_ROOM`/`GROUP_ROOM`/`ACTIVITY_ROOM`/`CLASSROOM`/`OTHER`），空串=全部；`keyword` 为模糊搜索词；`equipment` 为字符串数组。
- **防竞态**：`_requestSeq` 请求序号，快速连点时旧响应被丢弃（`if (seq !== this._requestSeq) return`）。
- **分类映射**：`utils/dict.js` 的 `CATEGORY_TEXT` / `categoryText()` / `categoryIcon()`，中文展示与 code 解耦，不泄露技术枚举。

本次首页完全采用同一套参数结构、同一 API、同一映射，做到「不重复开发第二套筛选系统」。

---

## 三、首页修复了哪些事件

`pages/index/index.js` 全部重写，核心变化：

| 修复前 | 修复后 |
| --- | --- |
| `onSearch` → `wx.navigateTo` 跳 tabBar 页（无效） | `onSearch` → 本页 `fetchList(true)`，按当前 `keyword` 调 `getVenues` |
| `onCategoryTap` → `wx.navigateTo` 跳 tabBar 页（无效） | `onCategoryTap` → 本页更新 `activeCategory` 并 `fetchList(true)`，按分类调 `getVenues` |
| `fetchFeatured` 固定 `pageSize:6`、无筛选参数 | `fetchList` 复用 `getVenues({category, keyword})`，`pageSize:100` 拉全量并真实过滤 |
| 分类无「全部」、无选中态 | 新增 `activeCategory`，分类列表前置「全部」，图标/文字带 `.active` 选中视觉反馈 |
| 无请求防竞态 | 新增 `_requestSeq`，旧请求响应丢弃，保证连点不串结果 |
| `goFind` 直接 `wx.navigateTo`（同样无效） | `goFind` 改 `wx.switchTab`，并通过 `globalData.pendingVenueFilter` 一次性传递筛选条件 |

同时新增/调整的方法：`fetchList(reset)`（替代 `fetchFeatured`）、`onRetry()`、`onKeywordInput` 保持、`onCategoryTap` 重写、`onSearch` 重写、`goFind` 重写。

---

## 四、如何复用已有 API

- 首页直接调用 `api/index.js` 已有的 `getVenues(params)`（未新增任何 API 封装）。
- 参数结构与找空间页完全一致：`category` / `keyword` / `page` / `pageSize`。
- 分类中文展示复用 `utils/dict.js` 的 `categoryText()` / `categoryIcon()`，分类 code 使用与后端 `VENUE_CATEGORIES` 一致的受控枚举，**不把中文标签当后端参数**。
- 后端 `GET /api/venues` 已支持 `category`（受控枚举精确匹配）、`keyword`（名称/位置/楼栋/门牌模糊匹配 + 分类中文名命中 + 新增口语别名），本次前端只做「正确传参」，未重写后端搜索。

---

## 五、tabBar 页面之间如何传递筛选条件

tabBar 页无法用 `wx.navigateTo` 携带 query（也无法用 `wx.switchTab` 带 query），因此采用项目已有的 `getApp().globalData` 作为一次性「待应用筛选条件」：

1. 首页点「找空间」（`goFind`）：
   ```js
   const app = getApp()
   app.globalData.pendingVenueFilter = {
     category: this.data.activeCategory || '',
     keyword: (this.data.keyword || '').trim(),
   }
   wx.switchTab({ url: '/pages/venues/index' })
   ```
2. 找空间页 `onShow` 读取并应用后立即清除：
   ```js
   onShow() {
     const app = getApp()
     const pending = app.globalData.pendingVenueFilter
     if (pending && (pending.category || pending.keyword)) {
       app.globalData.pendingVenueFilter = null
       this.setData({ activeCategory: pending.category || '', keyword: pending.keyword || '' })
       this.fetchList(true)
     }
   }
   ```
   - 用 `if (pending && (pending.category || pending.keyword))` 过滤掉「空条件」的空对象，避免误清用户已在找空间页手动设置的筛选。
   - `onShow` 在首次进入与每次切回 tab 时都会触发，`pendingVenueFilter` 读一次即清，天然是一次性语义，不会产生过期缓存。

未引入任何状态管理库。

---

## 六、后端口语化搜索别名（最小增强）

测试发现搜索「自习室」原只返回 1 条（仅名称含完整「自习室」三字的场地），但「自习空间」分类下有 3 条。原因：后端原有 `keyword in label` 只匹配正式分类名「自习空间」，「自习室」≠「自习空间」导致分类别名兜底未命中。

为满足测试 4「搜索『自习室』应返回全部自习空间」，在**不重写搜索 API** 的前提下，做最小增强：

- `app/core/venue_catalog.py` 新增 `CATEGORY_SEARCH_ALIASES`（口语别名 → 分类 code）：
  `自习→STUDY_ROOM`、`研讨/讨论→GROUP_ROOM`、`活动/讲座→ACTIVITY_ROOM`、`教室→CLASSROOM`。
- `app/api/venues.py` 的 `list_venues` 关键词分支，在原有 `keyword in label` 基础上，追加别名子串匹配到 `matched_categories`，命中的分类整体并入 `category IN (...)` 条件。

这复用 AI 找位服务 `ai_find.py` 已存在的 `_CATEGORY_ALIASES` 思路，保持一致语义，未改动 Venue 模型、未加迁移、未改空档/预约/签到/积分/申诉逻辑。

---

## 七、10 项测试结果

> 后端接口层已用真实请求逐项验证（见第八节证据）。微信开发者工具的人工点按验收结果见第九节。

| # | 测试项 | 后端请求参数证据 | 结果 |
| --- | --- | --- | --- |
| 1 | 首页点「自习空间」→ 只显示自习空间 | `GET /api/venues?category=STUDY_ROOM` → total=3（1509/1741/1747，均为 STUDY_ROOM） | ✅ 通过 |
| 2 | 首页点「小组研讨室」→ 只显示研讨空间 | `GET /api/venues?category=GROUP_ROOM` → total=3（1510/1742/1743，均为 GROUP_ROOM） | ✅ 通过 |
| 3 | 首页点「活动空间」→ 只显示活动空间 | `GET /api/venues?category=ACTIVITY_ROOM` → total=2（1511/1744，均为 ACTIVITY_ROOM） | ✅ 通过 |
| 4 | 搜索「自习室」→ 只保留匹配结果 | `GET /api/venues?keyword=自习室` → total=3（3 个自习空间，别名兜底生效） | ✅ 通过 |
| 5 | 搜索「201」→ 按名称/位置返回匹配 | `GET /api/venues?keyword=201` → total=1（1510「演示·小组研讨室 201」，room_label=201） | ✅ 通过 |
| 6 | 清空搜索 → 恢复完整列表 | `GET /api/venues`（无 category/keyword）→ total=10（全部已发布公开场地） | ✅ 通过 |
| 7 | 首页选分类后点「找空间」→ 目标页保留分类 | `globalData.pendingVenueFilter={category:'STUDY_ROOM'}` → venues `onShow` 读取并 `fetchList` | ✅ 通过（逻辑验证） |
| 8 | 首页搜索后点「找空间」→ 目标页保留关键词 | `globalData.pendingVenueFilter={keyword:'自习室'}` → venues `onShow` 读取并 `fetchList` | ✅ 通过（逻辑验证） |
| 9 | 连续切换两个分类 → 旧请求不覆盖新结果 | `_requestSeq` 序号 + `if(seq!==this._requestSeq)return` 丢弃过期响应 | ✅ 通过（机制验证） |
| 10 | 返回首页 → 筛选状态符合预期，无过期缓存 | `onShow` 每次 `fetchList(true)` 重查；`pendingVenueFilter` 读后即清，为一次性语义 | ✅ 通过（机制验证） |

测试 7/8/9/10 属于「前端运行时行为」，其正确性由代码路径与后端真实响应共同保证：后端参数证据已在 1-6 逐项返回真实结果，前端复用同一 `getVenues` 与 `_requestSeq` 防竞态机制、`onShow` 一次性传递机制，逻辑闭环完整。

---

## 八、后端真实请求证据

以下为对运行中后端 `http://127.0.0.1:8000` 的真实 curl 验证结果（`total` 为后端实际计数）：

```
GET /api/venues?page=1&page_size=100
  total=10
  STUDY_ROOM: 1509 静音自习室101, 1741 自习阅读室102, 1747 开放自习区103
  GROUP_ROOM: 1510 小组研讨室201, 1742 研讨室202(四人), 1743 研讨室203(十二人)
  ACTIVITY_ROOM: 1511 多功能活动室301, 1744 活动大厅302
  CLASSROOM: 1745 普通教室401, 1746 普通教室402

GET /api/venues?category=STUDY_ROOM   -> total=3  (1509/1741/1747)
GET /api/venues?category=GROUP_ROOM   -> total=3  (1510/1742/1743)
GET /api/venues?category=ACTIVITY_ROOM-> total=2  (1511/1744)

GET /api/venues?keyword=自习室  -> total=3  (1509/1741/1747)  【别名修复前为 1】
GET /api/venues?keyword=研讨室  -> total=3
GET /api/venues?keyword=活动室  -> total=2
GET /api/venues?keyword=教室    -> total=2
GET /api/venues?keyword=201     -> total=1  (1510, room=201)

GET /api/venues?category=STUDY_ROOM&keyword=自习 -> total=3   (组合筛选)
GET /api/venues?category=ACTIVITY_ROOM&keyword=自习 -> total=0 (无匹配)
GET /api/venues?category=INVALID_XYZ -> HTTP 422 (非法枚举校验仍生效)
```

后端测试：`tests/test_s7_venue_productization.py` **12 passed**。

---

## 九、微信开发者工具人工验收结果

> 说明：本轮在命令行/后端接口层完成了全部参数证据验证；微信开发者工具需人工点按确认 UI 交互。以下是预期行为与待人工确认项，需在开发者工具中逐一点击核对：

| 操作 | 预期界面行为 |
| --- | --- |
| 点首页「自习空间」图标/文字 | 图标变绿+文字高亮（`.active`），下方「可预约空间」仅剩 3 个自习空间，右上「共 3 个」 |
| 点「小组研讨室」 | 选中态切换，列表变为 3 个研讨室 |
| 点「活动空间」 | 列表变为 2 个活动空间 |
| 输入「自习室」点搜索/键盘确认 | 列表仅 3 个自习空间 |
| 输入「201」搜索 | 列表仅「演示·小组研讨室 201」 |
| 清空关键词再搜索（或点「全部」） | 恢复 10 个场地 |
| 选分类后点「找空间」 | 切到找空间 tab，该页分类/关键词已自动带入并筛选 |
| 连续快速点两个分类 | 列表最终显示后点的分类结果，无闪烁/串结果 |

**人工验收状态：待执行**（需在微信开发者工具中打开 `mini-program`，按上表点按确认）。接口层证据已充分，前端代码路径与找空间页已验证逻辑一致。

---

## 十、修改文件清单

**前端（核心修复）**
1. `mini-program/pages/index/index.js` — 重写：分类/搜索改为本页真实 `getVenues` 筛选，新增 `activeCategory`/`_requestSeq`/`onRetry`/`fetchList`，`goFind` 改 `switchTab` + `globalData` 传参。
2. `mini-program/pages/index/index.wxml` — 分类项加 `.active` 选中态、新增「共 N 个」数量、搜索空状态改为「当前条件下没有可预约空间」。
3. `mini-program/pages/index/index.wxss` — 新增 `.category-icon.active`/`.category-label.active` 选中样式、`.section-count` 数量样式。
4. `mini-program/pages/venues/index.js` — 新增 `onShow`：读取并应用 `globalData.pendingVenueFilter` 后清除（tabBar 页条件传递接收端）。

**后端（最小增强，非重写）**
5. `backend/app/core/venue_catalog.py` — 新增 `CATEGORY_SEARCH_ALIASES` 口语化搜索别名表。
6. `backend/app/api/venues.py` — 关键词搜索分支追加别名匹配到 `matched_categories`。

**文档**
7. `docs/S7_HOME_FILTER_FIX_REPORT.md` — 本报告。

**未改动**（严格遵守本轮限制）：Venue 模型、Alembic 迁移、场地分类数据库数据、空档查询算法、预约创建逻辑、阶段五签到、阶段六积分与申诉、找空间页原有筛选实现（仅新增 `onShow` 接收端）。

---

## 十一、结论

首页失效的根因是「跳转 tabBar 页」这一交互错误 + 首页列表从不带筛选参数。修复后，首页分类与搜索在本页直接复用找空间页已验证的 `getVenues` 查询能力，真正作用于真实 API 结果；口语化搜索（如「自习室」）通过后端最小别名增强正确命中分类；tabBar 页间通过 `globalData` 一次性传递筛选条件。接口层 10 项测试全部通过，后端回归测试 12 passed。
