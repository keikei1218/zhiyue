# 智约平台阶段四 S4-3-0：预约创建准入与设计冻结报告

> 生成日期：2026-12-09（GMT+8）
> 性质：**只读准入检查 + 待审核技术基线**。本报告**未经项目负责人审核、未签字、未冻结、未提交、未推送**，仅作为 S4-3 编码启动前的评审材料。
> 范围：S4-2 最终收尾核验、S4-3-0 只读准入、Q5/Q6/Q7/D-2/D-10/Q8/fail-closed 决策清单、代码架构建议、验收用例设计。
> 严格边界：本轮**未写任何业务代码、未建 Booking Service/API/Schema、未改数据库、未建 0005、未执行迁移、未改管理端与小程序、未使用 SQLite**。未重复开发 S4-2，未提前开发 S4-4 / S4-5 / S4-6。

---

## 1. S4-2 最终 Git 与文档收尾情况

### 1.1 五条指定命令的实测结果（未依赖历史汇报）

| 命令 | 结果 |
|---|---|
| `git branch --show-current` | `main` |
| `git status --short` | 无已跟踪文件改动；仅 7 个未跟踪文档（5 份 `docs/S4-1_*.md` 草案、`docs/A7_ACCEPTANCE_REPORT.md`、`docs/M1-0_BASELINE_REVIEW.md`） |
| `git log --oneline --decorate -8` | 顶部 `344f7b3 (HEAD -> main, origin/main, origin/HEAD)`，其后 `0997c95 / e6b1d7e / 1ffc8ce / 58d71ee …` |
| `git log --format="%H \| %an <%ae> \| %s" -8` | 四笔 S4-2 提交作者与邮箱见下表 |
| `git ls-remote origin refs/heads/main` | `344f7b30365ea6e555e67689f7675dd6ab2ff14d	refs/heads/main`（退出码 0） |

补充实测：`HEAD = 344f7b30365ea6e555e67689f7675dd6ab2ff14d`，本地 `origin/main` 引用同值，`git rev-list --left-right --count origin/main...HEAD = 0	0`。**当前分支 main，本地与远端完全一致。**

### 1.2 四笔交付提交（逐笔 `git show --name-status` 核对）

| 序 | 短 ID | 完整 Commit ID | 作者 / 邮箱 | 提交说明 | 修改文件 |
|---|---|---|---|---|---|
| 1 | `1ffc8ce` | `1ffc8ceca6433e42219a0fe1108d8ae86a9ce3d6` | 唐子淇 `<1946657609@qq.com>` | `feat(backend): S4-2 0004 迁移与场地空档查询接口（含自动化验收）` | 11（新增 8 / 修改 3） |
| 2 | `e6b1d7e` | `e6b1d7e9cc961e9f656a19308f90094b75798cb5` | 梁润怡 `<1813535029@qq.com>` | `feat(mini-program): S4-2 空档筛选与结果展示页面（复用 request 封装）` | 8（新增 4 / 修改 4） |
| 3 | `0997c95` | `0997c95edef9d617a7e76f32df0ecf87d5663248` | 唐子淇 `<1946657609@qq.com>` | `docs(stage4): 新增 S4-2 空档查询验收报告` | 1（新增） |
| 4 | `344f7b3` | `344f7b30365ea6e555e67689f7675dd6ab2ff14d` | 唐子淇 `<1946657609@qq.com>` | `docs(stage4): 补记 S4-2 远程同步最终核对结果` | 1（修改） |

提交时间（GMT+8）：10:08:19 / 10:08:26 / 10:13:15 / 10:14:26。`58d71ee` 是阶段三基线提交，**不是本阶段 HEAD**。

### 1.3 报告修订与第五笔收尾提交

`docs/S4-2_ACCEPTANCE_REPORT.md` 原 §0 写「三笔提交 / HEAD `0997c95`」、§8 有「提交 ID 见最终汇报」的模糊表述、§9 写「本地 HEAD `e6b1d7e…` / `ls-remote = 0997c95…`」，均属被后续提交取代的中间状态。本轮统一为上述四笔提交、最新交付 HEAD 完整 ID 与实际远端核对结果，并新增 §9.1–§9.4（四笔提交明细 / 实测证据 / 同步过程 / 协作纪律）。

| 项 | 修订后收尾提交 |
|---|---|
| Commit | `02174729338b2b5dd2c6d1a4763d7f7d7d4e4cd0`（短 `0217472`） |
| 作者 / 邮箱 | 唐子淇 `<1946657609@qq.com>` |
| 提交说明 | `docs(stage4): 统一 S4-2 验收报告 Git 交付记录（四笔提交与最终 HEAD/origin-main）` |
| 修改文件 | 仅 `docs/S4-2_ACCEPTANCE_REPORT.md`（+38 / −11，3 处修订） |
| Push | `344f7b3..0217472  main -> main`（直连两次 `Connection was reset` / `curl 28`，改用环境代理成功） |
| 提交后复核 | `HEAD = origin/main = git ls-remote = 02174729338b2b5dd2c6d1a4763d7f7d7d4e4cd0` |

未使用 `git add -A`、amend、rebase、force push；`git diff --cached --check` 干净。报告 §9.3 已注明 `344f7b3` 为交付链最后一笔、收尾修订提交 ID 记入交付汇报与工作日志，避免文档自指。**未改阶段三历史提交。**

### 1.4 S4-2 最终验收边界（原样保持，不重跑数据脚本）

| 项目 | 正确状态 |
|---|---|
| 0004 迁移 | PASS |
| MySQL 表结构核验 | PASS |
| 空档查询接口 | PASS |
| 自动化验收 | 26/26 PASS |
| 后端回归 | 182 passed |
| 小程序静态校验 | PASS |
| 小程序实际运行 | **NOT TESTED** |
| 50 并发压测 | **NOT TESTED，留 S4-7** |
| NFR-P02 | **尚未判定通过**（P95 55.441 ms 为 50 次串行，非并发） |
| 主库破坏性 downgrade | **未执行**（仅离线 SQL 核对） |
| S4-2 专属决策 | **尚未正式签字冻结** |

