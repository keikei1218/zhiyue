# S5-1 前置修复 A/B + S5-2 NO_SHOW 自动爽约处理 验收报告

> 工作目录：`C:\Users\keikei\WorkBuddy\2026-12-06-16-35-36\zhiyue`（原项目，未创建副本）
> 数据库：真实 MySQL 26.10.0 / `zhiyue`；Alembic `0006_venue_qr_credential_guard`（head）
> Git：`main` HEAD = `origin/main` = `3c5d5d6`，ahead/behind 0/0，**本轮未 add / 未 commit / 未 push**
> 安全约束：本报告不含任何 QR 测试码、账号口令、JWT Secret、数据库连接串。

---

## 0. 执行结论

| 任务 | 结果 |
|---|---|
| S5-1 前置修复 A：服务端测试码环境门控 | ✅ 完成（新增 0006 迁移 + 服务端唯一判定入口 + 34 例专项测试） |
| S5-1 前置修复 B：15 条历史测试数据 | ✅ 完成（**方案 B 精确隔离**，未删除任何预约/信用流水/审计日志） |
| S5-2 NO_SHOW 自动爽约 | ✅ 完成（业务事务 + 独立 worker 进程 + Windows 启停检查工具 + 41 例测试） |
| 全量回归（真实 MySQL） | ✅ **402 passed / 0 failed / 0 errors**（75.67s，461 warnings） |
| 真实 HTTP 验证 | ✅ `/api/health` 200、`GET /api/venues/available` 200、签到无效凭证返回 30013 |
| 提交状态 | ⏸ 保持未提交，等待人工审核 |

---

## 1. 前置修复 A：服务端开发测试码环境门控

### 1.1 基线核查（先检查，再实现）

| 检查项 | 实证结论 |
|---|---|
| `mode` 是否持久化 | ✅ 是。`0005_venue_qr_credential` 建表时 `mode VARCHAR(16) NOT NULL`，但带 **`server_default='production'`**，ORM 侧还有 `default='production'` |
| 服务端是否真正读取 mode | ❌ 否。原 `_get_valid_credential()` 只按 `token + is_active` 查询，未读 `mode`、未读 `app_env` |
| `APP_ENV` 字段与取值 | 实际字段为 `Settings.app_env`（`app/core/config.py`），默认 `development`；本轮确立合法值白名单 `development` / `test` / `production` |
| 测试码生成/写入/查询 | `scripts/seed_venue_qr.py` 生成侧有 `_require_development_env()`，显式写 `mode`；服务端查询时不区分模式 |
| 现有凭证能否区分 development / 正式 | ⚠️ 能区分值，但**不能区分「工具显式签发」与「未写 mode 被默认值静默当成正式凭证」**；`production` 环境若存在 development 行仍会被接受 |

**结论**：仅靠 seed 脚本侧限制不够，必须在服务端验证入口实施联合门控；且要修掉「静默默认值」这个持久化可靠性缺口。

### 1.2 实现

- **新增 migration `0006_venue_qr_credential_guard`**（未修改 0001~0005）：
  1. 新增 `issuance VARCHAR(24) NOT NULL`，所有 0006 之前的存量行统一回填 `legacy`（**fail-closed 分类，不改写 mode、不自动标记为正式凭证**）；
  2. 立即移除 `issuance` 与 `mode` 的 `DEFAULT`（今后任何 INSERT 必须显式给出二者）；
  3. 新增 `ix_venue_qr_venue_mode_active` 索引。
  - **存量凭证需重新生成**：原 development 凭证 id 223 已隔离为 `legacy` 并被服务端拒绝；已用 seed 工具重新签发 id 305（`mode=development`, `issuance=seed_tool`）。新测试码仅在交付对话提供。
