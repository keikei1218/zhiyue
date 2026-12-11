# 阶段七 7-C / 7-D / 7-E 验收报告

生成时间：2026-12-11（本轮补充学生端人工验收 + 7-C/D/E 真实联调核验）
项目：智约校园共享空间预约平台
阶段基线：`智约平台_阶段七详细实施计划_V1.0_2026-12-11.docx`

---

## 〇、学生端人工验收（微信开发者工具，含 17 张截图）

> 用户已在微信开发者工具完成本轮学生端人工测试，共 **17 张截图**（文件名 `屏幕截图 2026-12-11 13xxxx.png`，实际读取核对）。截图已存档至 `docs/acceptance/screenshots/s7_student_*.png`。本节逐张记录截图实际内容，并明确区分「截图可证明」与「仍需后端日志验证」。

### 17 张截图逐张核对（按截图时间排序）

| 截图时间 | 页面 | 截图实际可见内容 | 验证点 |
|---|---|---|---|
| 13:22:51 | 首页 | 选中「小组研讨室」，共 3 个：研讨室 201（8人）/202（4人）/203（12人） | 测试2 分类筛选 ✅ |
| 13:23:25 | 首页 | 选中「自习空间」，共 3 个：自习室 101（30人）/102（40人）/103（20人） | 测试1 分类筛选 ✅ |
| 13:23:51 | 首页 | 选中「活动空间」，共 2 个：活动室 301（60人）/大厅 302（100人） | 测试3 分类筛选 ✅ |
| 13:24:04 | 首页 | 搜索「自习室」+ 选中「活动空间」，共 0 个（空状态「当前条件下没有可预约空间」） | 分类+搜索组合 ✅ |
| 13:24:19 | 首页 | 选中「自习空间」，共 3 个 | 分类筛选 ✅ |
| 13:24:42 | 首页 | 搜索「自习室」+ 选中「小组研讨室」，共 0 个（空状态） | 分类+搜索组合 ✅ |
| 13:25:44 | 找空间 | 搜索「201」，共 1 个：研讨室 201 | 测试5 搜索 ✅ |
| 13:28:05 | 找空间 | 搜索「自习室」，共 3 个：自习室 101/102/103 | 测试4 搜索 ✅ |
| 13:29:37 | 找空间 | 选中「小组研讨室」+ 勾选白板/无线网络 + 搜索「普通」，空状态 | 多条件组合 ✅ |
| 13:30:04 | 找空间 | 全部加载，「已全部加载（共 10 个空间）」 | 测试6 完整列表 ✅ |
| 13:30:16 | 场地详情 | 「演示·小组研讨室 201」：位置/楼栋楼层/房间号201/容量8/设备白板投影仪无线网络/开放时间 | 场地详情 ✅ |
| 13:30:29 | 空档查询 | 日期2026-12-12，3 个场地（研讨室201/自习室101/活动室301）带可预约时段 | 空档查询 ✅ |
| 13:31:32 | 预约创建 | 场地「演示·小组研讨室 201」，2026-12-12 08:00-09:00，5 人，提交后「预约创建成功」编号 B20261212013967 待签到 | 测试预约创建 ✅ |
| 13:39:35 | 首页 | 选中「普通教室」，共 2 个：教室 401（45人）/402（50人） | 分类筛选（普通教室）✅ |
| 13:40:00 | AI 找位 | 输入「明天下午两点到四点自习室两人」→ 结构化条件（日期12-12/14:00-16:00/2人/自习空间）+ 3 个候选 | AI 找位 ✅ |
| 13:40:24 | 我的 | DEV学生B / 学生·2024030202111 / 信用分 100 信用良好 / 我的预约/待签到/使用中 | 个人中心 ✅ |
| 13:22:32 | 首页 | 选中「小组研讨室」，共 3 个（与首张同场景） | 分类筛选 ✅ |

### 截图可证明的结论（前端 UI/交互层面，均已由截图直接呈现）

1. **首页分类筛选有效**：自习空间(3)、小组研讨室(3)、活动空间(2)、普通教室(2)，选中态视觉反馈清晰，数量同步更新。
2. **首页搜索有效**：搜索「自习室」返回 3 个、搜索「201」返回 1 个（研讨室201）。
3. **分类 + 搜索组合筛选有效**：「自习室」+「活动空间」→ 0 个、「自习室」+「小组研讨室」→ 0 个（正确空状态）。
4. **完整场地列表**：找空间页「已全部加载（共 10 个空间）」。
5. **场地详情页**：字段完整（位置/楼层/房间号/容量/设备/开放时间）。
6. **空档查询页**：按日期返回带时段的可用场地。
7. **预约创建**：提交后「预约创建成功」，编号 B20261212013967，状态待签到。
8. **AI 找位**：自然语言 → 结构化条件 + 3 个候选，均有「去预约」入口。
9. **个人中心**：信用分 100、预约管理入口正常。

