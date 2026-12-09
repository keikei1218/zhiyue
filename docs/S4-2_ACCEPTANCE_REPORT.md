# 智约平台阶段四 S4-2 空档查询 — 验收报告

> 执行日期：2026-12-09（GMT+8）
> 范围：S4-2-0 准入复核 → S4-2-1 0004 迁移 → S4-2-2 后端空档查询 → S4-2-3 小程序页面 → S4-2-4 验收
> 结论：**S4-2 开发完成，自动化验收 26/26 PASS、后端全量回归 182 passed；小程序运行验证 NOT TESTED；四笔提交已推送并与 origin/main 同步（HEAD `344f7b3`，完整 ID `344f7b30365ea6e555e67689f7675dd6ab2ff14d`）**。
> 未重复执行 S4-0；未提前开发 S4-3 预约创建；未把任何待审批决策写成已批准。

---

## 1. S4-2-0 准入复核

用户告知「MySQL 已解决，接口决策先不管，等开发完 S4-2 再说」后，重新实测（未沿用上一轮结论）：

| 检查 | 结果 |
|---|---|
| `127.0.0.1:3306` | `socket connect_ex = 0` |
| `SELECT VERSION()` | `26.10.0` |
| `SELECT DATABASE()` / `CURRENT_USER()` | `zhiyue` / `zhiyue_app@localhost` |
| `@@transaction_isolation` | `REPEATABLE-READ` |
| `alembic current` | `0003_venue_special_rules (head)` |
| 迁移前 `bookings` | 15 列、0 行、`ck_bookings_status` 七状态（无 `EXPIRED`） |
| seed 数据 | `DEV2024001/2`、`DEVADMINA`、`DEVVENUEA`；`DEV场地A/B` |
| 保护文件 | `docs/A7_ACCEPTANCE_REPORT.md`、`docs/M1-0_BASELINE_REVIEW.md` 存在且未删改 |
| Git 基线 | `main` = `origin/main` = 远端 `58d71ee`，已跟踪文件零改动 |

目标库 `zhiyue` 为本机开发测试库（与 `docs/DEVELOPMENT_GUIDE.md` 一致），**不是生产环境**。详见 `docs/S4-2-0_ADMISSION_CHECK.md`（含首次 MySQL 不可连接的完整取证与复核补记）。

**接口决策状态**：按用户指示「先不管」，实现按启动指令给出的 D-3 / D-4 / D-6 / D-7 与「第一版不实现 `start_time`/`end_time`」口径推进；`docs/S4-1_OPEN_DECISIONS.md` 附录中的状态**仍为「待项目负责人正式认可；未签字、未冻结」**。本阶段未代签、未改草案、未标冻结，正式认可留待开发完成后由负责人处理。

---

## 2. 交付物 1：0004 数据库迁移记录

| 项目 | 结果 |
|---|---|
| 迁移前备份 | `C:/Users/keikei/WorkBuddy/2026-12-06-16-35-36/db_backups/zhiyue_pre_0004_20261209_095217.sql`（156,732 B，16 张表 DDL + 7 张表数据） |
| 备份方式 | `mysqldump 26.10.0 --skip-lock-tables --no-tablespaces --set-gtid-purged=OFF --databases zhiyue`；首次尝试因应用账号缺 `RELOAD/FLUSH_TABLES` 权限（`FLUSH TABLES` 1227）失败，改用上述参数成功（stderr 的 masking policy 权限警告不影响表与数据） |
| 迁移文件 | `backend/alembic/versions/0004_booking_special_fields.py`；`revision=0004_booking_special_fields`、`down_revision=0003_venue_special_rules` |
| 新增 5 列 | `expected_participants INT`、`activity_type VARCHAR(32)`、`has_external_participants TINYINT(1)`、`requested_equipment JSON`、`matched_rules JSON`；全部 `nullable=True`、无 `server_default`、无 CHECK、无外键调整 |
| 约束 | 未改 0001/0002/0003；未新增 `EXPIRED`；`ck_bookings_status` 仍为七状态；未使用 SQLite |
| 执行 | 真实 MySQL 上 `alembic upgrade head` 退出码 0；`alembic current = 0004_booking_special_fields (head)` |
| downgrade | **未对含 10004 行数据的主库执行破坏性 downgrade**。独立空测试库因 `zhiyue_app` 仅被授权 `zhiyue` 库（1044）无法建立，改用 `alembic downgrade 0004_booking_special_fields:0003_venue_special_rules --sql` 离线验证：生成 5 条 `DROP COLUMN` + 1 条 `UPDATE alembic_version`，语句正确 |