- **新增 `app/services/qr_credential.py`**：服务端唯一判定入口 `validate_credential()`，对
  `app_env × mode × issuance × is_active × expires_at × venue_id` 联合校验：
  - `development` 凭证仅在 `APP_ENV=development|test` 允许；`production` 一律拒绝；
  - 未知 / 缺失 / 非法环境值 fail-closed（连正式凭证也拒绝）；
  - 缺少 mode、非法 mode、`legacy` 或来源不明签发一律拒绝，不做大小写折叠/隐式补全；
  - 正式凭证必须显式 `mode=production` + `issuance=seed_tool` + `is_active` + 未过期 + 场地匹配；
  - 所有拒绝统一返回 `30013 QR_VENUE_MISMATCH`（防探测），日志只记凭证 ID 与 reason，**不输出 token/口令/密钥**。
- **`booking_service._get_valid_credential()`** 改为读取真实 MySQL 行后调用上述入口；**不以「前端不展示测试码」代替服务端控制**。
- **`seed_venue_qr.py`**：`production` 环境拒绝生成 development 测试码且不写库；显式写 `mode` + `issuance`；`--list` 在 production 遮蔽 token；不输出任何敏感配置。
- **Schema 层保底**：`CheckinRequest` 原有 `extra=forbid` 已阻止客户端提交 `mode` / `issuance` / `user_id` / `check_in_at` / `status`。

### 1.3 真实 MySQL 升级 / 回滚验证

| 步骤 | 结果 |
|---|---|
| `alembic upgrade head`（0005→0006） | ✅ `mode` 无 DEFAULT、新增 `issuance` 无 DEFAULT、索引建立；存量行 `(223, development, legacy, active=1)` |
| `alembic downgrade 0005_venue_qr_credential` | ✅ `issuance` 列移除、`mode` 恢复 `DEFAULT 'production'`、存量行 mode 未丢失（无损回滚） |
| 再次 `alembic upgrade head` | ✅ 回到 0006，凭证再次 fail-closed 分类；`alembic_version = 0006_venue_qr_credential_guard` |

### 1.4 测试覆盖（`tests/test_s51_qr_env_gate.py`，34 例，全部通过）

development/test + development 凭证允许；production + development 拒绝；未知 APP_ENV（含正式凭证）拒绝；过期 / 撤销 / 错误场地 / mode 缺失 / mode 非法 / legacy 来源拒绝；正式凭证按正式模式在三种已知环境验证；缺少 mode 的 INSERT 在数据库层直接失败；客户端伪造 mode 返回 422；seed 脚本在 production 生成 development 凭证被 `SystemExit(1)` 拒绝且**真实 MySQL 未新增行**。覆盖路径包含纯判定函数、**真实 MySQL 行**、TestClient HTTP 与 seed 脚本，不只是 Python 条件判断。S5-1 原 21 例同步适配 `issuance` 后仍全通过。

---

## 2. 前置修复 B：15 条 S4-5 历史测试数据

### 2.1 只读审计 + 快照

`backend/scripts/audit_s45_legacy.py` 在**清理前与收尾后**各导出一份快照到项目外层
`db_backups/S45T_11128_11142_snapshot_*.json`（不入库）。

| 项目 | 审计结果 |
|---|---|
| booking 11128~11142 | 15 条，状态 CANCELLED 7 / PENDING_CHECKIN 3 / CHECKED_IN 1 / COMPLETED 2 / REJECTED 1 / NO_SHOW 1 |
| 关联用户 | 15 个 `S45T1210152006*`（id 1849~1860、1863~1865） |
| 场地 621 | `S45T1210152006_BASIC`；该场地全部预约即这 15 条，批次外 0 条 |
| 引用 bookings 的外键 | `credit_records.related_booking_id` → `ON DELETE SET NULL`；`booking_checkins` / `no_show_settlements` / `appeals` → `ON DELETE CASCADE` |
| 关联数据 | 3 条 CreditRecord、8 条 AuditLog（`target_id` 无外键约束）、0 条签到/结算/申诉 |
| 业务/测试依赖 | 代码与页面中无对这 15 个精确 ID 的依赖；`test_s45_cancel_finish.py` 只生成带 `S45T` 前缀的新数据 |

