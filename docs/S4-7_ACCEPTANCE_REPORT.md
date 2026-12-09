# S4-7 验收报告：并发与性能专项

> 阶段：阶段四（S4）· S4-7 并发与性能专项
> 生成时间：2026-12-09（北京时间）
> 承接：S4-6 特殊预约与审批最小闭环（已推送 origin/main，HEAD=42a6604）

---

## 1. 阶段目标

以测试、分析、性能验证为主，不重新开发 S4-2 至 S4-6 已完成业务功能：

1. 验证预约创建在真实 HTTP + MySQL 下的并发正确性（补齐此前仅 TestClient 的证据）；
2. 验证取消、提前结束、审批的并发幂等性；
3. 验证同一学生多场地并发预约的数量限制；
4. 在 ≥100 场地、≥10000 条预约数据下测量空档查询和预约提交 P95；
5. 定位数据库查询、锁等待和索引瓶颈；
6. 如有必要做最小性能优化并重新测试；
7. 为 S4-8 完整联调准备可复核证据。

---

## 2. 基线与交接核验（S4-7-0）

### 2.1 Git 状态

| 项 | 值 |
|---|---|
| 仓库根目录 | `C:\Users\keikei\WorkBuddy\2026-12-06-16-35-36\zhiyue` |
| 当前分支 | `main` |
| 本地 HEAD | `42a6604` |
| origin/main | `42a6604` |
| 工作区 | 干净（仅本轮新增 perf/ 目录） |
| S4-6 三笔提交 | `947784a`、`6b1a611`、`42a6604` 均已在远程 main |

### 2.2 数据库基线（真实 MySQL 重新读取）

| 表 | 行数 |
|---|---|
| bookings | 10004 |
| users | 4 |
| venues | 102 |
| venue_hours | 102 |
| venue_maintenance | 0 |
| venue_special_rules | 33 |
| credit_accounts | 4 |
| credit_records | 0 |
| audit_logs | 968 |
| alembic_version | 0004_booking_special_fields |

### 2.3 数据分布（影响性能结论的关键事实）

- **venue 状态**：ENABLED 101 + DISABLED 1；
- **场地命名**：`S42_PERF_*` 90 个（S4-2 压测种子）+ 真实场地 12 个；
- **booking 状态分布**：COMPLETED 6036 / CANCELLED 1973 / REJECTED 526 / NO_SHOW 502 / PENDING_CHECKIN 494 / PENDING_APPROVAL 275 / CHECKED_IN 198；
- **booking 时间范围**：2026-05-24 至 2026-12-11；
- **每场地预约分布**：S42_PERF 系列场地各约 112 条（均匀）；
- **可预约场地**：仅 99 个有 venue_hours（S42_PERF 90 + 真实场地中配置了开放时间的），`DEV场地A/B`、`S42_FUNC_05_无开放时间` 无开放时间。

> 说明：现有 `S42_PERF_*` 90 个压测场地 + 10004 条预约已满足「≥100 场地、≥10000 预约」的规模要求，**本轮直接复用，未重新生成压测数据**（符合任务书第 9 节「优先复用」要求）。

### 2.4 现有索引（bookings）

| 索引 | 列 |
|---|---|
| ix_bookings_venue_time | (venue_id, start_at, end_at) |
| ix_bookings_user_status | (user_id, status) |
| ix_bookings_status | (status) |
| ix_bookings_venue_id | (venue_id) |
| ix_bookings_user_id | (user_id) |
| ix_bookings_booking_no | (booking_no) |

### 2.5 运行环境

| 项 | 值 |
|---|---|
| OS | Windows 11 (10.0.26300) AMD64，22 逻辑核 |
| Python | 3.13.14 |
| FastAPI | 0.165.2 |
| SQLAlchemy | 2.1.10 |
| PyMySQL | 2.2.8 |
| Uvicorn | 0.56.0（单 worker，127.0.0.1:8000） |
| Pydantic | 2.14.4 |
| httpx | 0.29.0（真实 HTTP 客户端） |
| MySQL 隔离级别 | REPEATABLE-READ |
| 连接池 | SQLAlchemy 默认（pool_size=5, max_overflow=10, pool_pre_ping=True） |

---

## 3. 测量协议

- 每接口先预热 20 次，再正式采样 100 次有效请求；
- P50/P95/P99/max 由正式样本排序计算（`P95 = sorted[n*0.95]`，n=100）；
- 全部使用真实 Uvicorn + 真实 MySQL，记录真实端到端 HTTP 耗时（含网络 + 服务端 + 事务提交）；
- 成功/失败分开统计（失败按错误码归类）；
- 空档查询测试了「有结果」（day+1）、「结果少」（day+2）、「大分页」（page_size=100）三组；
- 预约提交用独立测试用户 + 独立场地，测量合法创建路径（非冲突/非 422 错误路径）。

---