### 索引决策（不新增 `ix_bookings_status_venue_start`）

在 100 场地 / 10000 历史预约数据上用 `EXPLAIN ANALYZE` 实测（20 个场地的一页查询）：

| 方案 | 访问路径 | cost | 实际耗时 | 结论 |
|---|---|---|---|---|
| A 现状：`status IN + venue IN + 半开重叠` | `ix_bookings_status`，扫描 967 行 | 436 | 1.09..5.08 ms | 基线 |
| E 候选索引 `(status, venue_id, start_at)` | 候选索引，扫描 201 行 | 107 | 0.219..1.24 ms | 对空档查询有收益，但待审批列表**未选用** |
| D 强制现有 `ix_bookings_venue_time` | 索引范围扫描 16 行 | 14 | 0.073..0.755 ms | 需 hint |
| **G 最终方案**：收窄 `start_at >= day_start - 120min` + 半开 `end_at > day_start` | 优化器自然选 `ix_bookings_venue_time`，16 行 | 17.6 | **0.0471..0.176 ms** | 无需 hint / 无需新索引 |

- 待审批列表 `WHERE status='PENDING_APPROVAL'` 已走 `ix_bookings_status`（275 行、cost 96.2），候选索引未被优化器选用，**无收益**。
- G 利用「单次预约 ≤ 120 分钟且禁止跨天」的既有业务约束，保持与创建校验完全相同的半开重叠语义，返回行数与 A 相同（16 行，完整性已验证），代价约为候选索引方案的 1/7。
- 结论：**不创建计划中的 `ix_bookings_status_venue_start`**，避免写放大与无收益索引；与设计文档 §6.1 的建议差异在此备案，未擅自修改 S4-1 待审核文档。

---

## 3. 交付物 2：真实 MySQL 表结构核验

迁移后 `SHOW CREATE TABLE bookings` 核验：

- 列数 **15 → 20**；5 个新列类型与 `IS_NULLABLE=YES` 均正确；
- `ck_bookings_status` 仍为 `PENDING_APPROVAL / PENDING_CHECKIN / CHECKED_IN / COMPLETED / CANCELLED / NO_SHOW / REJECTED`（无 `EXPIRED`）；
- 索引集合不变：`PRIMARY`、`booking_no`、`approved_by`、`ix_bookings_booking_no`、`ix_bookings_venue_id`、`ix_bookings_user_id`、`ix_bookings_status`、`ix_bookings_venue_time`、`ix_bookings_user_status`；**无 `ix_bookings_status_venue_start`**；
- `SELECT COUNT(*) FROM bookings WHERE matched_rules IS NOT NULL OR ...` = **0**（历史行新列全 NULL，未回填）；
- 记录数迁移前后一致：`venues 102`、`venue_hours 102`、`venue_maintenance 19`、`venue_special_rules 33`、`bookings 10004`、`users 4`、`credit_accounts 4`；
- `alembic_version = 0004_booking_special_fields`。

---

## 4. 交付物 3：空档查询 API 实现

`GET /api/venues/available`（**公开只读，无需登录**）：