### 2.2 决策：采用方案 B（开发环境隔离），不做精确清理

删除会破坏约束：**3 条历史信用流水会被 `ON DELETE SET NULL` 抹去 `related_booking_id`**，8 条不可变审计日志会变成悬空 `target_id`，其他子表被 CASCADE 连带删除。任务书明确「不得删除 CreditRecord / AuditLog、不得修改历史业务状态伪造清理」，因此**方案 A 不安全**，选择保留原始记录、仅按精确 ID 隔离。

### 2.3 隔离配置与门控

`backend/no_show_dev_scope.json`（仅 development/test 加载）：

- `excluded_booking_ids`：`11128, 11129, …, 11142`（15 个精确 ID，含已过期的 `PENDING_CHECKIN` 11132）；
- `min_start_at`：`2026-12-10T16:30:00`（worker 上线水位，不追溯处理历史预约）；
- `allowed_booking_no_prefixes`：`["S52T_"]`（本阶段独立测试标识）；
- `load_worker_scope()`：`APP_ENV=production` 直接返回空作用域，**不读取、不继承**本地排除名单；未知环境抛 `ScopeConfigError` 拒绝启动；**没有把 `S45T` 前缀判断硬编码成通用业务规则**。

**为什么还需要水位与白名单**：只读审计发现真实库另有 **447 条已过期** + **51 条仍未到期**的 S4-2 seed `PENDING_CHECKIN`。若 worker 全库扫描会批量误扣分/写审计；水位挡住已过期的，白名单挡住未来逐步到期的。定向 `--booking-id` 模式仍强制应用精确排除名单，因此 11132 在任何本地测试路径都不会被处理。

### 2.4 完成标准核对（收尾实测）

| 项目 | 结果 |
|---|---|
| 15 条预约 / 状态分布 | ✅ 15 条全在、状态未改 |
| 3 条 CreditRecord、8 条 AuditLog | ✅ 数量与内容未变，未删除 |
| 场地 621 批次外预约 | ✅ 0 条（未影响其他场地/用户） |
| S4-8：10776 / 10780 | ✅ `COMPLETED` / `REJECTED`，完整 |
| S5-1 人工签到 11675 | ✅ `PENDING_CHECKIN`、`check_in_at IS NULL`，按原状态保留 |
| 其他用户积分/权限 | ✅ `credit_accounts=28`、`users=28`，未变化 |
| worker 遗留 | ✅ `no_show_settlements=0`、NO_SHOW CreditRecord=0、`booking_no_show` AuditLog=0、`S52T_*` 残留 0 |

> 说明：全表 `audit_logs` 由 1211 增至 1325，是全量 pytest 中**既有** S4-5/S4-6 测试追加的 append-only 日志（两轮全量回归），非 NO_SHOW worker 产生；`booking_no_show` 审计为 0，S52T 测试数据已按 ID 精确回收。

---

## 3. S5-2：NO_SHOW 自动爽约处理

### 3.1 业务事务（`app/services/no_show_service.py`）

触发条件全部满足才结算：`status=PENDING_CHECKIN` + `check_in_at IS NULL` + 无 `BookingCheckin` 行 + **服务端北京时间严格晚于 `start_at+20min`** + 记录仍存在 + 无结算记录。使用 `core/time_utils.now_shanghai()`，绝不读取客户端时间；测试用受控 clock，不等待真实 20 分钟。

锁序与 S4-3/S4-5/S4-6/S5-1 完全一致：`Venue → User → Booking(FOR UPDATE 当前读) → CreditAccount`，无反转。每条预约一个独立 Session / 独立事务，任一步失败整体 `rollback`。