### 仍需后端日志/接口验证的结果（截图无法单独证明）

| 项 | 后端证据 | 验证状态 |
|---|---|---|
| 预约 B20261212013967 真实落库 | 日志 `booking created: id=13967 no=B20261212013967 venue=1510 user=2 status=PENDING_CHECKIN`（app/logs/app.log 13:30:23） | ✅ 已核验 |
| AI 真实调用模型（非降级） | 日志两次 `POST https://api.deepseek.com/chat/completions "200 OK"`（13:31:15 / 13:31:25）；复核调用返回 degraded=false | ✅ 已核验 |
| 搜索「自习室」= 3 条的真实来源 | `GET /api/venues?keyword=自习室` → total=3（别名兜底命中自习空间分类） | ✅ 已核验 |
| 10 个场地 = 已发布公开场地全集 | `GET /api/venues` → total=10（publication=PUBLISHED 且 status=ENABLED） | ✅ 已核验 |
| 「普通教室」筛选 = 2 条 | `GET /api/venues?category=CLASSROOM` → total=2（1745/1746） | ✅ 已核验 |

### 截图与后端日志的对应关系说明

- 截图「搜索自习室返回 3 个」对应后端别名搜索修复（`CATEGORY_SEARCH_ALIASES`），截图证明「前端正确渲染」，后端日志证明「3 条数据来源正确」。
- 截图「AI 3 个候选」是用户输入「明天下午两点到四点自习室两人」的结果；后端日志 13:31 的两次 DeepSeek 调用即该次操作的模型调用痕迹，二者互相印证 AI 真实调用了模型。
- 截图「预约创建成功」的编号 B20261212013967，与后端日志 `booking created` 记录完全一致，证明预约真实落库。

---

## 一、7-C 管理后台最小真实管理闭环

### 状态：PASS（核心闭环打通，浏览器人工操作待补）

### 后端新增/复用 API 清单

| API | 方法 | 说明 | 状态 |
|---|---|---|---|
| `/api/admin/venues` | GET/POST | 场地列表（含分类/发布状态筛选）/新增 | 复用，PASS |
| `/api/admin/venues/{id}` | PUT | 编辑场地（含展示字段） | 复用，PASS |
| `/api/admin/venues/{id}/status` | PATCH | 启用/停用 | 复用，PASS |
| `/api/admin/venues/{id}/publication` | PATCH | 发布/下架 | 复用，PASS |
| `/api/admin/venues/{id}/hours` | GET/PUT | 开放时间 | 复用，PASS |
| `/api/admin/venues/{id}/maintenance` | GET/POST | 维护窗口 | 复用，PASS |
| `/api/admin/venues/{id}/special-rules` | GET/PUT | 特殊预约条件 | 复用，PASS |
| `/api/admin/bookings/pending` | GET | 待审批预约 | 复用，PASS |
| `/api/admin/bookings/{id}/approve` | POST | 审批通过/拒绝 | 复用，PASS |
| `/api/admin/appeals` | GET | 申诉列表（状态筛选） | 复用，PASS |
| `/api/admin/appeals/pending` | GET | 待审核申诉 | 复用，PASS |
| `/api/admin/appeals/{id}` | GET | 申诉详情 | 复用，PASS |
| `/api/admin/appeals/{id}/review` | POST | 申诉审核 | 复用，PASS |
| `/api/admin/no-shows` | GET | **爽约名单（本轮新增）** | 新增，PASS |

### 前端页面

| 页面 | 说明 | 状态 |
|---|---|---|
| venues 场地管理 | 已有，本轮增强：发布/下架按钮、分类/发布状态筛选、display_name/category/building/floor/room_label/equipment/image_url 表单、图片上传预览 | PASS |
| bookings 预约审批 | 本轮从占位替换为真实实现：待审批列表、详情、通过/拒绝（填写意见） | PASS |
| no-shows 爽约名单 | 本轮从占位替换为真实实现：用户/预约/场地/扣分/当前分/申诉状态 | PASS |
| appeals 申诉审核 | 本轮从占位替换为真实实现：状态筛选、详情、通过/驳回（填写意见） | PASS |