- 路由声明在 `backend/app/api/venues.py` 的 `GET /venues/{venue_id}` **之前**（实测 200 而非 422，用例 A4-00a）；
- 参数：`date`（必填 `YYYY-MM-DD`）、`capacity_min`（可选）、`equipment`（可重复）、`page`（默认 1）、`page_size`（默认 20、上限 100）；**第一版不实现 `start_time`/`end_time`**（E4-11 验证传入被忽略、结果不变）；
- 响应严格按草案 §2.2：`date / window{now,latest_bookable_at} / items[] / total / page / page_size`，item 含 `venue_id / name / location / capacity / college_id / college_name / slots / available_minutes / rule_hint{rule_types,requires_approval_possible}`；时间为北京时间 `YYYY-MM-DDTHH:mm:ss`（秒级、无 Z、无偏移）；
- 错误：`date` 非法或 `equipment` 非法枚举 → `422 / 10002`；超出 72h → `400 / 30005`（不返回空列表）；
- 计算集中在 `backend/app/services/availability.py`：复用 `venue_hours`（weekday 0=周一、具体星期优先、相邻合并）、`venue_maintenance` 半开重叠、`ACTIVE_BOOKING_STATUSES`（由 `venues.py` 提升为 `models/booking_status.py` 常量共用）、`SPECIAL_EQUIPMENT` 规则配置、30 分钟刻度、`now <= slot_start <= now+72h` 含两端；
- `capacity_min` 只匹配非空 `capacity`；`equipment` 仅筛「启用中的特殊设备审批条件」，**不代表场地已配备设备**；
- 全程批量查询（场地 / 开放时间 / 维护 / 预约 / 规则各一次 IN 查询），避免 N+1；**只读，不插入 Booking、不占位**；
- `beijing_now()` 为模块内局部实现，Q8 时间工具函数落位**仍未确认**，未新建全局时间模块。

变更文件：`backend/app/api/venues.py`、`backend/app/services/availability.py`（新）、`backend/app/schemas/venue_availability.py`（新）、`backend/app/models/booking.py`、`backend/app/models/booking_status.py`。

---

## 5. 交付物 4 / 7：API 自动化测试与冲突证据

脚本 `docs/acceptance/s42_acceptance.py`，结果 `docs/acceptance/s42_results.json`；基于真实 MySQL + `TestClient`，前置数据由 `backend/scripts/seed_s42_test_data.py` 幂等生成（100 个 S4-2 场地 + 10000 条历史预约 + 功能场景）。

**26/26 PASS**：

| 用例 | 结果 |
|---|---|
| A4-01 开放时间一致性 | F01 `08:00-12:00 / 14:00-18:00`，`available_minutes=480` |
| A4-02 仅 ENABLED / 容量 / 设备审批条件 | 停用场地不返回；`capacity_min=25` 时 20 不返回、30 返回；设备规则启用场地命中、禁用场地与其他规则场地不命中 |
| A4-03 维护半开边界 | F03（维护 10:00-10:30）→ `08:00-10:00 / 10:30-20:00`，09:30-10:00 不误删、10:30-11:00 保留 |
| A4-04 只读 | 前后各表行数完全一致（bookings 10004、audit_logs 603 等） |
| 三类活跃占用 | F04 → `08:00-09:00 / 09:30-10:00 / 10:30-11:00 / 11:30-20:00`；`PENDING_APPROVAL`、`PENDING_CHECKIN`、`CHECKED_IN` 剔除，`CANCELLED`（12:00-12:30）不剔除 |
| 其他补充 | 无开放时间不返回、具体星期优先通用配置、相邻区间合并、过去时段不返回、72h 边界、超 72h → 400/30005、NULL 容量行为、equipment 多值、非法枚举、分页边界、路由不被拦截、非法 date、start_time/end_time 忽略、slots 30 分钟刻度 |

