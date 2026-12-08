# 智约平台 阶段三「场地与时段管理」验收报告

| 项目 | 内容 |
|---|---|
| 文档名称 | 智约平台阶段三（场地与时段管理）验收报告 V1.0 |
| 阶段编号 | 总阶段开发实施计划「阶段 3」／第一阶段分工说明「M2」 |
| 编制日期 | 2026-12-09 |
| 编制人 | 唐子淇（阶段三主责人） |
| 参与验收 | 唐子淇（后端接口、数据模型、数据库、权限审计）；梁润怡（管理端页面、契约核对） |
| 验收依据 | 《智约平台_阶段三场地与时段管理详细执行计划_V1.0_2026-12-08.docx》第 9 节测试清单与附录 A 验收记录模板 |
| 代码基线 | `main`，验收开始时为 `5d5babd`（与 `origin/main` 同步） |
| 验收范围 | 附录 A 全部 17 项（A01–A17） |
| 运行环境 | FastAPI + Python 3.13.12（backend/.venv）；MySQL **26.10.0** 真实库 `zhiyue`（utf8mb4）；管理端 Vue 3 + Vite + Element Plus；浏览器 Chrome（headless） |

---

## 1. 总体结论

**阶段三 17 项验收项全部 PASS，未出现 FAIL 或 BLOCKED。** 阶段三 DoD（执行计划 §1.4）逐条满足：场地 CRUD 与启停用、周期开放时间、维护窗口与冲突影响清单、特殊预约条件配置、角色与学院/场地范围、操作审计全部对接真实 FastAPI 与真实 MySQL，不存在以 Mock 冒充完成的功能。

验收过程共发现 **3 类真实缺陷（4 处修复）**，均已完成修复、补充回归测试并复验通过：

| 序号 | 缺陷 | 影响 | 修复位置 |
|---|---|---|---|
| 1 | 特殊规则同类型二次保存返回 500 | 管理端二次保存同类规则必失败 | `backend/app/api/venues.py` |
| 2 | 弹窗「先赋值后重置」导致场地上下文丢失 | 开放时间/特殊条件保存静默失效，维护窗口以 null 提交 | `admin-web/src/views/venues/index.vue` |
| 3 | 维护时间提交 UTC 导致落库早 8 小时 | 维护窗口时间整体偏移，影响冲突判定 | 前端 `toBeijingIso()` + 后端时区归一化 |

证据统计（按要求分类，不使用「构建成功」代替业务验收）：

| 验证类别 | 结果 | 说明 |
|---|---|---|
| 后端自动化测试（pytest，**真实 MySQL**，非 Mock） | **182 passed**，67.81s | 阶段三 86 项 + M1 基础 96 项 |
| 接口级验收（真实 HTTP + 真实 MySQL 直查） | **121 / 121 断言 PASS** | 覆盖 A01–A14 |
| 浏览器端到端验收（Playwright + 本机 Chrome） | **35 / 35 PASS** | 覆盖 A16，15 张截图 |
| 管理端构建 | `npm run build` 通过 | venues chunk 26.39 kB |
| 微信小程序相关 | **NOT TESTED** | 阶段三范围不含，见 §8 |

---

## 2. 验收环境与数据基线

### 2.1 环境

| 项 | 值 |
|---|---|
| 后端服务 | `http://127.0.0.1:8000`（uvicorn，真实 MySQL 连接已开启） |
| 管理端服务 | `http://localhost:5173`（vite dev） |
| 数据库 | MySQL 26.10.0，database `zhiyue`，已执行迁移 `0001 → 0002 → 0003` |
| 测试账号 | `DEVADMINA`（学院 A 管理员）、`DEVVENUEA`（场地管理员，授权场地 id=1）、`DEV2024001` / `DEV2024002`（学生） |
| 账号口令 | 仅保存在本地 `backend/.seed_credentials.txt`（`.gitignore` 已忽略），验收脚本从中读取，**不硬编码、不入库** |

### 2.2 验收后数据基线（测试数据已清理）