本轮**未重复运行 `backend/scripts/seed_s42_test_data.py`**，未改变 S4-2 测试数据；只执行只读查询。数据库备份 `db_backups/zhiyue_pre_0004_20261209_095217.sql` 与两份保护文件均未删除、未覆盖。

---

## 2. 当前数据库、迁移与 Booking 模型状态（只读实测）

### 2.1 环境

| 项 | 实测 |
|---|---|
| `SELECT VERSION()` | `26.10.0` |
| `SELECT DATABASE()` / `CURRENT_USER()` | `zhiyue` / `zhiyue_app@localhost` |
| `SELECT version_num FROM alembic_version` | **`0004_booking_special_fields`** |
| `@@transaction_isolation` | `REPEATABLE-READ`（S4-2 复核，本轮未改） |
| 目标库性质 | 本机开发测试库（seed 为 DEV 账号），与 `docs/DEVELOPMENT_GUIDE.md` 一致；**非生产** |

### 2.2 `SHOW CREATE TABLE bookings`（迁移后）

- **20 列**（原 15 + 0004 新增 5）；5 个新列 `expected_participants INT` / `activity_type VARCHAR(32)` / `has_external_participants TINYINT(1)` / `requested_equipment JSON` / `matched_rules JSON` 全部 `IS_NULLABLE=YES`，无 `server_default`。
- **七状态 CHECK**：`ck_bookings_status` = `PENDING_APPROVAL / PENDING_CHECKIN / CHECKED_IN / COMPLETED / CANCELLED / NO_SHOW / REJECTED`，**无 `EXPIRED`**；`information_schema.CHECK_CONSTRAINTS` 中另有 `ck_credit_accounts_score_range`、`ck_credit_records_type`。
- **`booking_no` 唯一约束**：`UNIQUE KEY booking_no (booking_no)`（`NON_UNIQUE=0`），另有冗余普通索引 `ix_bookings_booking_no`；`PRIMARY KEY (id)` AUTO_INCREMENT。
- 索引：`approved_by`、`ix_bookings_venue_id`、`ix_bookings_user_id`、`ix_bookings_status`、`ix_bookings_user_status(user_id,status)`、`ix_bookings_venue_time(venue_id,start_at,end_at)`；**无排他/唯一时段约束**，冲突只能靠业务层锁保证。
- 外键：`venue_id → venues.id RESTRICT`、`user_id → users.id RESTRICT`、`approved_by → users.id SET NULL`。
- `bookings` 10004 行；5 个新列有值的行数 = **0**；`DISTINCT status` 覆盖全部 7 种状态。

### 2.3 关联表

| 表 | 列 | 行数 | 与 S4-3 的关系 |
|---|---|---|---|
| `credit_accounts` | 5（`id / user_id / score / suspended_until / updated_at`） | 4 | Q6 停权判定来源，`suspended_until` 存在且可空 |
| `credit_records` | 8 | 0 | 阶段六积分流水，S4-3 不写 |
| `audit_logs` | 8（`operator_id / action / target_type / target_id / detail / ip_address / created_at`） | 717 | 预约创建审计，须与 Booking 同事务 |
| `venue_special_rules` | 7（`id / venue_id / rule_type / is_enabled / config JSON / created_at / updated_at`） | 33 | 规则匹配与 fail-closed 来源 |
| `venue_hours` | 5（`weekday / open_time / close_time`） | 102 | 开放时间校验 |
| `venue_maintenance` | 5（`start_at / end_at`） | **0** | 维护冲突校验；见下方说明 |
| `venues` | 9（含 `capacity`、`status`） | 102 | ENABLED / 容量校验 |
| `users` | 9 | 4 | 身份与 `is_active` |

> 说明：S4-2 验收报告曾记录 `venue_maintenance 19`、`audit_logs 603`，本轮只读实测为 `0` / `717`。本轮**未运行任何写操作或数据生成脚本**，差异属于既有测试数据的当前状态，不影响 S4-2 已验收结论。S4-3 的维护冲突用例需用**独立、可重复的测试夹具**准备数据，不得靠重跑 S4-2 脚本改变现状（见 §10）。

### 2.4 Booking ORM 与模型

`backend/app/models/booking.py`：`Booking` 已含 0004 的 5 个 `Mapped` 列（`expected_participants: int|None`、`activity_type: str|None`、`has_external_participants: bool|None`、`requested_equipment: list[str]|None`、`matched_rules: dict|None`），`booking_no` 为 `unique=True, index=True`，`status` 的 `CheckConstraint` 仍为七状态。`BookingCheckin` 模型独立存在。
`backend/app/models/booking_status.py`：七状态常量 + `BOOKING_STATUSES`，S4-2 提升的 `ACTIVE_BOOKING_STATUSES` 为三态 `PENDING_APPROVAL / PENDING_CHECKIN / CHECKED_IN`。
**结论：0004 已完成且未重复执行；本轮不改迁移、不加 `EXPIRED`、不改状态约束。**

---

## 3. 预约创建所需代码现状（以真实代码为准）

### 3.1 缺失能力逐项核实

| 能力 | 现状 | 证据 |
|---|---|---|
| Booking 创建路由 `POST /api/bookings` | **不存在** | `app/api/` 仅 `admin_users / auth / deps / health / users / venues`；`app/main.py:74-79` 只注册 6 个 router，无 bookings |
| Booking Service | **不存在** | `app/services/` 仅 `availability.py` |
| Booking Create Schema | **不存在** | `app/schemas/` 无 `booking.py` |
| `booking_no` 生成服务 | **不存在** | 全项目仅 `models/booking.py:44` 字段定义与 `api/venues.py:561` 读取回显 |
| 特殊规则实际匹配函数 | **不存在** | `core/special_rules.py` 只有 4 个 `RULE_TYPES` / `ACTIVITY_TYPES` / `EQUIPMENT_TYPES` 常量，无 `match_*` 函数；无 `matched_rules` 写入逻辑 |
| 预约创建自动化测试 | **不存在** | `backend/tests/` 18 个文件均为阶段一～三与 S3-x 用例，无 booking 创建用例 |
| 错误码 30016 / 30017 / 30018 | **未落地** | `core/codes.py:38-57` 的 `BUSINESS_CODES` 只到 `30015`；契约草案登记为「新增，待批准」 |

