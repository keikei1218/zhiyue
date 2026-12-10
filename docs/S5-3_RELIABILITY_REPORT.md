# S5-3 调度与幂等/并发可靠性验收报告

> 项目根目录：`C:\Users\keikei\WorkBuddy\2026-12-06-16-35-36\zhiyue`（原仓库，未创建副本）
> 数据库：真实 MySQL `zhiyue`（全程未切换 SQLite）；Alembic `0006_venue_qr_credential_guard`（head，本轮**未新增迁移**）
> 验收时间：2026-12-10
> 阶段定位：**只做 S5-3**，不重新开发 S5-1/S5-2，不进入 S5-4 小程序人工联调，不进入阶段六，不宣布阶段五整体完成
> 报告不含任何口令、QR 测试码、Token、JWT Secret、数据库连接串

## 0. 结论

**S5-3 通过。** 全部验收项满足结束条件：Worker 可独立启停与恢复；多 Worker 并发不重复结算；同预约重复执行无重复状态转换/流水/结算/审计；签到与 NO_SHOW 竞争最终只有一个合法结果；故障恢复与事务回滚通过；相关测试均基于真实 MySQL；无残留后台 Worker；本报告与 Git 状态可复核。

| 验收项 | 结果 | 证据来源 |
|---|---|---|
| Worker 独立运行（启/停/恢复/日志/统计） | ✅ | S5-2 既有能力核验 + 独立进程 `--once` 实测 |
| MySQL advisory lock 多 Worker 互斥 | ✅ | `test_s52_worker.py` 真实 MySQL 测试 13 例 |
| 重复执行幂等 | ✅ | `test_s52_no_show.py` + `test_s53_reliability.py` |
| 签到与 NO_SHOW 竞争（双向 + 多线程） | ✅ | `test_s53_reliability.py` 6 例（本轮新增） |
| 故障恢复与事务回滚 | ✅ | `test_s52_no_show.py` + `test_s52_worker.py` + `test_s53_reliability.py` |
| S5-1/S5-2/S5-3 专项测试 | ✅ **102 passed** | 真实 MySQL，15.67s |
| 全量 pytest 回归 | ✅ **408 passed / 0 failed / 0 errors** | 真实 MySQL，78.01s，467 warnings |
| 测试数据清理 | ✅ S53T/S52T 残留均为 0 | 收尾 SQL 查询 |
| Worker 残留进程 | ✅ 无 | `find_no_show_worker_pid.py` 输出为空 |
| 后端进程 | ✅ 保持停止（验收期间不无故启动） | 8000 端口无监听 |

## 1. S5-3 实际实现范围

S5-3 是**核验 + 最小必要修复**，不是重新开发。开始修改前完成只读核验：

- **仓库/分支/远程**：`zhiyue` 原仓库，`main`，`HEAD = origin/main = 406f410`，`ahead/behind = 0/0`。
- **现有 S5-2 代码核查**：`app/services/no_show_service.py`、`app/tasks/no_show.py`、`scripts/run_no_show_worker.py` 及启动/停止/检查脚本，确认锁序、幂等、事务回滚、advisory lock 均已实现。
- **数据库核查**：Alembic `0006_venue_qr_credential_guard`；`no_show_settlements.booking_id` 存在唯一约束（模型层 `unique=True` + 数据库唯一索引），作为幂等兜底。
- **进程核查（修改前）**：无 python 进程、8000 端口无监听、worker 状态 `stopped`。按任务书「验收期间保持 worker 停止」，全程未启动常驻后台进程。

**已有 S5-3 能力清单（S5-2 已交付）**：锁序 `Venue → User → Booking(FOR UPDATE) → CreditAccount`；单条独立事务；状态/时间锁内复核；实际扣分 `min(20, 当前分)`；停权规则；`NoShowSettlement` 唯一约束幂等兜底；MySQL `GET_LOCK` 单实例；结构化日志与状态文件；Windows 启停检查工具；事务中途失败整体回滚；单条失败不阻断批次；重启不重复结算。

**发现的唯一缺口**：任务书点名的「**NO_SHOW 先获得锁并结算成功后，学生再签到必须被拒绝**」这一反向竞争场景，S5-2 已有测试只覆盖「签到先获得锁 → NO_SHOW 跳过」的单向场景。这是本轮**唯一新增的测试覆盖**，没有改动业务逻辑。

## 2. Worker 独立运行架构