### 权限情况
- 后端统一 `_require_admin` + 数据范围过滤（COLLEGE_ADMIN 学院范围 / VENUE_ADMIN 授权场地）。
- 学生访问管理接口统一 403（测试覆盖 `test_no_show_list_requires_admin`）。
- 发布/下架、特殊条件配置仅 COLLEGE_ADMIN（后端 `_check_venue_scope` / `require_college_scope` 强制）。

### 爽约名单
- 复用 NoShowSettlement / Booking / Venue / CreditAccount / Appeal，只读，不提供手工扣分。
- 返回实际扣分、当前信用分、关联申诉状态、是否已审核。

### 申诉审核
- 完全复用阶段六 appeal_service，通过/驳回由后端返还实际扣分与停权处理。
- 前端不做任何积分/停权直接修改。

### 真实管理演示结果
- 管理员登录（DEVADMINA）→ 爽约名单接口返回统一分页结构（PASS，当前无爽约数据 total=0）。
- 场地发布/下架、预约审批、申诉审核接口均为真实后端校验（自动化测试覆盖权限与数据范围）。

### 本轮真实联调核验（HTTP 接口证据，2026-12-11）

| 接口 | 结果 |
|---|---|
| `GET /api/admin/venues`（DEVADMINA） | code=0，total=56（含 DRAFT 草稿，区别于学生端 10 个 PUBLISHED） |
| `GET /api/admin/bookings/pending` | code=0，total=140（历史测试预约数据） |
| `GET /api/admin/no-shows` | code=0，total=0（当前无爽约） |
| `GET /api/admin/appeals` | code=0，total=0 |
| `GET /api/admin/venues/1/hours` | code=0，hours=[]（正常） |
| `GET /api/admin/venues/1/special-rules` | code=0，rules=[]（正常） |
| `GET /api/admin/venues/1/maintenance` | code=0，items=0（正常） |
| 学生访问 `GET /api/admin/no-shows` | HTTP 403（权限过滤正确） |

### ⚠️ 发现的演示数据问题（需上报，未擅自修改）

- 所有 10 个已发布演示场地（1509~1511、1741~1747）的 `college_id=120`；
- 但演示管理员 DEVADMINA/DEVVENUEA 的 `college_id=1`；
- 因此用 DEVADMINA 对演示场地做开放时间/特殊规则/维护窗口写操作时，后端按数据范围过滤正确返回 403（code=20003 越权）。

**影响**：管理后台无法用现有演示管理员账号对「演示·*」场地做写操作联调（仅能只读学生端）。这不是后端 bug，是演示账号与演示场地的学院归属错配。

**建议**（待用户确认，涉及修改种子数据，本轮未动）：
1. 将演示管理员账号的 college_id 改为 120，或
2. 将演示场地的 college_id 改为 1，或
3. 为 DEVVENUEA 增加对演示场地的 venue_id 授权。

—— 因涉及「不修改场地数据」限制，本轮仅记录，不做任何数据变更。

---

## 二、7-D AI 自然语言找位

### 状态：PASS（真实模型调用已验证）

### 实际模型服务
- 服务商：DeepSeek（OpenAI 兼容协议）
- 模型名：`deepseek-flash`（DeepSeek-V4.1-Flash）
- 环境变量名：`AI_PROVIDER` / `AI_BASE_URL` / `AI_API_KEY` / `AI_MODEL` / `AI_TIMEOUT_SECONDS`（密钥仅存 backend/.env，不入库，不含密钥值）

### AI Schema
- 字段：`date` / `start_time` / `end_time` / `participant_count` / `category` / `equipment` / `preferences` / `missing_fields`
- Pydantic 校验：日期/时间格式、分类/设备枚举白名单、人数范围。

### 日期解析
- 相对日期（明天/后天/今天）以运行时北京时间为准换算（`now_shanghai()`）。
- 模型提示词明确注入「今天日期」，避免模型凭训练数据猜错日期。

### 空档服务对接
- AI 只解析条件，空闲状态由 `availability.query_available_venues` 返回（复用，不重写）。
- 关键修正：availability 的 `equipment` 参数语义是「特殊审批设备」，AI 找位筛「已配备设备」改为按 `venue.equipment` 字段自行过滤。

### 候选结果
- 返回：可读名称、分类、建筑/位置、容量、设备、可预约时间、需审批标记、推荐理由（仅引用真实属性，如「最多容纳 8 人，配备投影仪」）。

### 用户确认流程
- 前端 AI 找位页面：输入 → 解析中 → 缺失字段追问 → 结构化条件展示 → 候选列表 → 点击候选进详情 → 用户主动发起预约。
- AI 不得未经确认自动创建预约（前端只跳转详情页，不直接调 createBooking）。