后端全量回归：`pytest -q` **182 passed**（61.01 s）。其中 `tests/test_s35_special_rules_integration.py::test_table_exists_and_migration_applied` 原为写死「`alembic_version` 恰为 0003」的过时断言，随 0004 迁移必然失败；已改为「版本号 ≥ 0003 + `venue_special_rules` 表结构存在」，保留原意且不再随迁移链失效。

---

## 6. 交付物 5 / 6：小程序页面与运行验证

复用 `utils/request.js`（统一信封、token 注入、`handleUnauthorized`）与 `api/index.js`（新增 `getAvailableVenues`，手工展开 `equipment` 重复 query），未新建 request 工具。

新增 `pages/availability/index.{js,json,wxml,wxss}`，并在 `app.json` 注册、首页加入口：

- 日期选择（`picker`，范围由后端 `window.now` 校正）、最小容量、特殊设备审批条件多选、场地列表、每场地 slots、无结果、加载中、请求失败提示（含 `30005` 专门文案与重试）、分页「加载更多」、下拉刷新；
- 前端**只展示后端 slots**：对 `start_at/end_at` 仅做字符串切片取 `HH:mm`，不 `new Date()` 转换、不用 `toISOString()`；
- 文案：「需要特殊设备（需审批）」「勾选表示使用该设备需管理员审批，不代表场地已配备该设备」「含特殊预约审批条件」，**未暗示设备能力**；
- 静态校验：5 个 JS 文件 `node --check` 通过、5 个 JSON 解析通过、页面四件套齐全。

**运行验证：NOT TESTED。** 微信开发者工具 1.06.2504030 已安装（`D:\微信web开发者工具\微信开发者工具.exe`）但本轮未启动、未编译、未真机联调；`project.config.json` 为 `appid: touristappid`（游客模式，真机预览/上传受限）；`apiBaseUrl: http://localhost:8000`。本轮**不声称任何真机联调或页面渲染通过**。

---

## 7. 交付物 8：性能测试数据

| 指标 | 值 |
|---|---|
| 数据集 | 102 个场地（其中 100 个 S4-2 场地）/ 10004 条预约（10000 历史） |
| 请求 | 50 次 TestClient 串行 GET，`page_size=20`、轮询 page 1–5 |
| **P95** | **55.441 ms** |
| 平均 / 最小 / 最大 | 51.257 / 44.577 / 112.154 ms |
| SQL 执行计划 | `EXPLAIN ANALYZE` 关键冲突查询走 `ix_bookings_venue_time`，`cost=17.6`、实际 `0.0471..0.176 ms`、16 行（完整文本见 `s42_results.json`） |
| 索引分析 | 见本报告 §2；候选索引对比实测，结论不新增 |

**说明**：这是单进程串行 50 次请求，**不是并发压测**；不得把该结果标记为 `NFR-P02 已通过`。NFR-P02 需在 S4-7 做并发实测后再判定。100 场地/10000 条数据由可重复脚本生成，非小样本伪装。

---

## 8. 交付物 9：变更文件清单

**后端 / 迁移 / 验收（提交 `1ffc8ce`）— 11 个文件**

```
backend/alembic/versions/0004_booking_special_fields.py   （新）
backend/app/api/venues.py                                  （改：新增 available 路由、常量共用）
backend/app/models/booking.py                              （改：同步 5 个 Mapped 列）
backend/app/models/booking_status.py                       （改：新增 ACTIVE_BOOKING_STATUSES 共用常量）
backend/app/schemas/venue_availability.py                  （新）
backend/app/services/availability.py                      （新）
backend/scripts/seed_s42_test_data.py                      （新）
backend/tests/test_s35_special_rules_integration.py         （改：迁移版本基线断言）
docs/S4-2-0_ADMISSION_CHECK.md                             （新，含复核补记）
docs/acceptance/s42_acceptance.py                          （新）
docs/acceptance/s42_results.json                            （新）
```

**小程序（提交 `e6b1d7e`）— 8 个文件**