同一次 commit 内完成：状态转 `NO_SHOW` → 计算实际扣分 `min(20, 当前积分)`（下限 0）→ 更新 `CreditAccount` → 写 `CreditRecord(type=NO_SHOW, change=实际扣分, balance_after, reason 含 100→80)` → 写 `NoShowSettlement`（`booking_id` 唯一）→ 写一条成功审计 `booking_no_show`（`operator_id=NULL`，detail JSON 含变更前/后余额、扣分、停权、结算时间）→ 必要时触发停权。

停权：扣分后 `≤50` 且当前无有效停权 → `suspended_until = now + 7 天`；已存在有效停权不重复创建；过期停权可重新触发。未开发申诉 / 积分调整 UI / 多级停权 / 到期恢复中心（阶段六）。

一致性异常（不盲目扣分，记录 ERROR 日志并跳过）：`PENDING_CHECKIN` 但已有 `check_in_at`；有 `BookingCheckin` 行但无 `check_in_at`；`CHECKED_IN` 但无 `check_in_at`；`NO_SHOW` 但无结算记录；已有 NO_SHOW 流水但无结算记录。

幂等：Booking 行锁 + 锁内状态复核 + `no_show_settlements.booking_id` 唯一约束（**审查既有约束后判定足够，未新增 migration**）。两个事务并发时第二个看到 `NO_SHOW` 或已有结算而跳过；`IntegrityError` 也有幂等兜底。

### 3.2 场地时段释放

`CONFLICT_BOOKING_STATUSES` / `ACTIVE_BOOKING_STATUSES` 原本就不含 `NO_SHOW`，本轮显式断言并实测：

- 未来日期同场地 10:00–11:00 的 `PENDING_CHECKIN` 预约：`GET /api/venues/available` 确认该时段被占用；
- 受控 clock 结算为 `NO_SHOW` 后，同一接口返回覆盖 10:00–11:00 的连续可用区间；
- 同场地另一条 12:00–13:00 预约仍占用、14:00–15:00 维护窗口仍生效、08:00–22:00 开放时间边界仍有效；
- 真实 Uvicorn HTTP 也验证了 `GET /api/venues/available?date=2026-12-11` 返回 200。

### 3.3 独立 Worker 进程（不依赖 Uvicorn）

| 文件 | 职责 |
|---|---|
| `backend/app/tasks/no_show.py` | 配置、本地隔离作用域加载、候选扫描、单实例 advisory lock、批次统计、结构化 JSON 日志、状态文件 |
| `backend/scripts/run_no_show_worker.py` | 唯一 CLI 入口（`--once` / `--max-scans` / `--interval` / `--batch-size` / `--booking-id` / `--min-start-at` / `--dry-run`） |
| `backend/launch_no_show_worker.py` | Windows 分离进程启动器（`DETACHED_PROCESS`），父进程退出后仍存活；Linux 用 `start_new_session`，可直接交给 systemd |
| `start_no_show_worker.bat` / `stop_no_show_worker.bat` / `check_no_show_worker.ps1` | 一键启动 / 只停 worker（PID 精确匹配，不碰 uvicorn）/ 状态检查 |
| `backend/find_no_show_worker_pid.py` / `mark_no_show_worker_stopped.py` | 进程定位 / 强制停止后标记状态文件 |

运行能力：可配置扫描间隔（默认 60s，支持 `NO_SHOW_SCAN_INTERVAL_SECONDS`）、每批上限（默认 50）、独立 Session、单条事务隔离、单条失败不阻断、结构化日志含成功/跳过/失败数量与最后一次成功扫描时间、状态文件含 health / exit_code / exit_reason / scans / settled / skipped / failed。

单实例：MySQL `GET_LOCK(name, 0)` 绑定在 worker 独占连接上，每轮用 `IS_USED_LOCK = CONNECTION_ID()` 复核；连接物理断开由 MySQL 自动释放，新进程可接管（已实测）；连接失效时 worker 以退出码 4 fail-closed 停止。退出码：0 正常 / 2 配置错误 / 3 已有 worker 持锁 / 4 锁丢失 / 5 运行异常。日志不含 QR token、口令、JWT Secret、数据库密码（已断言）。