### 3.2 可复用资产

| 资产 | 位置 | 说明 |
|---|---|---|
| 活跃状态集合 | `models/booking_status.py:36-40`；`api/venues.py:74` 别名 `_ACTIVE_BOOKING_STATUSES` | 空档查询与创建必须共用，禁止两处漂移 |
| 半开区间重叠 | `api/venues.py:539-551`（`start_at < end_at AND end_at > start_at`）；`services/availability.py:103-105` | 维护与预约冲突同口径 |
| 开放时间选择 | `services/availability.py:78-89`：具体 `weekday` 优先，缺失才回退 `weekday IS NULL`；`_merge_intervals` 合并相邻/重叠 | `weekday 0=周一` |
| 30 分钟网格 | `services/availability.py:40, 94-98`（`_SLOT_MINUTES=30`，网格单元完整落在开放区间内） | 创建校验须同刻度 |
| 72 小时窗口 | `services/availability.py:100,132`：`now <= slot_start <= now+72h` 含两端 | 与契约 §3.3 第 6 步一致 |
| 120 分钟 | `services/availability.py:44,200`：`_MAX_BOOKING_MINUTES=120` **仅用于 `start_at` 下界收窄（性能）**，不是时长校验 | 创建侧必须独立实现 30/120 分钟校验 |
| 场地状态常量 | `schemas/venue.py` 的 `VENUE_STATUS_ENABLED` | 仅 ENABLED 可创建 |
| 时间归一化 | `schemas/venue.py:188-192` `_to_shanghai_naive`；`services/availability.py:47-49` `beijing_now()` | **两处重复实现**，Q8 待统一 |
| 规则保存侧结构校验 | `schemas/venue_special_rule.py:33-71` `model_validator` 校验四类 config | 只能防接口写入，不能防人工改库/历史数据 → fail-closed 仍必要 |
| 认证与会话 | `api/deps.py:29-61` `get_current_user` 用 `db.get(User, user_id)`；`core/database.py:50-68` `autoflush=False / autocommit=False`，`get_db` **只 `close()` 不 `commit()`** | Q7 与单一事务入口的直接依据 |

### 3.3 空档查询与预约创建的一致性核对

| 检查项 | 空档查询现状 | 创建预约必须做的（同一口径，事务内重跑） |
|---|---|---|
| 开放时间 | 具体星期优先、通用兜底、相邻合并、单元不跨开放边界 | 完整落在合并后的开放区间内（契约 §3.3 第 7 步） |
| 30 分钟网格 | 单元按 30 分钟切分 | `start_at`/`end_at` 均须对齐刻度 → 30001 |
| 最短 / 最长 | 返回的是**合并后的连续可用区间，可能 >120 分钟**；`_MAX_BOOKING_MINUTES` 只用于查询下界 | 独立校验 `30 ≤ 时长 ≤ 120` → 30002 / 30003 |
| 滚动 72 小时 | `now <= slot_start <= now + 72h` 含两端 | 同式校验 → 30005 / 30006 |
| 不得跨天 | 按单个 `date` 计算，天然不跨天 | 显式校验同一自然日 → 30008 |
| 维护窗口 | 半开区间重叠剔除 | 同式校验 → 30007 |
| 活跃状态集合 | `ACTIVE_BOOKING_STATUSES` 三态 | 同三态 + 冲突查询 `FOR UPDATE` → 30004 |
| 场地 ENABLED | `Venue.status == VENUE_STATUS_ENABLED` | 同判定 → 30007（并复核刚被停用，见 `populate_existing`） |
| 容量 | `capacity_min` 仅匹配非空 `capacity`，是**筛选**不是约束 | `expected_participants <= capacity`（D-10 未决）→ 30016 |
| 特殊规则配置 | `equipment` 只筛「启用中的特殊设备审批条件」，**不代表设备能力**；坏配置 `continue` 保守跳过 | 规则匹配 + 条件必填 + **fail-closed 拒绝** → 30018 |

**两条硬性原则**：

1. **空档查询只是候选时段发现，不是创建预约的授权依据。** `GET /api/venues/available` 是公开只读、无登录、不占位；从查询到提交之间存在任意时间差，场地可能被停用、被维护覆盖、被他人预约。因此 `POST /api/bookings` 必须在**自己的事务内**按契约 §3.3 重新执行全部 14 步校验，不得信任前端传入的 slots 或任何客户端「已校验」标记。
2. **口径差异须裁定**：空档查询对坏规则配置是「保守跳过、该场地仍可展示」，创建侧按 S4-1 草案要求「fail-closed 拒绝」。若两者不同，用户会看到可约时段却下单失败。该差异已列入 §4.7 与 §12 待确认，**本轮不自行选择口径**。

---

## 4. S4-3 开发前决策清单（建议 / 证据 / 风险 / 推荐方案 / 状态）

> 通例：**全部为「待批准」，未签字、未冻结。** 下列「推荐方案」是技术建议，不代表已获负责人认可；确认后须同步修订五份 S4-1 草案并在《双人职责与联调约定》§9 决策记录追加一行。

### 4.1 Q5 预约编号