```
mini-program/api/index.js                                 （改：getAvailableVenues）
mini-program/app.json                                      （改：注册页面）
mini-program/pages/index/index.js / index.wxml              （改：入口）
mini-program/pages/availability/index.js / .json / .wxml / .wxss （新）
```

**本报告**：`docs/S4-2_ACCEPTANCE_REPORT.md` — 首版提交 `0997c95`（`0997c95edef9d617a7e76f32df0ecf87d5663248`，新增）、远程同步最终核对补记提交 `344f7b3`（`344f7b30365ea6e555e67689f7675dd6ab2ff14d`，修改）。四笔交付提交的作者、完整 ID 与远程核对结果统一见 §9。

未提交（按用户指示保留）：`docs/S4-1_*.md` 五份待审核草案、`docs/A7_ACCEPTANCE_REPORT.md`、`docs/M1-0_BASELINE_REVIEW.md`、数据库备份文件（位于仓库外 `db_backups/`）。

---

## 9. 交付物 10：Git 提交与远程同步核对（S4-2 最终收尾统一版）

本节依据最终收尾时重新执行的五条命令实测结果统一：`git branch --show-current`、`git status --short`、`git log --oneline --decorate -8`、`git log --format="%H | %an <%ae> | %s" -8`、`git ls-remote origin refs/heads/main`；不沿用任何中间汇报中的旧值。

### 9.1 四笔 S4-2 交付提交（`main` 单分支）

| 序 | 短 ID | 完整 Commit ID | 作者 | 邮箱 | 提交说明 | 修改文件 |
|---|---|---|---|---|---|---|
| 1 | `1ffc8ce` | `1ffc8ceca6433e42219a0fe1108d8ae86a9ce3d6` | 唐子淇 | `1946657609@qq.com` | `feat(backend): S4-2 0004 迁移与场地空档查询接口（含自动化验收）` | 11（新增 8 / 修改 3） |
| 2 | `e6b1d7e` | `e6b1d7e9cc961e9f656a19308f90094b75798cb5` | 梁润怡 | `1813535029@qq.com` | `feat(mini-program): S4-2 空档筛选与结果展示页面（复用 request 封装）` | 8（新增 4 / 修改 4） |
| 3 | `0997c95` | `0997c95edef9d617a7e76f32df0ecf87d5663248` | 唐子淇 | `1946657609@qq.com` | `docs(stage4): 新增 S4-2 空档查询验收报告` | 1（新增本报告） |
| 4 | `344f7b3` | `344f7b30365ea6e555e67689f7675dd6ab2ff14d` | 唐子淇 | `1946657609@qq.com` | `docs(stage4): 补记 S4-2 远程同步最终核对结果` | 1（修改本报告） |

提交时间（GMT+8）：`1ffc8ce` 10:08:19、`e6b1d7e` 10:08:26、`0997c95` 10:13:15、`344f7b3` 10:14:26。文件清单经 `git show --name-status` 逐笔核对：第 1 笔见 §8「后端 / 迁移 / 验收」清单，第 2 笔见 §8「小程序」清单，第 3、4 笔均为 `docs/S4-2_ACCEPTANCE_REPORT.md`。

### 9.2 分支、HEAD 与 origin/main 实测

| 检查 | 实测结果 |
|---|---|
| `git branch --show-current` | `main` |
| `git status --short` | 无已跟踪文件改动；仅 7 个未跟踪文档（5 份 `docs/S4-1_*.md` 草案、`docs/A7_ACCEPTANCE_REPORT.md`、`docs/M1-0_BASELINE_REVIEW.md`） |
| 本地 HEAD | `344f7b30365ea6e555e67689f7675dd6ab2ff14d` |
| 本地 `origin/main` 引用 | `344f7b30365ea6e555e67689f7675dd6ab2ff14d` |
| `git ls-remote origin refs/heads/main` | `344f7b30365ea6e555e67689f7675dd6ab2ff14d	refs/heads/main`（退出码 0） |
| `git rev-list --left-right --count origin/main...HEAD` | `0	0`（无 ahead / behind） |
| `git log --oneline --decorate -8` 首行 | `344f7b3 (HEAD -> main, origin/main, origin/HEAD)` |