| 表 | 计数 | 说明 |
|---|---|---|
| venues | 2 | 仅 Seed 场地 |
| venue_hours | 0 | `S37TEST%` / `S37UI%` / `N1TEST%` 数据已删除 |
| venue_maintenance | 0 | 同上 |
| venue_special_rules | 0 | 同上 |
| bookings | 0 | 验收用预约已清理 |
| audit_logs | 546 | 审计记录按设计保留（不随业务数据回滚删除） |
| users / user_roles | 4 / 4 | Seed 账号，未改动 |

场地状态已统一复位为 `ENABLED`，未遗留 `DISABLED` 的 Seed 场地。

---

## 3. 验收总表（A01–A17）

| 编号 | 验收项目 | 执行角色 / 数据 | 结果 | 证据位置 |
|---|---|---|---|---|
| A01 | 场地列表与分页 | 学院管理员 / Seed 场地 + 测试场地 | **PASS** | `s37_results.json` A01 共 13 条断言；截图 `01_college_venue_list.png` |
| A02 | 场地详情 | 学院管理员 / 已有场地；场地管理员 / 特殊条件 | **PASS** | `s37_results.json` A02 共 8 条；截图 `02_college_venue_detail.png` |
| A03 | 学院管理员新增场地 | 学院管理员；含 `college_id` 伪造尝试 | **PASS** | `s37_results.json` A03 共 9 条；截图 `03/04` |
| A04 | 学院管理员编辑所属学院场地 | 学院管理员；含跨学院拒绝 | **PASS** | `s37_results.json` A04 共 5 条；截图 `05_college_venue_edited.png` |
| A05 | 场地管理员编辑授权场地 | 场地管理员 / 已授权 venue_id=1 | **PASS** | `s37_results.json` A05 共 6 条 |
| A06 | 场地管理员跨场地操作 | 场地管理员 / 未授权 venue_id=2 | **PASS** | `s37_results.json` A06 共 9 条（7 个接口逐一拒绝） |
| A07 | 学院管理员启用 / 停用 | 学院管理员 | **PASS** | `s37_results.json` A07 共 6 条；截图 `06/07` |
| A08 | 学生访问管理场地接口 | 学生账号 / 全部管理端接口 | **PASS** | `s37_results.json` A08 共 13 条（全部 403）；截图 `15_student_403.png` |
| A09 | 开放时间读写与持久化 | 学院管理员；多时段、跨周、非法配置 | **PASS** | `s37_results.json` A09 共 14 条；截图 `08/09` |
| A10 | 维护窗口创建与查询 | 学院管理员 | **PASS** | `s37_results.json` A10 共 6 条 |
| A11 | 维护窗口与预约冲突影响清单 | 6 条多状态测试预约；半开区间边界 | **PASS** | `s37_results.json` A11 共 7 条；截图 `10_college_maintenance_affected.png` |
| A12 | 维护冲突处置策略符合双方确认规则 | 方案 B（仅识别与提示，不做破坏性处理） | **PASS** | `s37_results.json` A12 共 3 条 |
| A13 | 特殊预约条件配置 | 四类 `rule_type`；非法规则拒绝 | **PASS** | `s37_results.json` A13 共 14 条；截图 `11` |
| A14 | 关键操作 AuditLog | 六类操作；失败路径不落审计 | **PASS** | `s37_results.json` A14 共 8 条 |
| A15 | MySQL 真实集成测试 | MySQL 26.10.0 真实库 | **PASS** | 全量 `pytest -q` = 182 passed（§4.1） |
| A16 | 管理端 build 与浏览器联调 | 三类角色真实登录操作 | **PASS** | `npm run build` 通过；`browser_results.json` 35/35；截图 `01`–`15` |
| A17 | Git 文件清单 / 作者核对 | 按实际开发人分别提交 | **PASS** | 提交 `d33a638`（唐子淇）、`ddb4b54`（梁润怡），见 §9 |

### 3.1 关键验收断言的实测值（摘要）