## 4. 并发正确性测试结果（S4-7-1，真实 HTTP + MySQL）

测试方式：独立 Python 脚本 + httpx，`threading.Barrier` 同步并发，每个请求独立 HTTP 连接（服务端独立 Session/连接）。所有测试数据用 `S47T_<run_id>` 前缀创建，测试后按 ID 精确清理，基线恢复。

| 场景 | 结果 | 判定 |
|---|---|---|
| A. 50 用户同场地同槽 | 1 成功 + 49 冲突(30004)，DB 该槽仅 1 条，耗时 0.84s | ✅ |
| B. 同用户三场地并发 | 2 成功 + 1 超配额(30010)，DB 有效预约 2 条 | ✅ |
| C. 双重取消 | 1 成功 + 1 状态非法(30011)，CreditRecord=0（≥30min 不扣分） | ✅ |
| D. 双重提前结束 | 1 成功 + 1 状态非法(30011)，COMPLETE 流水仅 1 条 | ✅ |
| E. 双重审批（APPROVE vs REJECT） | 1 成功 + 1 状态非法(30011)，最终状态 REJECTED，无双重结果 | ✅ |
| F. 取消 vs 同槽新预约创建 | 取消成功、创建失败(冲突)，该槽最终 0 条有效预约 | ✅ |
| G. 审批通过 vs 同槽新预约创建 | 审批成功、创建失败(冲突)，该槽最终 1 条有效预约 | ✅ |

### 4.1 关键结论

- **场景 A 是核心验证**：真实 HTTP 50 并发同槽争抢，Venue 行锁 + Booking 当前读正确串行化，只有 1 条成功，49 条冲突，数据库无重复有效预约、无死锁；
- **场景 E 无双重审批**：APPROVE 与 REJECT 同时发出，只有先抢到锁的一方生效（本例 REJECT 先到），另一方返回 30011，审批字段/审计与最终状态一致；
- **场景 F 保守正确**：取消成功、同槽创建被拒（创建请求在取消提交前读到 PENDING 预约冲突），该槽最终 0 条。这不会产生「双重占用」，是 fail-safe 的保守行为（宁可少放一个本可放的槽，也不允许重叠）；
- **场景 G**：待审批预约在审批通过后仍正确占用原时段，同槽新创建被拒，无双重占用。

---

## 5. 性能基准结果（S4-7-2）

### 5.1 空档查询 `GET /api/venues/available`（目标 P95 ≤ 2s）

| 场景 | P50 | P95 | P99 | max | 成功 |
|---|---:|---:|---:|---:|---:|
| day+1（有结果） | 70.4ms | **88.7ms** | 110.9ms | 120.5ms | 100 |
| day+2（结果少） | 68.6ms | **91.8ms** | 102.4ms | 113.3ms | 100 |
| page_size=100 | 67.8ms | **87.3ms** | 106.1ms | 106.2ms | 100 |

**结论：P95 ≈ 88–92ms，远低于 2s 目标，达标。** 无失败请求。

### 5.2 预约提交 `POST /api/bookings`（目标 P95 ≤ 3s）

| 场景 | P50 | P95 | P99 | max | 成功 |
|---|---:|---:|---:|---:|---:|
| 合法创建（独立用户+独立场地） | 58.2ms | **77.0ms** | 91.7ms | 97.7ms | 100 |

**结论：P95 = 77ms，远低于 3s 目标，达标。** 100 次合法创建全部成功（含真实事务提交、预约编号生成、审计写入）。

### 5.3 SQL 查询计划分析（EXPLAIN ANALYZE）

空档查询的 bookings 过滤（`venue_id IN (101个) + start_at/end_at 时间窗 + status IN (3态)`）：

```
Index range scan on bookings using ix_bookings_venue_time
  over (venue_id, start_at, end_at) ... actual rows=82 loops=1
```

- 优化器正确选择了 `ix_bookings_venue_time (venue_id, start_at, end_at)` 复合索引；
- 实际扫描 82 行（该时间窗内的活跃预约），0.77ms 完成，无全表扫描、无 filesort；
- 场地/开放时间/维护/特殊规则查询均通过 IN + 主键/外键索引，无 N+1（availability.py 已做批量读取）。

### 5.4 锁等待与连接池

| 指标 | 值 |
|---|---|
| Innodb_row_lock_waits（累计） | 515 |
| Innodb_row_lock_time_avg | 56ms |
| Innodb_row_lock_time_max | 109ms |
| Innodb_row_lock_current_waits | 0（当前无等待） |
| 死锁 | 0（无死锁记录） |

- 行锁平均等待 56ms、最大 109ms，是并发争抢同场地时的正常悲观锁串行化，处于健康范围；
- 50 并发同槽场景（场景 A）总耗时 0.84s，说明 49 个等待方未造成锁等待堆积；
- 连接池默认配置（pool_size=5, max_overflow=10）在单 worker 下足够，未观察到连接池耗尽。

