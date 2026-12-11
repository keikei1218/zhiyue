# 阶段七：场地数据可读性改造 + 学生端场地浏览与预约产品化 交付报告

> 项目：智约平台（zhiyue）
> 分支：main
> Alembic 版本：`0007_venue_productization` (head)
> 数据库：MySQL `zhiyue`（未切换 SQLite）

---

## 1. 原始 Venue 数据模型

阶段七改造前的 `Venue` ORM（`backend/app/models/venue.py`）字段：

| 字段 | 类型 | 说明 |
|---|---|---|
| id | int PK | 内部标识 |
| name | String(100) | 场地名称（历史数据多为技术编码） |
| location | String(200) | 位置（可空） |
| status | String(16) | ENABLED / DISABLED |
| college_id | FK | 所属学院（可空） |
| capacity | Integer | 容量（可空） |
| description | Text | 描述（可空） |
| created_at / updated_at | DateTime | 时间戳 |

**缺口**：缺少 `display_name`（可读名称）、`category`（分类）、`building`（建筑）、`floor`（楼层）、`room_label`（房间号）、`equipment`（设备）、`image_url`（图片）、`publication_status`（发布状态）、`source`（数据来源）等产品化展示与治理字段。

---

## 2. 原始数据库真实场地数量

盘点（只读，非历史报告数量）：

| 项目 | 真实数量 |
|---|---|
| 场地总数 | **103** |
| 可读名称场地 | **0**（全为测试/压测遗留） |
| 开放时间 | 103 条 |
| 维护记录 | 0 条 |
| 预约 | 10028 条 |
| 学院 | 2 |
| 用户 | 29 |

103 个场地构成：
- `S42_PERF_*`：90 个（性能压测遗留）
- `S42_FUNC_*`：10 个（功能测试遗留）
- `DEV场地*`：2 个
- `S45T*`：1 个

**结论**：数据库并非「缺数据」，而是「被历史测试/压测数据污染，没有任何真实可读的校园场地」。

---

## 3. 原始场地字段缺口

| 字段 | 是否缺失 | 处理 |
|---|---|---|
| display_name | 缺 | 新增 |
| category | 缺 | 新增（受控枚举） |
| building | 缺 | 新增 |
| floor | 缺 | 新增 |
| room_label | 缺 | 新增 |
| equipment | 缺 | 新增（JSON，受控枚举） |
| image_url | 缺 | 新增 |
| publication_status | 缺 | 新增 |
| source | 缺 | 新增（数据来源标识） |

---

## 4. 新增/复用的分类字段

- 新增字段：`display_name`、`category`、`building`、`floor`、`room_label`、`equipment`（JSON）、`image_url`、`publication_status`、`source`。
- 新增常量模块 `backend/app/core/venue_catalog.py`，定义受控枚举：

**场地分类（category）**：
- `STUDY_ROOM` → 自习空间
- `GROUP_ROOM` → 小组研讨室
- `ACTIVITY_ROOM` → 活动空间
- `CLASSROOM` → 普通教室
- `OTHER` → 其他/未分类（安全兜底）

**发布状态（publication_status）**：
- `DRAFT` → 草稿（默认，不进学生公开列表）
- `PUBLISHED` → 已发布
- `DISABLED` → 已下架

**设备（equipment，受控枚举）**：
- `PROJECTOR` → 投影仪、`WHITEBOARD` → 白板、`AIR_CONDITIONING` → 空调、`WIFI` → 无线网络、`SOUND_SYSTEM` → 音响系统、`VIDEO_CONFERENCE` → 视频会议、`SCREEN` → 大屏

---

## 5. 数据回填结果

- 迁移 `0007_venue_productization.py` 将**全部 103 个历史场地**回填为 `publication_status = DRAFT`、`source = LEGACY`。
- 历史场地不进入学生端公开列表（隔离）。
- 未删除、未 TRUNCATE、未 DROP 任何业务表。

---

## 6. DEMO 场地和开放时间数量

新建幂等 seed `backend/scripts/seed_phase7_demo.py`：

| 项目 | 数量 | 要求 | 达标 |
|---|---|---|---|
| 演示场地 | **3** | ≥3 | ✅ |
| 开放时间规则 | **5** | ≥5 | ✅ |
| 历史预约 | **10** | ≥10 | ✅ |

演示场地明细（`source=DEMO`，`publication_status=PUBLISHED`）：

| id | display_name | category | capacity |
|---|---|---|---|
| 1509 | 演示·静音自习室 101 | STUDY_ROOM | 30 |
| 1510 | 演示·小组研讨室 201 | GROUP_ROOM | 8 |
| 1511 | 演示·多功能活动室 301 | ACTIVITY_ROOM | 60 |

seed 特性：
- 使用正式模型与 API，非一次性临时结构。
- 明确「演示·」前缀 + `source=DEMO` 标识，不冒充学校正式开放教室。
- 幂等：按唯一标识（`source + display_name`）匹配，重复执行不重复创建。
- 只更新本 seed 拥有的 DEMO 记录，不覆盖历史数据。