- **进程边界**：NO_SHOW Worker 是独立 CLI 进程（`scripts/run_no_show_worker.py`），**不绑定 Uvicorn**、不依赖 FastAPI 进程内后台任务，也不依赖 WorkBuddy 会话存活。
- **入口**：唯一 CLI，支持 `--once / --max-scans / --interval / --batch-size / --booking-id / --min-start-at / --dry-run / --status-file / --worker-id / --lock-name`。
- **脱离父进程**：`backend/launch_no_show_worker.py` 用 Windows `DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP`、Linux `start_new_session` 启动，可被 systemd 直接托管；业务逻辑不在 BAT 中。
- **Windows 工具**：`start_no_show_worker.bat` / `stop_no_show_worker.bat` / `check_no_show_worker.ps1` + `find_no_show_worker_pid.py`（按命令行精确匹配 PID，避免误停 uvicorn）/ `mark_no_show_worker_stopped.py`（强制停止后补写 `stopped_by_operator`，不改业务表）。
- **观测**：结构化 JSON 行日志（`logs/no_show_worker.log`），每轮含 `scanned / settled / skipped / failed`；状态文件 `.no_show_worker_status.json` 含 `health / exit_code / exit_reason / worker_id / scans / settled / skipped / failed / last_successful_scan_at`。

## 3. 启动、停止与恢复方式

- **启动**：`start_no_show_worker.bat`（先 dry-run 校验配置与 MySQL，再拒绝重复 worker，最后以 detached 进程启动）；或直接 `python scripts/run_no_show_worker.py --interval 60`。
- **停止**：`stop_no_show_worker.bat` 精确找到 worker PID 后 `taskkill /PID ... /T /F`，再标记状态为 `stopped / exit_code=0 / exit_reason=stopped_by_operator`。**只停 worker，不影响 FastAPI**。
- **检查**：`check_no_show_worker.ps1` 检查 worker 进程、状态文件、结构化日志与 FastAPI health。
- **恢复**：进程异常退出后 MySQL advisory lock 随连接断开自动释放（已实测），重新启动即可继续扫描；已提交事务不回滚，未提交事务下一轮安全重试。

**本轮独立进程实测**：`python scripts/run_no_show_worker.py --once --worker-id s53-verify --status-file ...` → 正常启动、扫描（日志 `excluded_ids=15` 说明本地隔离作用域正确加载，`candidates=0` 说明未误扫历史数据）、退出码 0。收尾查询 worker 残留进程为空、状态文件 `stopped / exit 0 / max_scans_reached`、`settled=0 / failed=0`。

> 环境说明：非交互 PowerShell 工具会话会回收 BAT 启动的分离子进程；此前已用等价 CLI 从普通命令行验证跨调用存活通过。本轮按任务书要求保持 worker 停止，仅用 `--once` 证明独立进程可用，未留常驻进程。

## 4. MySQL advisory lock 实际机制

- **获取**：`GET_LOCK(name, 0)`，非阻塞；第二个 worker 获取失败时不等待、不执行本轮，安全跳过并以退出码 `EXIT_LOCK_BUSY` 退出。
- **持有校验**：每轮开始前用 `IS_USED_LOCK(name) = CONNECTION_ID()` 复核锁仍由本连接持有，防止连接断开后业务继续执行。
- **释放**：正常退出主动 `RELEASE_LOCK`；异常退出/连接断开时 MySQL 自动释放。
- **代码位置**：`app/tasks/no_show.py` 的 advisory lock helpers；`test_s52_worker.py` 实测覆盖：
  - 两个连接并发 `GET_LOCK`，第二个失败（单实例）；
  - `invalidate()` 丢弃底层 DBAPI 连接（等价进程崩溃/网络断开）后，另一连接可立即获取锁（自动释放）；
  - 第二个 worker 获取锁失败时退出（exit code 4 / `EXIT_LOCK_BUSY`），不结算任何数据。

## 5. 多 Worker 并发测试

`test_s52_worker.py`（13 例，真实 MySQL）中的 `test_second_worker_exits_when_lock_is_busy` 等用例实证：锁由正确 MySQL 连接持有，两个 worker 不会同时执行同一轮；锁丢失 fail-closed 停止；连接断开但业务不会继续执行。本轮复跑该组 13 例全部通过。

## 6. 重复执行幂等测试

`test_s53_reliability.py::test_restart_does_not_double_settle` 实证（真实 MySQL）：同一预约第一次 `settle_no_show` 返回 `SETTLED`，第二次（模拟 worker 重启后再次扫描）返回 `SKIPPED_ALREADY_SETTLED`，最终 `settlement=1 / no_show_credit=1 / 积分=80`。