- **A01**：列表 page_size=2 时 `total=4`、`items.length=2`、`page/page_size` 正确回显；数据范围仅返回本学院（`college_id=[1]`）；列表 `weekly_hours` 与详情完整时段逐条一致；多时段场地返回 3 条时段；未配置场地返回 `[]`；`page_size` 越界返回 422。
- **A03**：请求体伪造 `college_id=2` 时，落库仍为当前管理员学院 `college_id=1`（后端强制，不信任前端）；初始状态 `ENABLED`；`AuditLog(action='venue_create')` 同步写入；空名称、`capacity=0` 返回 422 且**无脏数据写入**（计数 5→5）。
- **A06**：场地管理员对 venue_id=2 的 `GET/PUT /hours`、`GET/POST /maintenance`、`PUT /venues/2`、`PATCH /status` 等请求全部被拒。
- **A08**：学生访问 `GET/POST /api/admin/venues`、`PUT /api/admin/venues/{id}`、`PATCH .../status`、`.../hours`、`.../maintenance`、`.../special-rules` 共 13 个请求全部 403。
- **A09**：`weekday=null`（每天通用）与多星期多时段均可保存；回读顺序为 `weekday` 升序 + `open_time` 升序；同天重叠、`open==close`、跨午夜、`null` 与具体星期混用、`weekday` 越界均被拒；服务重启后数据仍一致（真实 MySQL 持久化）。
- **A11**：6 条多状态预约中仅 `BK1`/`BK4`（活跃状态且与 14:00–16:00 重叠）被计入；已完成状态、无重叠时段均不计入；半开区间边界 `end==start`（12:00–14:00、16:00–17:00）不计入。
- **A12**：创建冲突维护窗口后，既有预约状态、时间、信用分**均未变化**，维护记录正常保存——符合执行计划 §10.1 的「方案 B」：只计算与展示影响，不自动取消、迁移、扣分。
- **A14**：`venue_create` / `venue_update`（含 before/after）/ `venue_status_change` / `venue_hours_update` / `venue_maintenance_create`（含 `affected_count`）/ `venue_special_rules_update` 六类审计完整；场地管理员操作 `operator_id=4` 为本人；校验失败时审计不增、原数据不变（业务与审计同事务）。

---

## 4. 测试分类统计

### 4.1 后端自动化测试（真实 MySQL，非 Mock）

`backend/.venv/Scripts/python.exe -m pytest -q` → **182 passed, 216 warnings in 67.81s**

| 测试文件 | 用例数 | 覆盖 |
|---|---|---|
| test_s32_venue_integration.py | 20 | 场地列表/详情/新增/编辑/启停用/权限范围 |
| test_s33_hours_integration.py | 20 | 开放时间读写、校验、持久化 |
| test_s34_maintenance_integration.py | 14 | 维护窗口、区间校验、时区归一化 |
| test_s35_special_rules_integration.py | 25 | 四类特殊条件、覆盖更新、非法拒绝 |
| test_s36_list_weekly_hours.py | 7 | 列表 `weekly_hours` 批量返回 |
| test_m12 / test_m13_integration.py | 23 | M1 认证与集成基线 |
| test_deps / test_scopes / test_security | 43 | 权限依赖、数据范围、安全 |
| test_jwt_token / test_auth_api / test_audit / test_admin_api / test_health | 30 | 令牌、登录、审计、健康检查 |

阶段三相关合计 86 项，M1 基础 96 项，未出现跳过或 xfail。

### 4.2 接口级验收（真实 HTTP + 真实 MySQL 直查）

`docs/acceptance/s37_acceptance.py` → **121 / 121 PASS**（明细 `docs/acceptance/s37_results.json`）。
按验收项分布：A01 13、A02 8、A03 9、A04 5、A05 6、A06 9、A07 6、A08 13、A09 14、A10 6、A11 7、A12 3、A13 14、A14 8。

### 4.3 浏览器端到端验收

