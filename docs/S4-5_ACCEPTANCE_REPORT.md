# S4-5 验收报告：取消预约与提前结束

> 阶段：阶段四（S4）· S4-5 取消预约与提前结束
> 生成时间：2026-12-09（北京时间）
> 承接：S4-4 本人预约列表与详情（已推送 origin/main）

---

## 1. 阶段目标

让学生能够：

1. 取消本人合法预约（PENDING_APPROVAL / PENDING_CHECKIN）；
2. 对已签到预约（CHECKED_IN）提前结束；
3. 状态、信用余额、信用流水、审计记录在同一事务内保持一致；
4. 取消/提前结束后正确释放时段；
5. 并发重复操作不产生重复积分；
6. 通过真实 MySQL、自动化测试与真实 HTTP 验证。

本轮不实现签到、审批、爽约自动任务、二维码（属 S4-6 及以后）。

---

## 2. 基线与交接核验结果

### 2.1 Git 状态

| 项 | 值 |
|---|---|
| 仓库根目录 | `C:\Users\keikei\WorkBuddy\2026-12-06-16-35-36\zhiyue`（原项目，未新建副本） |
| 当前分支 | `main` |
| 本地 HEAD | `dc807c5a4760eaaae68e129d051e315b7598d39a` |
| origin/main | `dc807c5a4760eaaae68e129d051e315b7598d39a` |
| 本地与远程差异 | 0 ahead / 0 behind（完全一致） |
| S4-4 四笔提交 | `f113be5`、`45fbfea`、`cb3ff87`、`dc807c5` 均已在远程 main |

> 说明：S4-4 报告第 12 节的"推送未成功"记录已过时——上一轮结束时推送已成功完成，
> 本轮核验确认 `dc807c5` 已在 origin/main，本地与远程完全同步。

### 2.2 数据库基线

| 项 | 值 |
|---|---|
| 数据库 | MySQL（本机 3306，库 `zhiyue`） |
| Alembic | `0004_booking_special_fields`（本轮无新迁移） |
| bookings | 10004 |
| users | 4 |
| venues | 102 |
| credit_accounts | 4（每用户 score=100） |
| credit_records | 0 |

### 2.3 信用系统现状核验

- `CreditAccount`：`user_id` 一对一（unique），`score` 范围 0–100（CheckConstraint），`suspended_until` 可空；
- `CreditRecord`：只追加流水，字段 `type/change/balance_after/reason/related_booking_id/created_at`，`type` 约束为 `COMPLETE/CANCEL_LATE/NO_SHOW/APPEAL_REFUND`；
- `AuditLog`：只追加，`operator_id/action/target_type/target_id/detail`，可同事务提交；
- 无独立 CreditService——本轮在 `booking_service` 内实现最小信用变更函数 `_apply_credit_change`，与预约状态变更在同一事务内调用；
- **幂等方案**：依赖状态机本身保证——同一预约只能从合法状态转一次（第二次操作状态已变，返回 30011），无需新增唯一约束；未修改已执行的历史迁移。

### 2.4 锁顺序

S4-3 标准锁序为 `Venue → User → 冲突预约行`。本轮取消/提前结束遵守同一锁序：

`Venue → User → 目标 Booking（当前读）→ CreditAccount（当前读）`

- 先无锁 `SELECT venue_id, user_id` 定位（仅作锁序依据，不作业务判定）；
- 锁内用 `FOR UPDATE + populate_existing` 重新读取 Booking，重新校验所有者与状态，不依赖初始普通 SELECT 的旧快照；
- 与预约创建保持同序，避免死锁。

---

## 3. 实际完成内容

### 3.1 后端接口

| 接口 | 方法 | 说明 |
|---|---|---|
| `POST /api/bookings/{booking_id}/cancel` | POST | 取消本人预约（PENDING_APPROVAL / PENDING_CHECKIN 且未开始） |
| `POST /api/bookings/{booking_id}/finish` | POST | 提前结束本人预约（仅 CHECKED_IN） |

复用现有 `get_current_user`、`Booking` ORM、`CreditAccount`、`CreditRecord`、`AuditLog`、`booking_status`、`time_utils`、统一响应信封，未新建第二套 ORM / Schema / 数据表。

### 3.2 取消规则（C-08）

| 取消时点 | 积分变化 |
|---|---|
| 距开始 ≥ 30 分钟 | 0（不产生流水） |
| 距开始不足 30 分钟且未开始 | -5（记 CANCEL_LATE 流水） |
| 预约已开始 | 拒绝（30011 STATE_INVALID） |

- 恰好 30 分钟按不扣分处理；
- 积分夹取 [0, 100]，不为负；
- 0 分取消不写 CreditRecord（避免无意义流水）。

### 3.3 提前结束规则