结合 S5-2 既有覆盖：连续多轮扫描、同一到期预约重复进入候选、`NO_SHOW` 状态再扫描、已有结算记录再次执行、双 worker 并发处理同一批候选——均只产生一次状态转换/扣分/流水/结算/成功审计。

## 7. 签到与 NO_SHOW 竞争测试（本轮重点）

**机制核验（修改前）**：`checkin_booking`（`booking_service.py:1141-1143`）与 `settle_no_show` 共用同一把 `Booking` 行锁（`FOR UPDATE`），锁序一致 `Venue → User → Booking → CreditAccount`，因此并发互斥在机制上成立。未改动既有锁序。

`test_s53_reliability.py`（本轮新增 6 例，全部真实 MySQL）：

1. **`test_no_show_first_then_checkin_is_rejected`**：worker 先结算为 `NO_SHOW` 后，学生签到被拒（断言 `STATE_INVALID`）。签到时间用 `patch` 冻结在窗口内 `start+10min`，**证明被拒是因状态而非时间**。最终 `NO_SHOW`、`settlement=1`、`no_show_credit=1`、`checkin=0`、`积分=80`。
2. **`test_checkin_vs_no_show_race_single_outcome`**：两个线程用 `Barrier` 同步后同时执行签到与结算，最终状态只能是 `CHECKED_IN` 或 `NO_SHOW` 之一；按最终状态断言一致性——若 `CHECKED_IN` 则 `checkin=1 / no_show_credit=0 / settlement=0 / 积分=100`；若 `NO_SHOW` 则 `settlement=1 / no_show_credit=1 / checkin=0 / 积分=80`。**绝不出现「既签到又扣分」**。
3. **`test_no_show_boundary_at_20_minutes`（参数化 3 例）**：`+19min`、`+20min` 不结算且积分不变；`+21min` 结算为 `NO_SHOW`、积分 80。再次确认严格边界 `now > start_at + 20min`，恰好 +20min 不判爽约。

> 说明：竞争测试是**真实 MySQL + 真实多线程**（同一进程内两个 DB Session 并发），不是模拟测试；但未使用**跨进程**同时竞争同一预约（见第 13 节尚未验证事项）。

## 8. 故障恢复与事务回滚测试

`test_s52_no_show.py` + `test_s52_worker.py` 既有覆盖（本轮复跑通过）：注入事务中途失败 → 状态/积分/流水/结算/审计全量回滚，无半成品；单条失败不阻断后续批次；下一轮可重新处理未成功预约；worker 批次处理中退出后重启不重复结算；执行结算后重启服务不重复扣分。本轮没有通过修改历史预约或删除审计记录来制造故障场景。

## 9. MySQL 实际测试结果

- 所有业务/并发/事务测试均连接真实 MySQL `zhiyue`，未使用 SQLite。
- 专项测试：**102 passed**（S5-1 55 + S5-2 41 + S5-3 6），15.67s。
- worker/advisory lock 组：13 例通过（含单实例、连接断开自动释放、第二个 worker 退出、启停重启、状态统计、单条失败不阻断、重启不重复结算、日志不泄露）。
- 独立进程 `--once`：exit 0，`excluded_ids=15`，`candidates=0`。
- Alembic head 仍为 `0006_venue_qr_credential_guard`，本轮无 schema 变更。

## 10. 全量 pytest 回归结果

`.venv/Scripts/python.exe -m pytest -q --tb=short` → **408 passed / 467 warnings in 78.01s**。相对 S5-2 的 402 例，新增的 6 例正是 `test_s53_reliability.py`。

## 11. 测试数据 ID 与清理情况

- **标识**：全部使用 `S53T_<run_id>` 前缀（`S52Context(prefix="S53T_")`），与 S5-2 的 `S52T_` 白名单隔离；预约号为 `S53T_...b<8位hex>`，场地/用户均以 `S53T_` 开头。由 fixture 在每次运行时动态生成，`module` 结束时按精确 ID 回收（`ctx.cleanup()`），不 TRUNCATE、不模糊删除。
- **收尾查询**：`S53T bookings = 0`、`S53T users = 0`、`S53T venues = 0`、`S52T bookings = 0`。
- **历史/保护数据完整性**：`11128—11142 = 15` 条、`credit_records(related 11128-11142) = 3`、`audit_logs(target 11128-11142) = 8` 均保持原状；`10776 COMPLETED`、`10780 REJECTED`、`11675 PENDING_CHECKIN`；`no_show_settlements = 0`、NO_SHOW `credit_records = 0`。未删除任何 AuditLog 历史记录。