**最终结论**：当前分支 `main`；本地 HEAD、本地 `origin/main` 引用与 GitHub 远端 `refs/heads/main` 三者完全一致，均为 **`344f7b30365ea6e555e67689f7675dd6ab2ff14d`**；四笔提交真实存在，顺序为 `1ffc8ce → e6b1d7e → 0997c95 → 344f7b3`。`58d71ee` 仅是 S4-2 开始前的阶段三基线提交（见 §1 准入复核表），**不是本阶段 HEAD**。

### 9.3 远程同步过程（含网络故障，如实记录）

首次推送时 GitHub 间歇不可达：直连报 `Recv failure: Connection was reset` / `curl 28 Failed to connect to github.com:443`，经环境代理报 `schannel: server closed abruptly`，`git ls-remote` 一度同样失败；当时本地 `origin/main` 引用仍为 `58d71ee`。远端恢复可达后重试推送成功，推送链最终为 **`58d71ee..344f7b3  main -> main`**；收尾复核 `git ls-remote origin refs/heads/main = 344f7b30365ea6e555e67689f7675dd6ab2ff14d`，与本地 HEAD 一致，**最终状态：已同步**。

本节初稿（`0997c95` 时期）曾如实记录「BLOCKED / 未同步」并以 `0997c95` 为当时 HEAD，那是中间真实状态；本最终收尾版已统一为上述四笔提交与实际远端结果，**未改写任何已推送提交历史**，也未把失败描述成成功。`344f7b3` 是 S4-2 交付链最后一笔；本文件此后的收尾修订提交 ID 及提交后 `HEAD`/`origin/main` 复核结果，记入 S4-2 最终交付汇报与工作日志，不在此冒充交付链 HEAD。

### 9.4 协作纪律

未使用 `git add -A`、rebase、amend、force push；每次提交前 `git diff --cached --check` 干净；四笔提交的作者姓名与邮箱经 `git log --format` 逐笔复核，与实际负责人一致；未修改阶段三历史提交，未覆盖他人未提交修改。

---

## 10. 交付物 11：验收结论与遗留

**结论**：S4-2 的迁移、后端接口、小程序页面、自动化验收与性能数据均已完成并留证；自动化验收 26/26 PASS、全量回归 182 passed、查询只读、迁移未破坏原数据。

**遗留 / 限制（不虚报）**：

1. S4-2 专属接口决策 D-3 / D-4 / D-6 / D-7 与「第一版不实现 start_time/end_time」**仍待项目负责人正式认可、未签字、未冻结**；实现按启动指令口径推进，正式认可需同步修订《API_CONTRACT_V2 草案》§2 / §2.5 与《双人职责与联调约定》§9。
2. S4-1 其余待签字项（Q3/Q5/Q6/Q7/Q8/Q9/Q11、D-1/D-2/D-5/D-8/D-9/D-10、规则配置 fail-closed）状态未改；Q8 时间工具函数位置仍待确认。
3. 小程序运行验证 **NOT TESTED**（微信开发者工具未启动、touristappid、未真机联调）。
4. 破坏性 downgrade **未在主库执行**；仅离线 SQL 验证，恢复保障需另行确认。
5. `NFR-P02` **未判定通过**，需 S4-7 并发实测。
6. GitHub 曾短暂不可达，已恢复并完成同步（详见 §9）；若后续网络再异常，以 `git ls-remote origin refs/heads/main` 为准。
7. 未提前开发 S4-3 预约创建；未重复执行 S4-0；未新增 `EXPIRED`；未使用 SQLite。