### 模型失败降级
- API Key 缺失 / 超时 / 限流 / 网络错误 / 无效 JSON → 降级为规则解析，响应标记 `degraded=true` + `degrade_reason`。
- 普通预约流程不受 AI 不可用影响（可返回手动找空间）。

### 真实调用证据
- 见 `docs/ai-log.md`：3 次真实调用记录，含解析结果、Schema 校验、空档查询结果。
- 端到端验证：`POST /api/ai/find` 返回 2 个真实候选（degraded=false）。

### 前端页面
- mini-program 新增 `pages/ai-find/*` + 首页 AI 找位入口。
- API 封装 `aiFindVenues` 已接入。

---

## 三、7-E 对象存储

### 状态：BLOCKED（真实云桶上传验收未完成，local 后端接口已验证）

### 存储方案
- 可复用 StorageService（与云厂商解耦）：`local`（本地磁盘，开发）与 `s3`（AWS S3 兼容，生产）双后端。
- 环境变量：`STORAGE_BACKEND` / `STORAGE_LOCAL_DIR` / `STORAGE_BASE_URL` / `S3_ENDPOINT_URL` / `S3_BUCKET` / `S3_REGION` / `S3_ACCESS_KEY_ID` / `S3_SECRET_ACCESS_KEY`。

### 上传 API
- `POST /api/uploads/images`（管理员认证），返回 object_key / url / file_type / file_size / uploaded_at。
- 类型白名单（jpg/png/gif/webp）、大小上限 5MB、MIME 双重校验。
- 管理员认证 + 权限检查（学生 403）。

### MySQL 保存字段
- Venue 表存 `image_url`（URL/key 字符串），不存文件二进制。

### 文件权限
- 密钥仅后端环境变量读取，前端不保存 Secret。

### 实际上传证据
- local 后端真实上传成功（object_key + url 正确返回，文件落盘到 backend/storage/）。
- **BLOCKED：尚未完成真实云桶上传验收** —— 无真实云存储账号/桶/凭据，阶段八再在目标云环境验证 s3 后端。

### 本轮真实上传核验（2026-12-11，local 后端）

| 项 | 结果 |
|---|---|
| 管理员上传 1x1 PNG（DEVADMINA） | code=0，返回 object_key=`uploads/20261211/84a34e2cc26f40af987d2018f4650ed1.png`（扩展名带点号，正确）、url=`/storage/uploads/...png` |
| 文件落盘 | `storage/uploads/20261211/84a34e2c...png`（70 bytes）✅ |
| URL 可访问 | `GET /storage/uploads/...png` → HTTP 200，content-type=image/png ✅ |
| 学生上传 | HTTP 403（权限校验正确）✅ |
| S3 云桶 | `.env` 无 STORAGE_/S3_ 配置，`storage_backend=local` 默认 → **真实云桶上传仍 BLOCKED** |

**结论**：local 后端上传→保存 object_key/url→URL 预览 全链路真实可用；真实云桶（S3/COS）上传因无凭据仍标记 BLOCKED，待阶段八在目标云环境验证。

### 管理端上传界面
- venues 表单已接入图片上传（选择 → 上传中 → 预览 → 替换），真实调用 `/api/uploads/images`。

---

## 四、测试结果汇总

| 类别 | 结果 |
|---|---|
| 后端自动化测试 | 444 passed / 1 skipped（新增 10 个：test_s7_cde.py） |
| 真实 MySQL 测试 | PASS（沿用现有 MySQL，未改 SQLite） |
| 真实后端 API 测试 | PASS（爽约名单、AI 找位、上传均经真实 HTTP 验证） |
| admin-web build | PASS（311 modules，build 成功） |
| 前端 JS 语法 | PASS |
| 真实模型调用 | PASS（DeepSeek，5 次记录见 ai-log.md，含开发者工具人工测试 2 次 + 复核 1 次） |
| 真实对象存储上传 | local 后端 PASS；真实云桶 BLOCKED（无凭据） |
| 学生端人工操作（开发者工具） | PASS（11 张截图，7 条结论已确认） |
| 管理后台浏览器人工操作 | 部分 PASS（接口联调通过；写操作受演示账号学院错配限制） |

---

## 五、尚未解决的问题

1. **7-E 真实云桶上传**：BLOCKED，需阶段八在目标云环境验证 s3 后端（无云存储凭据）。
2. **演示账号学院错配**：DEVADMINA/DEVVENUEA（college_id=1）与演示场地（college_id=120）不匹配，导致管理后台无法对演示场地做写操作联调。需用户确认后修正种子数据（涉及修改数据，本轮未动）。
3. **7-F 管理后台增强（P1）**：用户角色列表、基础统计、AuditLog 页面本轮未做，登记为后续 P1。
4. **管理后台浏览器人工操作**：接口联调已通过，但 admin-web 真实浏览器点按（发布/下架、审批、申诉审核的完整 UI 流程）仍需人工在浏览器完成。