| 维度 | 内容 |
|---|---|
| 建议 | 采用 **`B + 预约日期 + Booking 自增 ID`**（`B{start_at:%Y%m%d}{id:06d}`，长度 15 < 32），**保留数据库 `UNIQUE KEY booking_no` 作为最后防线** |
| 证据 | `booking_no VARCHAR(32) NOT NULL UNIQUE` + `ix_bookings_booking_no`；全项目无生成逻辑；S4-1《剩余决策问题清单》Q5 推荐方案 B；契约草案 §3.2 的 `B20261210-000001` 与 V1 的 `B20261122001` 均标注「示意值」 |
| 风险 | ① 与 V1 示例「日期 + **当日序号**」形态不一致，若验收方要求严格复现需改选方案 A（新增 `booking_daily_seq` 表，需 0005 迁移）；② 临时值必须在插入时就唯一，否则并发下撞唯一键；③ 小程序展示/搜索不得假设固定长度或格式 |
| 推荐方案（同事务、无竞态） | ① `INSERT bookings (booking_no = 'T' + uuid4().hex[:20], …)` —— 临时唯一值，长度 ≤ 21，避免两个并发事务在拿到 id 前互撞；② `db.flush()` → 取 `AUTO_INCREMENT` 的 `id`（此时事务未提交，其他会话看不到该行）；③ `booking_no = f"B{start_at:%Y%m%d}{id:06d}"` 并 `db.add` 更新；④ 再 `db.flush()` 让 UNIQUE 生效；⑤ **由 `booking_service` 单一入口 `db.commit()`**。因 `id` 全局唯一，编号必然唯一，**无需重试、无需当日序号表、无需跨场地公共锁**；任一步失败整体 `rollback`，临时值随事务消失，不留脏数据 |
| 状态 | **待批准**。确认前契约中的 `booking_no` 仍为示意值，A4-05 类断言无基准 |

### 4.2 Q6 信用停权

| 维度 | 内容 |
|---|---|
| 建议 | 创建预约时读取 `credit_accounts.suspended_until`：`now < suspended_until` 拒绝；**`now == suspended_until` 视为已解禁**；阶段四**只读、不写**停权状态；停权产生/解除规则留阶段六 |
| 证据 | `credit_accounts.suspended_until` 列存在（`models/credit.py:35-37`，DB 5 列 / 4 行）；`users.is_active=false` 已由 `get_current_user` 在 `deps.py:55-57` 返回 401，无需重复判断；`credit_records=0`，无真实停权数据；契约 §3.3 第 11 步与 §9 登记 `30017 ACCOUNT_SUSPENDED` |
| 风险 | ① **S4-1 草案当前口径为「Q6 确认前不实现第 11 步停权校验、30017 只登记不启用」**，与本次建议存在张力，若提前实现会与待审核草案冲突；② `codes.py` 无 30017，需新增错误码与前端提示；③ 无真实停权数据，验收只能用测试夹具造数据；④ 读取需走 `user.credit_account` relationship，无账户应视为未停权 |
| 推荐方案 | 若批准：落位契约 §3.3 第 11 步，`400 / 30017`，边界用严格 `<`（`==` 放行）；复用 `user.credit_account`，无账户不拒绝；错误码号段需双方确认。**若未批准则按草案现状跳过该步，不得自行纳入 S4-3** |
| 状态 | **待批准**（需梁润怡确认「阶段四只读」、唐子淇确认号段、双方确认边界；并同步修订草案） |

### 4.3 Q7 预约冲突并发控制

| 维度 | 内容 |
|---|---|
| 建议 | 方案 **A′**：场地行 `SELECT … FOR UPDATE` + 冲突查询 `FOR UPDATE` **当前读** + 全局锁序「场地行 → 预约行」；创建与后续审批共用同一把场地锁；**不要求场地锁是事务第一条 SQL** |
| 证据 | `get_current_user` 的 `db.get(User, …)`（`deps.py:52`）已 autobegin，S4-1 实测 `session.in_transaction()` 由 `False → True`；`@@transaction_isolation = REPEATABLE-READ`；`get_db` 只 `close()`（`database.py:62-68`）；场地行 `FOR UPDATE NOWAIT` 互斥实测 `3572`（S4-1 修订稿，两会话 rollback 无写库）；`bookings` 无排他约束，仅 `ix_bookings_venue_time` 普通索引；契约草案 §3.4「三条硬性要求」 |
| 风险 | ① 强依赖「冲突查询必须 `FOR UPDATE`」的实现纪律，只锁场地行而用普通 `SELECT` 会因 RR 旧快照导致双占；② RR 下范围扫描加 next-key 锁，可能阻塞同场地邻近时段；③ `innodb_lock_wait_timeout`（默认 50s）超时须捕获转 `30004`，不得透出 SQL 错误；④ **50 并发业务正确性未实测** |
| 推荐方案 | 见 §8「锁与事务方案」：`populate_existing=True` 取最新场地行 → 冲突查询 `FOR UPDATE` → INSERT Booking + AuditLog → 单一入口 commit；审批复核同锁序且排除自身 `id <> :booking_id`；取消/结束只锁预约行，不形成环 |
| 状态 | **待批准**；**50 并发验证 NOT TESTED，最终验收留 S4-7**，不得写成已通过 |

### 4.4 D-2 特殊规则条件必填

| 维度 | 内容 |
|---|---|
| 建议 | 启用某类规则 ⇒ 对应输入**必须提供**：人数规则 → `expected_participants`；活动类型 → `activity_type`；校外人员 → `has_external_participants`；特殊设备 → `requested_equipment`。严格区分「未提交 / `null` / `false` / `[]`」 |
| 证据 | 契约草案 §3.1 三态判定表；《Booking 数据模型冻结方案》§3.1.1；状态机 §5.1 第 4 步；`core/special_rules.py` 四类规则常量；保存侧 `schemas/venue_special_rule.py` 已有 config 结构校验 |
| 风险 | 不采纳则存在「不填人数即可绕过审批」的漏洞，A4-06 类用例结论不成立；实现时若用 `not field` 判断，会把合法的 `false` / `[]` 误判为缺失；前端表单需同步做条件必填 |
| 推荐方案 | 服务端用 `field is None` 判缺失：键缺失或显式 `null` + 规则启用 → `400 / 30018`；显式 `false` / `[]` → 允许且**不命中**；`has_external_participants is True` 才命中校外人员规则；`requested_equipment` 空数组合法且合法枚举去重后 ≤ 4 |
| 状态 | **待批准** |

### 4.5 D-10 场地容量