`docs/acceptance/browser_acceptance.cjs` → **35 / 35 PASS**（明细 `docs/acceptance/browser_results.json`）。
学院管理员完整流程：登录 → 列表（含「开放时间」列）→ 详情（基础信息/开放时间/维护窗口/特殊条件三个分区）→ 新增 → 编辑 → 停用（确认框）→ 启用 → 开放时间保存后列表摘要更新 → 维护窗口创建并提示「有 1 条预约与该维护窗口时间重叠」并列出预约编号 → 特殊条件四类配置 → 刷新后仍显示已保存内容；场地管理员按钮权限与越权拒绝；学生进入管理端被拒。
关键界面截图已人工核对内容真实性（如 `10_college_maintenance_affected.png` 的受影响预约、`12_college_detail_after_reload.png` 的维护时间 14:00–16:00）。

### 4.4 构建

`admin-web`：`npm run build` 成功，`venues` chunk 26.39 kB（gzip 8.49 kB），仅存在既有的 chunk 体积提示，无错误。

---

## 5. 验收中发现并修复的缺陷

### 5.1 特殊规则同类型二次保存返回 500（后端，提交 `d33a638`）

- **现象**：管理端对同一场地第二次保存含相同 `rule_type` 的特殊条件时，接口返回 500。
- **根因**：`replace_venue_special_rules` 在同一事务内先 `db.delete(old)` 再 `db.add(new)`，SQLAlchemy UnitOfWork 的实际执行顺序为**先 INSERT 后 DELETE**，二次保存触发唯一约束 `uq_venue_special_rule_type`（MySQL 1062）。
- **修复**：删除旧规则后先 `db.flush()` 使 DELETE 落库，再插入新规则（仍在同一事务内，保证原子性）。
- **回归**：新增 `test_resave_same_rule_types_no_unique_conflict`（S3-5 由 24 → 25 项）。

### 5.2 弹窗「先赋值后重置」导致场地上下文丢失（前端，提交 `ddb4b54`）

- **现象**：开放时间弹窗标题缺少场地名；开放时间与特殊条件保存后无效果；维护窗口以 `null` 作为 `venue_id` 调接口。
- **根因**：`openHours` / `openMaintenance` / `openSpecialRules` 先给 `xxxVenueId` / `xxxVenueName` 赋值，随后调用 `resetXxx()`，而 reset 会清空这两个字段；`saveHours` / `saveSpecialRules` 因 `venueId` 为 `null` 静默 `return`。
- **修复**：三处统一改为「先 reset，再赋值」。
- **回归**：浏览器验收断言「开放时间对话框标题含场地名（venueId 未丢失）」「维护窗口对话框标题含场地名」「保存后列表摘要更新」全部 PASS。

### 5.3 维护时间时区偏差 8 小时（前后端，提交 `d33a638` + `ddb4b54`）

- **现象**：管理员选 10:00，落库为 02:00，维护窗口整体早 8 小时。
- **根因**：前端 `new Date(...).toISOString()` 提交 UTC（`2026-12-29T02:00:00.000Z`），后端按「naive 即北京时间」原样入库。
- **修复**：前端新增 `toBeijingIso()`，按东八区显式拼接 `+08:00` 提交；后端 `VenueMaintenanceCreateRequest` 增加时区归一化，带 `tzinfo` 的输入先 `astimezone(Asia/Shanghai)` 再去 `tzinfo`，显式 `+08:00` 输入保持墙钟时间不变（双端兜底，兼容其他客户端）。
- **回归**：新增 `test_utc_offset_input_normalized_to_beijing`（S3-4 由 13 → 14 项），断言 `02:00Z → 10:00` 且数据库落库为北京时间；浏览器断言维护窗口显示 14:00–16:00。

---

## 6. 实现质量实证

### 6.1 列表页 N+1 防护

管理端场地列表对**当前页**场地 ID 做一次 `IN` 批量查询取出 `weekly_hours`，避免逐行查询。实证方式：SQLAlchemy `before_cursor_execute` 事件监听，在 `page_size` 取 1 / 2 / 3 / 7 / 20 / 100 时统计 SQL 次数——**总 SQL 恒为 6 次，`venue_hours` 相关查询恒为 1 次**，随页大小线性增长的查询不存在。