---

## 7. 历史预约保护情况

- 迁移前执行 `mysqldump --single-transaction --routines --triggers --set-gtid-purged=OFF` 备份，文件：`docs/backups/zhiyue_backup_20261211_092747.sql`（2.2MB）。
- 历史 10028 条预约、AuditLog、CreditRecord 均未删除。
- 阶段四/五/六的已有实现与提交历史未被重写。

---

## 8. 新增/复用 API

### 复用（增强）
| 接口 | 变更 |
|---|---|
| `GET /api/venues` | 增加 `category` / `keyword` / `capacity_min` 筛选；默认只返回 `PUBLISHED` + `ENABLED` 场地 |
| `GET /api/venues/{id}` | 返回完整展示字段 + 中文映射（`category_label`、`equipment_labels`、`display_name_label`），兼容 admin-web |
| `GET /api/venues/available` | 增加 `publication_status=PUBLISHED` 过滤；返回 `display_name`（回退 `name`）；空档算法不变 |
| `GET /api/admin/venues` | 增加 `category` / `keyword` 筛选 |

### 新增
| 接口 | 说明 |
|---|---|
| `GET /api/venues/categories` | 受控分类列表（含中文映射），供前端分类入口使用 |
| `POST /api/admin/venues` | 扩展支持新字段，默认 `DRAFT` + `source=OFFICIAL` |
| `PATCH /api/admin/venues/{id}` | 扩展支持新字段 |
| `PATCH /api/admin/venues/{id}/publication` | 发布/下架（PUBLISHED / DISABLED / DRAFT） |

---

## 9. 小程序页面改造

| 页面 | 状态 |
|---|---|
| 首页 `pages/index` | 重构：品牌 + 搜索 + 分类入口 + 场地卡片 + 底部导航 |
| 场地列表 `pages/venues` | 新增：分类筛选 + 搜索 + 卡片 |
| 场地详情 `pages/venue-detail` | 新增：完整信息 + 进入空档查询 |
| 空档查询 `pages/availability` | 增强：`venue_id` 置顶、中文名展示 |
| 我的预约 `pages/my-bookings` | 中文状态统一（CHECKED_IN→使用中） |
| 预约详情 `pages/booking-detail` | 中文状态统一 |

- `app.json` 增加 tabBar（首页 / 找空间 / 我的）与新页面注册。
- 新增 `utils/dict.js` 统一中文映射层（分类/设备/状态），避免各页面重复翻译。

---

## 10. 用户技术字段隔离结果

学生端页面不再直接暴露：
- `venue_id`、`VENUE_001`、`MEETING_ROOM`、`AVAILABLE`、原始设备 JSON、英文状态、数据库错误码。

映射（枚举以实际为准，未知值安全兜底）：

| 原始值 | 中文展示 |
|---|---|
| MEETING_ROOM / GROUP_ROOM | 小组研讨室 |
| STUDY_ROOM | 自习空间 |
| ACTIVITY_ROOM | 活动空间 |
| WHITEBOARD | 白板 |
| PROJECTOR | 投影仪 |
| AVAILABLE | 可预约 |
| CHECKED_IN | 使用中 |
| NO_SHOW | 爽约 |
| （未知值） | 其他场地 / 状态未知 |

---

## 11. 前后端联调结果

真实 HTTP 联调（uvicorn + curl）全部通过：

1. ✅ 首页从后端获取场地（`GET /api/venues` 返回 3 个 PUBLISHED 场地）
2. ✅ 分类筛选得到真实结果（`category=GROUP_ROOM` → 1 个）
3. ✅ 搜索场地正常（`keyword=研讨` → 命中「演示·小组研讨室 201」）
4. ✅ 场地卡片显示中文名称
5. ✅ 详情展示真实字段（中文映射）
6. ✅ 空档查询复用现有算法，只返回 PUBLISHED 场地，显示 `display_name`
7. ✅ 预约提交使用原有 API（未重建预约业务）
8. ✅ 「我的预约」显示中文场地名（「演示·多功能活动室 301」等）

---

## 12. 测试结果

| 项目 | 结果 |
|---|---|
| 新增阶段七测试 `test_s7_venue_productization.py` | **10 passed** |
| 全量测试 | **434 passed / 0 failed / 0 errors** |
| JS 语法校验（node --check） | 全部通过 |
| JSON 语法校验 | 全部通过 |
| Python 编译（py_compile） | 全部通过 |

阶段五/六无回归（S52 测试修复了 fixture 的 `publication_status` 后全绿）。

---

## 13. Git 变更

待提交（见最终收尾报告）。

---

## 14. 未完成和阻塞事项

- 微信开发者工具真机验收尚未执行（需用户手动在工具内确认页面渲染与交互）。
- admin-web 场地管理页面的新字段编辑 UI 尚未同步（后端 API 已就绪，前端管理端改造属后续）。
- 真实校园教室照片缺失，前端统一使用类别图标/渐变占位，未虚构实景图片。