**实测独立进程**：worker PID 1532/1008 与 uvicorn PID 8352/36544 完全分离；`check_no_show_worker.ps1` 全部 PASS（进程存在、health=running、状态一致、FastAPI /api/health 仍 200）；运行 `stop_no_show_worker.bat` 后 worker PID 消失、状态标记 `stopped_by_operator`、**FastAPI 仍正常**；再次启动/重启均通过。

> 环境说明：`start_no_show_worker.bat` 在**非交互 PowerShell 工具会话**中由工具沙箱回收了子进程；用同一 BAT 的等价 CLI（`launch_no_show_worker.py`）从普通命令行启动并跨调用验证存活，且 BAT 的 dry-run 校验、重复启动拒绝、`stop`/`check` 三条路径均已实测通过。修复了一个真实缺陷：`app/core/config.py` 的 `.env` 原为相对路径，从项目根启动会漏读 `.env`，已改为按 `__file__` 解析绝对路径（任意 CWD 均可启动）。

### 3.4 测试（`tests/test_s52_no_show.py` + `tests/test_s52_worker.py`，41 例，真实 MySQL）

时间边界：开始前 / +19min / **恰好 +20min** 不爽约，>+20min / +60min 判定 NO_SHOW。
状态排除：PENDING_APPROVAL / CHECKED_IN / COMPLETED / CANCELLED / REJECTED / NO_SHOW 均不结算；有 `check_in_at` 与三类一致性异常均跳过并不扣分。
积分：100→80 实扣 20；10→0 实扣 10；70→50 触发 7 天停权；71→51 不触发；已有有效停权不重建；审计 JSON 与 CreditRecord 一致且各 1 条。
幂等/并发：重复扫描、两个 worker 并发只结算一次；事务中途注入失败全量回滚；worker 运行期间学生完成签到后不得判 NO_SHOW；提交成功后重启不重复扣分。
故障恢复：worker 正常启动/停止/重启、状态文件统计与最后成功扫描时间、单条失败不阻断其他预约、advisory lock 单实例与连接断开自动释放、停止 worker 不影响 FastAPI、日志不泄露敏感值。
隔离：development/test 精确排除名单生效、production 不继承、定向 11132 在本地仍被拒绝。

---

## 4. Git 与提交状态

- HEAD = `origin/main` = `3c5d5d6`，ahead/behind `0/0`；**未 `git add` / 未 commit / 未 push**。
- 当前工作区：**19 个已跟踪文件修改 + 32 个未跟踪文件**（含前几轮 S5-1 交付、S5-1 收尾、上轮待人工审核的启动工具、本轮新增）。
- 建议暂存清单（**仅供审核，本轮不执行**）：
  - S5-1 前置修复 A：`backend/alembic/versions/0006_venue_qr_credential_guard.py`、`backend/app/services/qr_credential.py`、`backend/app/models/venue_qr_credential.py`、`backend/app/services/booking_service.py`、`backend/scripts/seed_venue_qr.py`、`backend/tests/test_s51_qr_env_gate.py`、`backend/tests/test_s51_checkin.py`、`backend/app/core/config.py`
  - S5-1 前置修复 B：`backend/no_show_dev_scope.json`、`backend/scripts/audit_s45_legacy.py`
  - S5-2 核心：`backend/app/services/no_show_service.py`、`backend/app/tasks/__init__.py`、`backend/app/tasks/no_show.py`、`backend/scripts/run_no_show_worker.py`
  - S5-2 独立进程工具：`backend/launch_no_show_worker.py`、`backend/find_no_show_worker_pid.py`、`backend/mark_no_show_worker_stopped.py`、`start_no_show_worker.bat`、`stop_no_show_worker.bat`、`check_no_show_worker.ps1`
  - S5-2 测试：`backend/tests/_s52_fixtures.py`、`backend/tests/conftest.py`、`backend/tests/test_s52_no_show.py`、`backend/tests/test_s52_worker.py`
  - 文档/忽略：`.gitignore`、`docs/S5-1_ACCEPTANCE_REPORT.md`、`docs/S5-2_ACCEPTANCE_REPORT.md`
  - **仍单独待人工审核、建议不混入业务提交**：`start_backend.bat`、`stop_backend.bat`、`check_backend.ps1`、`backend/check_db.py`、`backend/check_health.py`、`backend/find_uvicorn_pid.py`、`mini-program/app.js`、`mini-program/project.config.json`