### 6.2 权限与数据范围

全部管理端接口复用 M1 的 `get_current_user` / 角色依赖 / 场地范围依赖，目标资源一律由后端重新查询校验，不因请求体或路径参数声明而放行；`college_id` 不可由前端指定（A03 已实证）。前端按角色隐藏按钮只是交互层，不承担安全职责。

---

## 7. 契约修订（6 处，纯文档对齐）

本次验收对 `docs/API_CONTRACT_V1.md` 做了 6 处**文档级**修订，使契约与 S3-3 起的实际实现一致，**未改变任何接口语义**：

1. 第 1 节：补充 `PATCH /api/admin/venues/{id}/status` 在目标场地不属于本学院时统一返回 `404`/`10004` 的既定例外（不泄露资源存在性）。
2. 第 3 节公开列表：响应示例改为 `weekly_hours` 数组，并补充 `college_id` / `college_name` / `capacity` / 时间戳字段。
3. 第 3 节公开列表说明：明确旧版单值 `open_time` / `close_time` 已废弃、`weekly_hours` 为空表示未配置、`weekday` 为 `0–6` 且 `null` 表示每天通用。
4. 第 3 节公开详情：示例改为与列表 item 结构一致（含 `weekly_hours`），补充 404/`10004` 说明。
5. 第 9.1 节管理端列表：权限说明补充 `weekly_hours` 与 `page`/`page_size`/`keyword`/`status` 参数。
6. 第 9.1 节维护窗口：`affected_bookings` 示例与实现对齐；补充 403 业务码 `20003`；精简阶段四预留言。

---

## 8. 未测项、遗留问题与风险

| 编号 | 项目 | 状态 | 说明与建议 |
|---|---|---|---|
| R1 | 微信小程序预约闭环 | **NOT TESTED** | 属阶段四/五范围，阶段三不含；小程序端未在真机验证。进入阶段四时需补真机与联调证据。 |
| R2 | 维护窗口的编辑 / 删除 / 取消接口 | **BLOCKED** | 契约 §9.1 仅定义 `POST` 与查询，执行计划 §5.4 明确不得自行新增 `PUT/PATCH/DELETE`；当前仅支持创建与查询。若产品需要修改/取消，需先补契约评审。 |
| R3 | 特殊预约命中后的审批流（进入 `PENDING_APPROVAL`） | **NOT TESTED** | 阶段三只交付规则配置与存储（四类 `rule_type`），命中后的预约审批逻辑属阶段四，未实现、未验证。 |
| R4 | `/me` 返回单 role | 已知限制 | 多角色用户菜单按单一 role 显示，授权始终以后端真实角色与范围依赖为准；如需多角色 UI 需另行设计。 |
| R5 | 数据库版本 | 已知差异 | 项目基线为 MySQL **26.10.0**（非 MySQL 8.0 官方长期支持版号写法），本报告按实测版本记录；跨环境部署前需确认版本一致性。 |
| R6 | `admin-web/.env.development` 被跟踪 | 低风险 | 文件仅含 `VITE_API_BASE_URL=http://localhost:8000`，无凭据；建议后续移出跟踪并改为示例文件。 |
| R7 | 11 月早期 2 个提交作者显示为 `keikei` | 既有历史 | 该名为唐子淇的 GitHub 网页显示名，邮箱 `1946657609@qq.com` 正确；按纪律不改写已推送历史。 |
| R8 | `docs/A7_ACCEPTANCE_REPORT.md`、`docs/M1-0_BASELINE_REVIEW.md` 未纳入版本库 | 保持原状 | 按执行计划 §11「不清理、不删除 A4/A7 文件」保持现状，未提交。 |
| R9 | 验收脚本依赖本地 Seed 账号 | 已知前提 | 口令存于 `backend/.seed_credentials.txt`（已忽略），脚本不硬编码口令；换机复跑需先执行 Seed。 |

---