## 12. 本轮变更文件清单

| 文件 | 变更 | 归属 |
|---|---|---|
| `backend/tests/test_s53_reliability.py` | **新增**（6 例：反向竞争、双向并发一致性、+20min 边界、重启幂等） | S5-3 测试 |
| `backend/tests/_s52_fixtures.py` | **修改**（`S52Context` 增加可选 `prefix` 参数，默认保持 `S52T_...`；三处 `RUN_PREFIX` 改为 `self.prefix`） | S5-3 测试基础设施 |

**未改动**：所有业务代码（S5-2 已实现，核验通过）、所有 migration、Worker 启动/停止/检查脚本、任何历史/保护数据。生产环境安全门禁（QR 环境检查、NO_SHOW 开发数据范围限制）本轮全程保持有效，未为测试关闭。

**刻意不混入提交的文件**（保持原状）：`start_backend.bat`、`stop_backend.bat`、`check_backend.ps1`、`backend/check_db.py`、`backend/check_health.py`、`backend/find_uvicorn_pid.py`、`mini-program/app.js`、`mini-program/project.config.json`、`backend/scripts/audit_s45_legacy.py`、`backend/no_show_dev_scope.json`（本地配置，已被 `.gitignore` 忽略）。

## 13. 尚未通过或尚未验证的事项

如实记录，均不影响 S5-3 结束条件：

1. **跨进程同时竞争同一预约**未做（本轮竞争测试是同进程内真实多线程 + 真实 MySQL；跨进程并发已由 advisory lock 单实例测试从机制上保证，但没有让两个独立 worker 进程抢同一条到期预约）。如需，可作为后续加强项。
2. **真实 Uvicorn HTTP 测试**：本轮后端按任务书要求保持停止，未启动 FastAPI 做 HTTP 层签到验证（签到与 NO_SHOW 竞争在 service 层 + 真实 MySQL 完成）。S5-4 小程序人工联调时会覆盖 HTTP 层。
3. **唐子淇独立 Review**：本轮未产生唐子淇 Author 的提交，也没有其本人独立 Review 的书面结论；后端/数据库/锁/运行架构的技术核查由开发侧按分工范围执行，**不写成唐子淇已完成 Review**，不伪造任何人的贡献记录。
4. QR token 明文存储（阶段七评估）、`my-bookings` 页面无 `onShow` 刷新（S5-1 遗留）、S4-2 独立验收脚本 4 个 FAIL（历史数据漂移）、S4-7 性能脚本重跑会残留数据——均为既有已知风险，非本轮 S5-3 范围。

## 14. Git HEAD、提交记录与远程同步

- **提交前基线**：`HEAD = origin/main = 406f410`（`docs(stage5): S5-1 与 S5-2 验收报告及技术记录`），`ahead/behind = 0/0`；`git fetch origin` 无新提交。
- **本轮提交**：1 笔，`test(backend): S5-3 调度与幂等并发可靠性核验测试`，Author `梁润怡 <1813535029@qq.com>`（阶段五主责；唐子淇本轮无独立改动与独立 Review 书面结论，不伪造其 Author）。
- **提交内容**：仅 3 个文件——`backend/tests/test_s53_reliability.py`（新增）、`backend/tests/_s52_fixtures.py`（修改）、`docs/S5-3_RELIABILITY_REPORT.md`（本报告）。未混入任何本地启动工具/配置。
- **推送与同步**：`git push origin main` 正常推送（未 force / 未 amend / 未 reset --hard）；推送后 `HEAD = origin/main`，`ahead/behind = 0/0`。实际 SHA 与推送结果以本轮最终汇报为准。
- **未提交文件**（保持原状，不属本轮）：`start_backend.bat`、`stop_backend.bat`、`check_backend.ps1`、`backend/check_db.py`、`backend/check_health.py`、`backend/find_uvicorn_pid.py`、`mini-program/app.js`、`mini-program/project.config.json`、`backend/scripts/audit_s45_legacy.py`、`backend/no_show_dev_scope.json`（本地配置）。

---

**下一步**：停在 S5-3，不自动开始 S5-4。S5-4 需要用户亲自操作的事项见最终汇报。