| 维度 | 内容 |
|---|---|
| 建议 | **本轮不自行选择业务含义**，把三种口径摊开交负责人裁定；技术推荐「甲：硬上限」 |
| 证据 | `venues.capacity` 可空（DB 9 列）；契约 §3.1 遗留说明；模型冻结 §3.4 给出真实空隙：**场地 `capacity=12` 但未启用人数规则、请求不填 `expected_participants` → 容量校验被跳过，12 人房间可被 200 人预约**；空档查询的 `capacity_min` 只筛非空容量，不构成约束 |
| 风险 | 采纳甲需同步改模型冻结 §2 必填表、§3.1、契约 §3.1 字段表与 §3.3 第 12 步、前端表单；不采纳则保留超员绕过；直接影响验收用例 21「容量规则边界」的预期 |
| 推荐方案 | 甲：`capacity` 非空 ⇒ `expected_participants` **无条件必填**，`> capacity` → `400 / 30016`；`capacity IS NULL` 时只校验 `1–10000`，不得把 NULL 当 0 或无限。备选乙「填了才校验」改动最小但保留绕过，备选丙仅对启用人数规则场地强制仍有空隙 |
| 状态 | **待确认（不得在未确认前自行收紧或放宽）** |

### 4.6 规则配置异常 fail-closed

| 维度 | 内容 |
|---|---|
| 建议 | `venue_special_rules.config` 缺字段 / 类型错误 / 枚举非法时：**禁止创建预约** + 服务端 `ERROR` 日志（含 `venue_id`、`rule_id`、原因，不回传 JSON 原文、SQL 或堆栈）+ 学生侧 `400 / 30018` 统一文案；不允许按「不命中」继续创建 |
| 证据 | 模型冻结 §5.1、状态机 §5.2/§5.3；`config` 为 JSON 列（DB 7 列 / 33 行）；保存侧 `model_validator` 只能防接口写入，人工改库、旧版本结构、枚举调整后的遗留数据仍可能出现；伪代码 `rule.config["min_participants"]` 是「假定键存在」的写法，实现必须包取值校验 |
| 风险 | 一条坏配置会让该场地暂时无法预约（**有意取舍**：宁可拒绝服务，也不静默把审批降级为免审批）；与空档查询 `availability.py:170-176` 的「坏配置 `continue` 跳过」口径不一致，会造成「看得到、约不了」 |
| 推荐方案 | 匹配侧先做 config 结构/类型/枚举校验，异常抛业务异常 → 上层转 30018；**禁止 `try/except KeyError: pass`**；空档侧是否同步改为 fail-closed 单列待确认 |
| 状态 | **待批准**；口径差异待裁定 |

### 4.7 Q8 时间处理（含 `time_utils.py` 抽取）

| 维度 | 内容 |
|---|---|
| 建议 | 预约创建**沿用 S4-2 北京时间口径**：客户端只发 `YYYY-MM-DDTHH:mm:ss`（无 `Z`、无偏移），响应同格式且不二次换算；服务端当前时间统一 `now_shanghai()`，**禁止裸 `datetime.now()`**；是否新建 `backend/app/core/time_utils.py` 作为**独立设计决策**待批准 |
| 证据 | `_to_shanghai_naive` 在 `schemas/venue.py:188-192`；`beijing_now()` 在 `services/availability.py:47-49`（**两处重复**）；`bookings.start_at/end_at` 为 naive `DateTime`；`created_at` 用 `server_default=func.now()` 依赖库时区；S3-7 曾因前端 `toISOString()` 偏 8 小时而修复；契约 V1 §1.4 |
| 风险 | 抽取公共模块会改 `schemas/venue.py`，必须回归阶段三 `test_s34_maintenance_integration.py`（含 UTC 归一化用例）并保证 182 项不减；`func.now()` 依赖库时区，换机/换库需在《开发指南》固定 `time_zone='+08:00'`；不抽取则两套实现继续漂移 |
| 推荐方案 | 新建 `core/time_utils.py`（`to_shanghai_naive` / `now_shanghai` / `format_shanghai`），`schemas/venue.py` 与 `services/availability.py` 改为 import，**行为不变**；`booking_service` 只调用该模块；小程序不 `new Date()` 转换、不用 `toISOString()` |
| 状态 | **待批准（工具函数位置未定）** |

**补充待确认（本轮新增）**：空档查询与创建预约对「坏规则配置」的口径差异（跳过 vs 拒绝）需负责人裁定；本轮不自行统一。

---

## 5. Booking Schema 设计（`backend/app/schemas/booking.py`）

> 以下为**待审核设计**，本轮未创建文件。

### 5.1 `BookingCreateRequest`

| 字段 | 类型 | 必填 | 约束 / 处理 |
|---|---|---|---|
| `venue_id` | `int` | 是 | 结构错误 → `422 / 10002` |
| `start_at` | `str` | 是 | `YYYY-MM-DDTHH:mm:ss`，由 `to_shanghai_naive` 归一化；结构错误 → `422 / 10002` |
| `end_at` | `str` | 是 | 同上，须晚于 `start_at` |
| `expected_participants` | `int \| None` | 条件必填 | `1 ≤ x ≤ 10000` 越界 → `400 / 30018`；超容量 → `400 / 30016` |
| `activity_type` | `str \| None` | 条件必填 | 声明为 `str`（`max_length=32`），**不用 `Literal`**；枚举合法性在 Service 判断 → `30018` |
| `has_external_participants` | `bool \| None` | 条件必填 | `null ≠ false`；须显式 `True` 才命中 |
| `requested_equipment` | `list[str] \| None` | 条件必填 | **允许 `[]`**；元素枚举、去重后 ≤ 4 在 Service 判断 → `30018` |

- 采用 `model_config = ConfigDict(extra="forbid")`：提交 `matched_rules` / `status` / `booking_no` / `user_id` / `approval` / `credit_deduction` 一律 `422 / 10002`，**绝不写入**。
- Schema 只负责**结构与类型**，不负责业务取值（枚举、容量、条件必填、规则匹配全部在 Service），以保证「非法枚举字符串 → 400/30018，传数字 → 422/10002」的分层可预测。
- 条件必填三态：键缺失 / 显式 `null`（规则启用时）→ 30018；`false` / `[]`（规则启用时）→ 合法且不命中；规则未启用时允许 NULL。