- 仅 `CHECKED_IN` 可提前结束；
- `actual_end_at` 由服务端 `now_shanghai()` 获取，不信任客户端；
- 转 `COMPLETED`，奖励 +5 分（记 COMPLETE 流水），上限 100；
- 实际结束时间必须晚于预约开始时间，否则拒绝；
- 同一预约只奖励一次（状态机幂等）。

### 3.4 响应字段

**取消**：`{ id, status, credit_deduction }`
**提前结束**：`{ id, status, actual_end_at, credit_added }`

---

## 4. 修改与新增文件

### 后端（修改）

| 文件 | 变更 |
|---|---|
| `backend/app/api/bookings.py` | 新增 cancel / finish 两个端点 |
| `backend/app/services/booking_service.py` | 新增 `cancel_booking` / `finish_booking` 及锁/信用/审计辅助函数 |
| `backend/app/schemas/booking.py` | 新增 `BookingCancelData` / `BookingFinishData` |

### 后端（新增）

| 文件 | 说明 |
|---|---|
| `backend/tests/test_s45_cancel_finish.py` | S4-5 自动化测试（28 例） |

### 小程序（修改）

| 文件 | 变更 |
|---|---|
| `mini-program/api/index.js` | 新增 `cancelBooking` / `finishBooking` |
| `mini-program/pages/booking-detail/index.js` | 新增取消/提前结束逻辑（二次确认 + 防重复提交） |
| `mini-program/pages/booking-detail/index.wxml` | 新增操作按钮区 |
| `mini-program/pages/booking-detail/index.wxss` | 新增按钮样式 |
| `mini-program/pages/my-bookings/index.js` | 列表项增加可操作标记 |
| `mini-program/pages/my-bookings/index.wxml` | 卡片增加操作提示标签 |
| `mini-program/pages/my-bookings/index.wxss` | 卡片提示样式 |

---

## 5. 数据库变更

**无。** 本轮未新增 Alembic 迁移，数据库仍为 `0004_booking_special_fields`。完全复用现有 `credit_accounts` / `credit_records` / `audit_logs` 表，未新建平行积分表。

---

## 6. 测试结果

### 6.1 后端自动化测试

- 新增 S4-5 测试：**28 passed / 0 failed**
- 全量回归：**269 passed / 0 failed**（原 241 + 新增 28）

S4-5 覆盖用例（A 取消 15、B 提前结束 8、C 审计 2、D 并发 3、E 回归 1，去重后 28）：

**A. 取消预约**
1. 本人 PENDING_CHECKIN 取消成功 ✅
2. 本人 PENDING_APPROVAL 取消成功 ✅
3. 距开始恰好 30 分钟不扣分 ✅
4. 距开始不足 30 分钟扣 -5（含流水/余额校验） ✅
5. 预约开始后取消拒绝 ✅
6. CHECKED_IN 取消拒绝 ✅
7. COMPLETED 取消拒绝 ✅
8. REJECTED 取消拒绝 ✅
9. NO_SHOW 取消拒绝 ✅
10. 重复取消拒绝（无重复流水） ✅
11. 未登录 401 ✅
12. 他人取消 404 ✅
13. 不存在 404 ✅
14. 积分不为负（score=2 → 0） ✅
15. 取消后状态转 CANCELLED（时段释放前提） ✅

**B. 提前结束**
1. 本人 CHECKED_IN 提前结束成功（+5，含流水/余额校验） ✅
2. 积分上限 100（score=98 → 100，实际变动 +2） ✅
3. 非 CHECKED_IN 拒绝 ✅
4. 他人提前结束 404 ✅
5. 未登录 401 ✅
6. 重复提前结束拒绝（仅一条流水） ✅
7. 尚未开始（actual_end ≤ start）拒绝 ✅
8. actual_end_at 由服务端记录 ✅

**C. 审计与流水一致性**
1. 取消写入 booking_cancel 审计日志 ✅
2. 提前结束写入 booking_finish 审计日志 ✅

**D. 并发**
1. 同一预约双重取消 → [200, 400]，仅一次成功 ✅
2. 同一预约双重提前结束 → [200, 400]，仅一条流水 ✅
3. 同一用户两条预约并发取消 → 余额不丢失更新（50 → 40） ✅

**E. 回归**
1. S4-4 列表数据隔离仍正常 ✅

### 6.2 回归测试

- 原有 241 项后端测试（S4-2 空档查询 / S4-3 预约创建 / S4-4 列表详情 / 第三阶段场地管理与权限）✅ 全部通过
- 小程序 JS 静态语法检查（`node --check`）✅
- JSON 解析检查 ✅
- WXML 标签闭合检查 ✅

### 6.3 真实 HTTP 测试（Uvicorn + MySQL）

| 场景 | 结果 |
|---|---|
| 无 token 取消 | 401 / code 20001 ✅ |
| B 取消 A 的预约 | 404 / code 10004 ✅ |
| A 取消已完成预约 | 400 / 30011 ✅ |
| A 提前结束非 CHECKED_IN | 400 / 30011 ✅ |
| B 创建预约 → 取消 | 200，PENDING_CHECKIN → CANCELLED，deduction=0 ✅ |
| 重复取消 | 400 / 30011 ✅ |
| B 提前结束 CHECKED_IN | 200，CHECKED_IN → COMPLETED，credit_added=5 ✅ |
| 重复提前结束 | 400 / 30011 ✅ |