## 9. 交付文件与作者归属

| 文件 | 改动内容 | 作者 | 提交 |
|---|---|---|---|
| `backend/app/api/venues.py` | 特殊规则删除后 `flush`，修复唯一约束冲突 | 唐子淇 | `d33a638` |
| `backend/app/schemas/venue.py` | 维护窗口时区归一化（`Asia/Shanghai`） | 唐子淇 | `d33a638` |
| `backend/tests/test_s34_maintenance_integration.py` | 新增 UTC 输入归一化回归测试 | 唐子淇 | `d33a638` |
| `backend/tests/test_s35_special_rules_integration.py` | 新增同类型规则覆盖更新回归测试 | 唐子淇 | `d33a638` |
| `docs/API_CONTRACT_V1.md` | 6 处文档对齐修订 | 唐子淇 | `d33a638` |
| `admin-web/src/views/venues/index.vue` | 三处 open 顺序修正 + `toBeijingIso()` | 梁润怡 | `ddb4b54` |
| `docs/STAGE3_ACCEPTANCE_REPORT.md` | 本验收报告 | 唐子淇 | 本提交 |
| `docs/acceptance/s37_acceptance.py`、`s37_results.json` | A01–A14 接口级验收脚本与明细 | 唐子淇 | 本提交 |
| `docs/acceptance/browser_acceptance.cjs`、`browser_results.json` | A16 浏览器验收脚本与明细 | 梁润怡 | 紧随本报告的一次文档提交 |
| `docs/acceptance/screenshots/01–15*.png` | 浏览器验收截图（15 张） | 梁润怡 | 紧随本报告的一次文档提交 |

`docs/acceptance/s37_acceptance.py` 与 `browser_acceptance.cjs` 已去除硬编码口令，改为从 `backend/.seed_credentials.txt` 读取；Playwright 模块路径、服务地址、截图输出目录均可用环境变量覆盖。
`backend/.seed_credentials.txt`、`backend/.env` 未被提交（`.gitignore` 已覆盖）。

---

## 10. 附录：证据索引与复现步骤

### 10.1 证据文件

| 路径 | 内容 |
|---|---|
| `docs/acceptance/s37_acceptance.py` | A01–A14 接口级验收（httpx 调真实接口 + SQLAlchemy 直查 MySQL） |
| `docs/acceptance/s37_results.json` | 121 条断言明细（`item` / `name` / `status` / `evidence`） |
| `docs/acceptance/browser_acceptance.cjs` | A16 浏览器端到端验收（Playwright + 本机 Chrome） |
| `docs/acceptance/browser_results.json` | 35 条浏览器断言明细 |
| `docs/acceptance/screenshots/` | 15 张关键界面截图（学院管理员全流程、场地管理员权限、学生拒绝） |

### 10.2 复现命令

```bash
# 1) 后端全量测试（真实 MySQL，需 DB_READY=true 与已迁移库）
cd backend && ./.venv/Scripts/python.exe -m pytest -q

# 2) 接口级验收（需后端已在 127.0.0.1:8000 启动，且本地存在 .seed_credentials.txt）
cd backend && ./.venv/Scripts/python.exe ../docs/acceptance/s37_acceptance.py

# 3) 前端构建
cd admin-web && npm run build

# 4) 浏览器验收（需 vite dev 在 5173、后端在 8000，且安装 playwright）
node docs/acceptance/browser_acceptance.cjs
```

环境变量：`ZHIYUE_API_BASE`（接口地址）、`ZHIYUE_SEED_CREDENTIALS`（凭据文件路径）、`ADMIN_WEB_BASE`（管理端地址）、`PLAYWRIGHT_MODULE`（Playwright 模块路径）。

### 10.3 结论声明

阶段三「场地与时段管理」满足执行计划 §1.4 的完成定义，可进入阶段四（空档查询与预约）。本报告中标记为 NOT TESTED / BLOCKED 的项目均已在上表列明原因，未以「代码存在」「构建成功」「Mock 通过」替代业务验收结论。