### 5.2 `BookingDetail`（响应 `data`）

按契约草案 §3.2 的 19 字段：`id / booking_no / venue_id / venue_name / user_id / start_at / end_at / status / expected_participants / activity_type / has_external_participants / requested_equipment / matched_rules / approval / check_in_at / actual_end_at / credit_deduction / created_at / updated_at`。

- 回显一致：四类特殊字段**与请求等值**，不做默认填充与类型转换。
- `matched_rules` 只能由服务端生成；`approval` 在 S4-3 恒为 `null`（审批属 S4-6，本阶段不提前实现）。
- 时间统一 `%Y-%m-%dT%H:%M:%S`，无偏移、无微秒、无 `Z`。

---

## 6. API 请求与响应最终设计（`POST /api/bookings`）

| 项 | 设计 |
|---|---|
| 路由 | `POST /api/bookings`，注册于 `backend/app/api/bookings.py`，在 `app/main.py` `include_router(..., prefix="/api")` |
| 认证 | `Depends(get_current_user)`，**必须登录**；`user_id` 取自 Token，不接受客户端传入（与 Q10「不新增 `/my`」一致） |
| 请求体 | `BookingCreateRequest`（§5.1）；示例值见契约草案 §3.1 A/B 两个**自洽示例**，不可混用 |
| 成功响应 | HTTP **200**（与 V1 现有实现一致，**不引入 201**），信封 `{code: 0, message: "success", data: BookingDetail}` |
| `booking_no` | 响应中的编号为**示意值**，Q5 批准前不得据此断言格式 |
| `status` | 未命中规则 → `PENDING_CHECKIN` + `matched_rules = null`；命中 ≥1 → `PENDING_APPROVAL` + `matched_rules` 非空；**二者不可交叉** |
| 错误分层 | 结构/类型 → `422 / 10002`；场地不存在 → `404 / 10004`；业务规则 → `400 / 3xxxx`（详见 §7 校验顺序）；`30016/30017/30018` 统一 HTTP 400，**不出现在 422 分支** |
| 数据隔离 | 创建只针对当前登录用户；他人资源探测属 S4-4 详情范围，本阶段不涉及 |

---

## 7. Service 调用顺序与分层

### 7.1 分层（第五部分要求）

| 层 | 文件 | 职责 | 禁止 |
|---|---|---|---|
| Model | `app/models/booking.py`、`booking_status.py` | 数据库映射、状态常量 | 业务逻辑 |
| Schema | `app/schemas/booking.py` | 结构与类型验证 | 枚举取值、库查询 |
| API | `app/api/bookings.py` | 路由、认证依赖、调用 Service、统一响应 `ok()` / `ApiError` | 直接写库、自行 commit |
| Service | `app/services/booking_service.py` | 全部业务校验、规则匹配、锁、事务、审计、编号生成 | **不返回 HTTP Response**、不 import `fastapi.HTTPException` |
| 工具 | `app/core/time_utils.py`（待 Q8）、`app/core/codes.py` | 时间归一化、错误码 | — |

- 预约编号生成**放在 `booking_service` 内部私有函数**（或同目录小工具），不另建 `booking_no_service`，避免职责碎片化。
- **事务单一入口**：只有 `booking_service.create_booking()` 可以 `db.commit()` / `db.rollback()`；`get_db` 只 `close()`；API、未来 `Credit Service` 均不得各自 commit。本阶段**不创建完整积分管理模块**（Q3 未批准）。
- Service 返回领域对象（`Booking` 或 `BookingDetail` 所需的纯数据），由 API 包装统一信封。

### 7.2 固定校验顺序（契约 §3.3，命中即返回）

| 序 | 校验 | 失败 |
|---|---|---|
| 1 | 登录态 `get_current_user` | `401 / 20001` |
| 2 | 参数结构与类型（Pydantic，不含枚举取值） | `422 / 10002` |
| 3 | 场地存在 | `404 / 10004` |
| 4 | 场地 `ENABLED` | `400 / 30007` |
| 5 | 时间基础：`end > start`、同日、30 分钟刻度、`30 ≤ 时长 ≤ 120` | `30009 / 30008 / 30001 / 30002 / 30003` |
| 6 | 72 小时窗口与不得早于当前：`now <= start_at <= now + 72h` | `30006 / 30005` |
| 7 | 完整落在当日开放时段内（合并相邻区间后判断包含） | `30009` |
| 8 | 与维护窗口无半开重叠 | `30007` |
| 9 | 与同场地活跃预约无半开重叠（**当前读**） | `30004` |
| 10 | 当前用户有效预约数 `< 2`（三态活跃计入） | `30010` |
| 11 | 信用停权（`suspended_until > now`）**Q6 待确认，确认前不实现** | `30017` |
| 12 | 容量：`expected_participants <= capacity`（**D-10 未决**） | `30016` |
| 13 | 规则入参完整性与合法性（D-2 / fail-closed） | `30018` |
| 14 | 规则匹配 → 决定 `status` 与 `matched_rules` | — |

顺序理由：先做与库状态无关的时间校验（便宜、错误明确），再做资源占用类（需查询/锁），最后做规则判定（需读规则）。**第 3–10 步必须在持有场地行锁的事务内执行**，避免 TOCTOU；锁的获取时点见 §8。

### 7.3 落库顺序

```
校验 1–2（API/Schema） → 开启业务事务（认证已 autobegin）
→ 取场地行 FOR UPDATE（含 populate_existing）→ 校验 3–8
→ 冲突查询 FOR UPDATE（校验 9）→ 校验 10–13
→ 规则匹配（14）→ 生成 status / matched_rules
→ INSERT bookings（临时 booking_no）→ flush → 取 id → 更新正式 booking_no → flush
→ INSERT audit_logs（同事务）→ db.commit()
→ 返回 BookingDetail；任一异常 → db.rollback() → 转对应错误码
```

---

## 8. 锁与事务方案（Q7 A′，待批准）