---

## 7. 用户数据隔离证据

- 取消 / 提前结束接口强制以 `user_id`（Token 解析）过滤，不接受客户端传入；
- 越权 / 不存在统一返回 404，不泄露其他用户预约存在性；
- 测试 `test_cancel_other_user_forbidden` / `test_finish_other_user_forbidden` 验证他人不可操作；
- 真实 HTTP 验证 B 无法操作 A 的预约。

---

## 8. 事务与并发一致性

- 状态变更、信用余额、信用流水、审计日志在同一事务提交，失败整体回滚；
- 采用 `SELECT ... FOR UPDATE` 当前读，避免 RR 快照读到旧值；
- 锁序与 S4-3 一致（Venue → User → Booking → CreditAccount），避免死锁；
- 幂等由状态机保证，重复操作返回 30011，不重复扣分/奖励。

---

## 9. 小程序人工验证步骤（需人工在微信开发者工具操作）

1. **导入目录**：微信开发者工具导入 `C:\Users\keikei\WorkBuddy\2026-12-06-16-35-36\zhiyue\mini-program`（appid 为 `touristappid`）。
2. **编译**：点击「编译」，确认无报错。
3. **登录**：用 `DEV2024002`（学生 B）登录（凭据见 `backend/.seed_credentials.txt`）。
4. **进入我的预约**：首页点击「我的预约」。
5. **查看可操作标记**：待审批 / 待签到卡片显示「可取消」，已签到卡片显示「可提前结束」。
6. **取消一条测试预约**：点击某条「待签到」预约进入详情 → 点击「取消预约」→ 二次确认 → 查看提示（0 分或 -5 分）→ 状态变为「已取消」，按钮消失。
7. **提前结束（需专用 CHECKED_IN 数据）**：由于签到未实现，正常流程无法产生 CHECKED_IN；如需验证，可联系后端准备专用 CHECKED_IN 测试预约后，在详情页点击「提前结束」→ 二次确认 → 查看「奖励 5 积分」提示 → 状态变为「已完成」。
8. **刷新列表**：返回列表，下拉刷新，确认对应记录状态已同步。
9. **出现错误时截图位置**：状态不允许 / 重复操作时 toast 显示业务错误文案，请截图。

真实点击由人工完成，WorkBuddy 不代点。

---

## 10. 未验证事项

- 小程序真实点击级验证（需人工）
- 真机预览 / 上传（受 `touristappid` 限制）
- 提前结束的时段释放——后端已验证状态转换，但「提前结束后 `/api/venues/available` 重新返回该时段」的端到端小程序流程需人工确认（后端逻辑由 ACTIVE_BOOKING_STATUSES 自动覆盖，无需改 availability 算法）
- admin-web 管理端验证（本轮未改动 admin-web）

---

## 11. 已知问题

- 取消 0 分不写 CreditRecord（有意的设计：避免无意义流水；扣分场景才记流水）。
- `change` 为 MySQL 保留字，测试/查询中需反引号或经 ORM 访问（已用 ORM 规避，不影响业务）。
- audit_logs 累计数为历史阶段正常沉淀，非 S4-5 残留（S4-5 测试数据已全部按 ID 精确清理）。

---

## 12. S4-6 及以后阶段边界（本轮未实现）

- 未实现签到（`POST /api/bookings/{id}/checkin`）
- 未实现二维码、NO_SHOW 自动任务
- 未实现特殊预约审批管理页面（待审批列表 / 审批通过拒绝）
- 未实现申诉、停权到期自动恢复
- 未新增 EXPIRED 状态
- 未实现完整信用分管理页面

---

## 13. Git 提交与远程同步

提交作者按实际完成者归属：

| Commit | 作者 | 说明 |
|---|---|---|
| `ce70b2b` | 唐子淇 | feat(backend): S4-5 取消预约与提前结束接口 |
| `c4267f7` | 梁润怡 | feat(mini-program): S4-5 取消与提前结束交互 |
| `7b3a410` | 唐子淇 | docs(stage4): S4-5 取消预约与提前结束验收报告 |

- 本地 HEAD：`7b3a410`
- 远程 origin/main：`dc807c5`
- 本地领先远程 3 笔提交。

**远程同步状态**：推送未成功。本机代理（`http_proxy` 指向 `127.0.0.1:62394`）对 GitHub 返回 `502 CONNECT tunnel failed`，清空代理直连则超时（`Failed to connect to github.com:443`）。与旧账号交接报告记录一致，属环境网络问题，非代码问题。

待办：待网络/代理恢复后执行 `git push origin main` 完成远程同步。代码已完整提交到本地 main，未丢失。