- 运行产物 `.no_show_worker.pid` / `.no_show_worker_status.json` / `.no_show_pids.txt` / `logs/*.log` 已加入 `.gitignore`；测试码与学生口令未写入任何 Git 跟踪文件。

---

## 5. 已知风险与后续

1. **QR token 仍明文存储**（`venue_qr_credentials.token`、`booking_checkins.qr_token`）；本轮未擅自引入哈希化第二套凭证体系，建议阶段七评估。
2. `my-bookings` 页面仍无 `onShow` 刷新（S5-1 遗留，本轮未改）。
3. S4-2 独立验收脚本 4 个 FAIL（验收数据集漂移）、S4-7 性能脚本重跑会残留数据，均未在本轮处理。
4. 本地隔离作用域是 development/test 专属；**上生产前必须确认 `APP_ENV=production` 且不带本地排除名单**，并重新签发正式场地凭证（`mode=production` + `issuance=seed_tool`）。
5. S5-3 / 阶段六：二维码管理后台、申诉、积分调整 UI、多级停权、停权到期恢复中心。
6. NO_SHOW worker 目前默认不追溯处理上线水位之前的历史预约；如需补跑历史数据，须先人工审计并用 `--booking-id` 定向执行。

---

## 6. 附：延迟到达的后台任务通知说明（非缺陷）

会话压缩后收到三条早前后台任务的延迟完成通知，逐条核对磁盘日志与会话记录后的结论：

| 后台任务 | 通知 | 实证 | 结论 |
|---|---|---|---|
| `gxi07b`（worker `verify-run`，`--max-scans 5 --interval 2`） | completed / exit 0 | `no_show_worker.log` 有连续 5 次 `scan_finished`（`ok=true, candidates=0, failed=0`）与 `worker_stopped(exit_code=0, exit_reason=max_scans_reached)` | 正常结束 |
| `KnXj3k`（常驻 worker `bat-verify`，`--interval 30`） | failed / exit 1 | 日志只有 1 次成功扫描、无失败、无 `worker_stopped` 事件；会话记录显示随后运行 `stop_no_show_worker.bat`，按 PID 强制终止了 worker 进程（32692 / 29712），用于验证「停 worker 不影响 FastAPI」 | 这是停止脚本验证中的**预期强制终止**，包装进程因此返回 1；不是结算失败、不是代码异常，也没有事务回滚 |
| `7Hoprm`（S5-1 早期启动的 uvicorn） | failed / exit 1 | 该命令未重定向日志，任务注册表在上下文压缩后已重置，`TaskOutput` 返回 `No task found`，**原始 stderr 不可获取，故不推测具体原因**。可确认：它当时成功承载了登录与签到真实 HTTP 验证；后续 S5-2 验证时按 PID（9592 / 36404）主动停掉旧 uvicorn，并启动了当前实例（PID 36544，16:41:43） | 当前 `/api/health` 200、`env=development`、数据库可用；旧实例的退出不影响任何交付 |

三条通知均**没有**产生 NO_SHOW 结算、扣分、流水或审计写入；收尾核对仍为 `no_show_settlements=0`、爽约流水=0、爽约审计=0，FastAPI 与 worker 状态一致。