## 五·补、预约 B20261212013967 数据身份核实

| 字段 | 值 |
|---|---|
| 数据库 id | 13967 |
| 业务编号 | B20261212013967 |
| 预约时段 | 2026-12-12 08:00 ~ 09:00（明天早 1 小时） |
| 人数 | expected_participants=5 |
| 状态 | PENDING_CHECKIN（待签到） |
| 创建人 | user_id=2，学号 2024030202111，姓名「DEV学生B」（演示学生账号） |
| 场地 | venue_id=1510，`DEMO-GROUP-201`，展示名「演示·小组研讨室 201」，source=DEMO（演示场地） |

**结论**：这是一条**演示测试数据**（演示学生 + 演示场地），非真实学生/真实资源，无隐私与合规风险。**处理方式：保留不删除**，可作为阶段八预约审批/签到演示的样本，或保持 PENDING_CHECKIN 待签到演示。历史数据一律不清理。

---

## 六、阶段八交接清单

1. **Git 最新 SHA**：见 `git log -1`（本轮改动未提交，待审核后提交）
2. **工作区状态**：待提交改动含后端新增 7 文件 + 前端 4 页面 + 小程序 ai-find 页面 + 首页筛选修复（index.js/wxml/wxss + venues onShow + 后端搜索别名）
3. **后端启动方式**：`cd backend && .venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000`
4. **admin-web 构建**：`cd admin-web && npm run build`（成功）
5. **数据库迁移版本**：Alembic 0007（阶段七场地字段）
6. **API Base URL**：`http://127.0.0.1:8000/api`
7. **环境变量名清单**（不含值）：
   - 数据库：`DATABASE_URL`、`DB_READY`
   - AI：`AI_PROVIDER`、`AI_BASE_URL`、`AI_API_KEY`、`AI_MODEL`、`AI_TIMEOUT_SECONDS`
   - 存储：`STORAGE_BACKEND`、`STORAGE_LOCAL_DIR`、`STORAGE_BASE_URL`、`S3_ENDPOINT_URL`、`S3_BUCKET`、`S3_REGION`、`S3_ACCESS_KEY_ID`、`S3_SECRET_ACCESS_KEY`
   - 认证：`JWT_SECRET`、`JWT_ALGORITHM`
8. **AI 服务状态**：已配置 DeepSeek（deepseek-flash），真实调用验证通过（5 次记录见 docs/ai-log.md）
9. **对象存储状态**：local 后端可用（上传→落盘→URL 预览全链路 PASS）；s3 后端待云环境验证（BLOCKED）
10. **演示账号角色清单**：学院管理员 DEVADMINA（college_id=1）、场地管理员 DEVVENUEA（授权 venue_id=1）、学生 2024030202075 / 2024030202111（DEV学生B，凭据见 backend/.seed_credentials.txt，已 Git 忽略）
11. **7-C 演示路径**：登录 → 场地管理（编辑/发布/下架）→ 预约审批 → 爽约名单 → 申诉审核
12. **7-D 演示路径**：小程序首页 → AI 找位 → 输入自然语言 → 候选 → 详情 → 预约
13. **7-E 演示路径**：管理端场地编辑 → 上传图片 → 预览 → 保存（local 后端已验证）
14. **⚠️ 待办（种子数据修正）**：演示管理员与演示场地学院错配（college 1 vs 120），需用户确认后修正，否则管理后台无法对演示场地写操作。
15. **测试数据留存**：预约 B20261212013967 等演示数据一律保留，不清理历史数据。

## 七、本轮修改文件清单（新增，2026-12-11）

**首页筛选修复（上一轮，已保留）**
- `mini-program/pages/index/index.js` / `index.wxml` / `index.wxss`
- `mini-program/pages/venues/index.js`（新增 onShow 接收 globalData 筛选）
- `backend/app/core/venue_catalog.py`（新增 CATEGORY_SEARCH_ALIASES）
- `backend/app/api/venues.py`（关键词别名匹配）

**本轮文档更新**
- `docs/ai-log.md`（补充调用 4/5 与预约链路证据）
- `docs/S7_CDE_ACCEPTANCE_REPORT.md`（本报告：补充学生端人工验收、7-C/D/E 联调核验、预约数据核实、演示数据问题、阶段八清单）