> 说明：`SHOW ENGINE INNODB STATUS` 需要 PROCESS 权限，当前数据库账号 `zhiyue_app` 无此权限，故锁等待数据来自 `SHOW GLOBAL STATUS` 的 Innodb_row_lock_* 指标（无需特权）。

---

## 6. 优化结论（S4-7-3）

**无需性能优化。**

- 空档查询 P95 ≈ 90ms（目标 2s），预约提交 P95 ≈ 77ms（目标 3s），均远低于阈值；
- EXPLAIN ANALYZE 确认索引选择正确（`ix_bookings_venue_time` 复合索引命中，82 行扫描）；
- 无全表扫描、无 filesort、无 N+1、无死锁、无锁等待堆积；
- 依据任务书第 19 节「只有当实际 P95 未达标，或 EXPLAIN ANALYZE 明确发现问题时才优化」的原则，本轮不引入任何索引变更或 SQL 改动。

**未触碰任何业务代码、悲观锁、当前读、事务隔离级别、审计逻辑。**

---

## 7. 完整回归（S4-7-4）

| 项 | 结果 |
|---|---|
| 后端全量测试 | **306 passed / 0 failed**（59.6s） |
| 与 S4-6 基线对比 | 306 = 306，无新增/删除测试项 |
| 本轮业务代码变更 | 无（仅新增 perf/ 独立测试脚本，不参与 pytest 收集） |

- 原有 S4-3 预约创建、S4-4 列表详情、S4-5 取消/结束、S4-6 审批、S4-2 空档查询、S3 场地管理/开放时间/维护/特殊规则等全部通过；
- 本轮未通过删除/跳过旧测试提高通过率。

---

## 8. 修改与新增文件

### 新增（本轮唯一交付代码）

| 文件 | 说明 |
|---|---|
| `backend/perf/common.py` | 真实 HTTP 测试公共工具：隔离测试用户/场地创建、httpx 登录、Barrier 并发、按 run_id 精确清理 |
| `backend/perf/test_concurrency.py` | S4-7-1 并发正确性测试（7 场景，真实 Uvicorn+MySQL） |
| `backend/perf/test_perf.py` | S4-7-2 性能基准测试（预热+采样、P50/P95/P99/max 统计） |

### 修改

| 文件 | 变更 |
|---|---|
| `.gitignore` | 新增 `backend/perf/results_*.json`（测试运行产物不入库） |

### 测试数据清理

- 所有测试数据用 `S47T_<run_id>` 前缀创建（用户 student_no / 场地 name）；
- 并发测试（60 用户 + 9 场地）、性能测试（120 用户 + 120 场地 + 120 预约）均已按 ID 精确清理；
- 测试产生的 7 条孤儿审计日志（指向已删除测试 booking）已精确清理；
- **清理后基线完全恢复**：bookings 10004 / users 4 / venues 102 / credit_accounts 4 / credit_records 0 / audit_logs 968。

---

## 9. 数据库与代码安全

- **无新增 Alembic migration**（本轮未改表结构、未加索引）；
- **未修改任何业务代码**（backend/app/** 未动）；
- **未触碰既有数据**：未 TRUNCATE、未 DROP、未重置、未删除 S42_PERF_* 场地、未改 DEV 用户、未改 backend/.env；
- **悲观锁与当前读原样保留**：Venue → User → Booking → CreditAccount 锁序、FOR UPDATE 当前读均未因性能测试而移除。

---

## 10. 未验证事项与阶段边界

- 小程序真实点击级验证（需微信开发者工具人工操作，本轮不涉及小程序改动）；
- 真机预览；
- admin-web 管理端 UI（后续阶段）；
- `SHOW ENGINE INNODB STATUS` 详细死锁分析（需 PROCESS 权限，已用 GLOBAL STATUS 替代，无死锁记录）；
- 连接池在更高并发（如 500+ 并发）下的表现（本轮实测 50 并发，锁等待健康）；
- 后续 S4-8 完整联调与验收。

---

## 11. Git 交付

本轮交付物：`backend/perf/` 三个测试脚本 + `.gitignore` 更新 + 本报告。

按项目约定，提交按实际完成者归属：本阶段（S4-7）为后端测试与性能专项，实际提交 author 为 `keikei1218 <1946657609@qq.com>`（与 S4-4 至 S4-6 后端提交 author 一致）。

| Commit | 内容 |
|---|---|
| `6edac68` | feat(backend): S4-7 并发与性能专项测试脚本（perf/common.py、test_concurrency.py、test_perf.py、.gitignore） |
| `95e796d` | docs(stage4): S4-7 并发与性能专项验收报告 |

**远程同步状态：已推送成功。** 本地 HEAD=`95e796d`，origin/main=`95e796d`，完全一致（0 ahead / 0 behind），工作区干净。