```sql
-- 会话已由 get_current_user 的 db.get(User,…) 在 REPEATABLE READ 下开启，不再 BEGIN
SELECT * FROM venues WHERE id = :venue_id FOR UPDATE;                 -- ① 场地互斥 + 当前读
SELECT 1 FROM bookings
 WHERE venue_id = :venue_id
   AND status IN ('PENDING_APPROVAL','PENDING_CHECKIN','CHECKED_IN')
   AND start_at < :end_at AND end_at > :start_at
 FOR UPDATE;                                                          -- ② 必须当前读
INSERT INTO bookings (...);
INSERT INTO audit_logs (...);
COMMIT;                                                               -- ③ 仅 booking_service
```

硬性纪律：

1. **不得声称「场地锁必须是事务第一条 SQL」**——认证依赖已先执行查询并 autobegin，RR 快照已建立；原前提不成立。
2. ① 用 `db.execute(select(Venue).where(...).with_for_update(), execution_options={"populate_existing": True})` 取**最新**场地行，避免 identity map 中的旧对象掩盖「刚被停用」。
3. ② **必须 `FOR UPDATE`**（锁定读读最新已提交版本）；若只锁场地行而用普通 `SELECT`，两个并发请求仍可能各自基于旧快照判定无冲突 → 双占。
4. **全局锁序：场地行 → 预约行**，禁止反向。创建与 S4-6 审批共用同一把场地行锁（审批冲突查询排除自身 `id <> :booking_id`）；S4-5 取消/结束只锁预约行，不形成环。跨场地请求锁不同行，互不阻塞。
5. 锁等待超时 / 死锁由 Service 捕获转 `30004`（或 `10500` 系统错误），**不得把 SQL 错误文本透给客户端**。
6. **50 个独立数据库会话的并发验证尚未执行**（需 `uvicorn --workers 1` + `ThreadPoolExecutor(50)` + 每线程独立 `httpx.Client` + `Barrier(50)`），断言「1 成功 / 49 冲突 / 1 条新增 Booking / 1 条新增 AuditLog」并记录 P95；**结论留 S4-7，本轮标 NOT TESTED**。
7. 失败事务无脏数据：任何校验失败均在 INSERT 之前返回；INSERT 之后的异常一律 `rollback`，Booking、AuditLog、临时 `booking_no` 同时撤销。

---

## 9. 状态变化与特殊规则匹配方案

### 9.1 状态

- 七状态不变，**不新增 `EXPIRED`**，不引入审批超时。
- 创建只产生两种初态：未命中 → `PENDING_CHECKIN`；命中 ≥1 → `PENDING_APPROVAL`。
- 本阶段**不实现审批流转**（S4-6）、取消/结束（S4-5）、签到（阶段五）；`approval` 恒 `null`。
- `matched_rules` 与 `status` 一致：命中时写快照（含 `version / evaluated_at / rule_set_size / rules[]`，每条含 `rule_id / rule_type / config / basis`），未命中为 `null`；**只能服务端生成**，客户端禁止提交。

### 9.2 四类规则判定口径（状态机 §5.3）

| 规则类型 | `config` | 命中条件 | 边界 |
|---|---|---|---|
| `PARTICIPANTS_THRESHOLD` | `{"min_participants": int}` | `expected_participants >= min_participants` | **含等号**：阈值 30、人数 30 命中 |
| `ACTIVITY_TYPE` | `{"activity_types": [str]}` | `activity_type ∈ activity_types` | 精确匹配；空数组合法但不命中 |
| `EXTERNAL_PARTICIPANTS` | `{}` | `has_external_participants is True` | `False` / `None` 均不命中 |
| `SPECIAL_EQUIPMENT` | `{"equipment_types": [str]}` | `requested_equipment ∩ equipment_types ≠ ∅` | **任一命中即命中**，空数组不命中 |

规则读取：`SELECT * FROM venue_special_rules WHERE venue_id=:id AND is_enabled=1 ORDER BY rule_type`。**配置缺键 / 类型不符 / 枚举非法 → fail-closed `400 / 30018` + ERROR 日志**，不得 `except: pass`。`equipment` 是**审批条件**而非场地设备能力，前端文案不得暗示已配备。

---

## 10. S4-3 验收测试矩阵（设计，均未执行）

> 所有用例状态：**NOT TESTED / 待编码后执行**。前置数据须用**独立、幂等的 S4-3 夹具**准备；不得重跑 S4-2 数据生成脚本，也不得改动现有 10004 行测试数据。

| # | 用例 | 预期 |
|---|---|---|
| 1 | 普通预约成功 | 200，未命中 → `PENDING_CHECKIN`、`matched_rules=null`、Booking+AuditLog 各 +1 |
| 2 | 人数规则命中 | 阈值含等号命中 → `PENDING_APPROVAL` |
| 3 | 活动类型规则命中 | 枚举精确匹配 → `PENDING_APPROVAL` |
| 4 | 校外人员规则命中 | 显式 `True` 命中；`False` 不命中 |
| 5 | 特殊设备规则命中 | 交集非空命中；空数组不命中 |
| 6 | 多规则同时命中 | `matched_rules.rules[]` 含全部命中项，`rule_set_size` 正确 |
| 7 | 规则配置异常拒绝 | 缺键/类型错/非法枚举 → `400 / 30018`，无 Booking、ERROR 日志 |
| 8 | 30 分钟最短 | 允许 |
| 9 | 120 分钟最长 | 允许 |
| 10 | 29 分钟拒绝 | `30002` |
| 11 | 121 分钟拒绝 | `30003` |
| 12 | 非 30 分钟刻度拒绝 | `30001` |
| 13 | 跨天拒绝 | `30008` |
| 14 | 超出 72 小时拒绝 | `30005`（含两端边界 `now+72h` 允许） |
| 15 | 过去时间拒绝 | `30006` |
| 16 | 场地停用拒绝 | `30007` |
| 17 | 维护窗口冲突拒绝 | `30007`（半开重叠） |
| 18 | 已有活跃预约冲突拒绝 | `30004`（三类活跃状态各一条） |
| 19 | 半开区间首尾相接允许 | `A.end == B.start` 不冲突 |
| 20 | 用户有效预约数量超过限制拒绝 | 第 3 条活跃预约 → `30010`（上限值待确认） |
| 21 | 容量规则边界 | `== capacity` 允许、`> capacity` → `30016`；`capacity NULL` 不判容量（**D-10 未决，预期待定**） |
| 22 | 用户数据隔离 | `user_id` 取自 Token，提交他人 `user_id` 被 `extra="forbid"` 拒绝 |
| 23 | 失败事务无脏数据 | 各失败用例后 Booking / AuditLog / credit_records 行数不变 |
| 24 | 审计记录与预约创建一致 | 同事务：`action` / `target_type=booking` / `target_id=新 id` / `detail` 含 `booking_no` 与 `rule_id` 列表 |

补充分层用例（契约 §3.3 要求）：非法枚举**字符串** → `400 / 30018`；枚举字段传**数字** → `422 / 10002`；`extra` 字段（如 `matched_rules`）→ `422 / 10002`；D-2 三态（缺失 / `null` / `false` / `[]`）各一条。

**S4-7 后续用例（本轮不执行、不虚报）**：50 个独立会话抢同场地同时段 → 1 成功 / 49 `30004` / 无重复有效记录 / AuditLog 仅 +1 / 记录 P95 与 NFR-P02 对照。

---

## 11. 两位成员分工（依据《双人职责与联调约定》§2 / §3）

| 成员 | S4-3 主责 | 具体交付 | Git 作者 |
|---|---|---|---|
| 唐子淇 | 后端预约创建 | `schemas/booking.py`、`api/bookings.py`、`services/booking_service.py`、`core/codes.py`（新增码待批准）、`core/time_utils.py`（待 Q8）、`tests/test_s4*.py`、并发与事务、自动化验收证据、报告与契约主笔 | `唐子淇 <1946657609@qq.com>` |
| 梁润怡 | 小程序预约表单 | 预约表单与输入校验、重复提交防护（按钮禁用 + 请求去重，**仅减损，不替代后端锁**）、结果页与错误提示；Review 请求/响应形态、Q3 积分签名、Q11 环境；`mini-program/**` | `梁润怡 <1813535029@qq.com>` |

协作纪律：`main` 唯一长期分支；同一文件同一时间只有一位编辑者；按实际完成者分别 commit；不用 `git add -A`；不用 rebase / amend / force push；不覆盖他人未提交修改；每小阶段验收通过后再提交；提交用 `git -c user.name=… -c user.email=…` 临时指定作者，不改全局配置。S4-3 准出前不得启动 S4-4。

---

## 12. 开始正式编码的阻塞事项

> **结论：S4-3-0 准入检查完成，但正式编码 BLOCKED。完成本报告后停止，交项目负责人审核。**

| # | 阻塞项 | 说明 |
|---|---|---|
| 1 | Q5 编号格式未批准 | `B+日期+自增ID` 是否满足「当日序号」形态；影响 `booking_no` 断言与是否需 0005 |
| 2 | Q6 停权未批准 | 与 S4-1 草案「确认前不实现第 11 步」存在冲突，须裁定；`30017` 是否启用 |
| 3 | Q7 并发方案未批准 | A′ 两条纪律（冲突查询当前读、锁序场地→预约）须签字；50 并发**未实测**，留 S4-7 |
| 4 | D-2 条件必填未批准 | 决定是否采纳；影响 `30018` 触发面与前端表单 |
| 5 | D-10 `capacity` 语义未确认 | 硬上限 vs 填了才校验；不得在未确认前自行选择 |
| 6 | 规则配置 fail-closed 未批准 | 且与空档查询「保守跳过」口径不一致，须裁定是否同步 |
| 7 | Q8 时间工具落位未定 | 是否新建 `core/time_utils.py`；抽取须回归阶段三 UTC 归一化用例并保证 182 项不减 |
| 8 | 新增错误码 30016/30017/30018 未批准 | `codes.py` 只到 30015；号段需双方确认并补 `BUSINESS_MESSAGES` |
| 9 | S4-2 专属决策未签字冻结 | D-3 / D-4 / D-6 / D-7 +「第一版不实现 `start_time`/`end_time`」仍为待认可；契约草案 §2/§2.5 仍列这两个参数，需同步修订 |
| 10 | S4-1 其余待签字项未结 | Q3（需梁润怡书面 Review）、Q9、Q11、D-1、D-5、D-7、D-8、D-9；五份草案三人签字未齐 |
| 11 | 有效预约数上限数值 | 契约 §3.3 第 10 步写 `< 2`，需确认是否为最终业务值 |
| 12 | 测试数据准备 | `venue_maintenance` 当前 0 行；S4-3 用例需独立幂等夹具，不得重跑 S4-2 脚本改变现有数据 |
| 13 | 小程序运行验证 | `touristappid`、开发者工具未启动，S4-2 已标 NOT TESTED；S4-3 前端验收口径需确认 |
| 14 | 本报告本身 | **待审核、未签字、未冻结、未提交、未推送**；不得据此直接开始编码 |

### 本轮合规性声明

- 未修改任何业务代码；未新建 Booking Service / API / Schema / 编号服务；未新建 `0005`、未执行迁移、未写数据库（仅 `SELECT` / `SHOW` / `information_schema` 查询）。
- 未修改管理端与小程序；未提交或推送任何未审核设计；未使用 SQLite。
- S4-1 五份草案、`docs/A7_ACCEPTANCE_REPORT.md`、`docs/M1-0_BASELINE_REVIEW.md`、数据库备份均保留，未删除或覆盖。
- 唯一提交为 S4-2 验收报告的 Git 记录修订（`0217472`，唐子淇），已推送并与 `origin/main` 同步。
- 未重复执行 S4-0 / S4-2 开发，未提前开发 S4-4 / S4-5 / S4-6。

**当前停在 S4-3-0 之后，等待项目负责人对上述决策逐项确认与签字，再启动正式编码。**
