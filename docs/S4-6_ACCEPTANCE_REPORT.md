# S4-6 验收报告：特殊预约与审批最小闭环

> 阶段：阶段四（S4）· S4-6 特殊预约与审批
> 生成时间：2026-12-09（北京时间）
> 承接：S4-5 取消预约与提前结束（已推送 origin/main）

---

## 1. 阶段目标

让命中特殊预约规则的申请（PENDING_APPROVAL）能被管理员查询和审批：

1. 管理员查询待审批列表（按场地/学院权限范围过滤）；
2. 管理员审批通过（PENDING_APPROVAL → PENDING_CHECKIN），审批前重新复核场地可用性；
3. 管理员审批拒绝（PENDING_APPROVAL → REJECTED），释放时段；
4. 审批人、时间、意见、审计日志与状态变更同事务；
5. 学生在小程序看到审批结果状态回显。

本轮不实现签到、爽约、信用申诉、审批超时、EXPIRED 状态、完整管理后台 UI。

---

## 2. 基线与交接核验

### 2.1 Git 状态

| 项 | 值 |
|---|---|
| 仓库根目录 | `C:\Users\keikei\WorkBuddy\2026-12-06-16-35-36\zhiyue` |
| 当前分支 | `main` |
| 本地 HEAD | `28ee897f5ffcf3dff680517e206654217394199e` |
| origin/main | `28ee897f5ffcf3dff680517e206654217394199e` |
| 工作区 | 干净 |
| S4-5 四笔提交 | `ce70b2b`、`c4267f7`、`7b3a410`、`28ee897` 均已在远程 main |

S4-5 报告中"正文领先 3 笔"的记录已过时：实际 `28ee897`（补充报告）也已推送，本地与远程完全一致（0 ahead / 0 behind）。

### 2.2 数据库基线

| 项 | 值 |
|---|---|
| 数据库 | MySQL（本机 3306，库 `zhiyue`） |
| Alembic | `0004_booking_special_fields`（本轮无新迁移） |
| bookings | 10004 |
| users | 4 |
| venues | 102 |
| credit_accounts | 4 |
| credit_records | 0 |

### 2.3 审批字段核验

Booking 模型已包含全部审批字段（S4-2 迁移 0004 已建立）：
- `approved_by`（FK → users.id，审批人 ID）
- `approved_at`（审批时间）
- `approve_comment`（String(255)，审批意见）

**无需新增 Alembic migration。**

### 2.4 权限系统核验

- `UserRole`：VENUE_ADMIN 携带 `venue_id`（授权场地），COLLEGE_ADMIN 按 `users.college_id` 隐含学院范围；
- `scopes.venue_admin_scope(user)`：返回场地管理员授权场地集合；
- `scopes.college_admin_scope(user)`：返回学院管理员 college_id；
- 现有 `admin_users.py` 仅支持 COLLEGE_ADMIN，本轮新增 `admin_bookings.py` 同时支持 VENUE_ADMIN 和 COLLEGE_ADMIN。

---

## 3. 实际完成内容

### 3.1 后端接口

| 接口 | 方法 | 说明 |
|---|---|---|
| `GET /api/admin/bookings/pending` | GET | 待审批列表（PENDING_APPROVAL，按权限范围过滤，分页） |
| `POST /api/admin/bookings/{booking_id}/approve` | POST | 审批操作（APPROVE / REJECT） |

### 3.2 权限范围

- **VENUE_ADMIN**：仅可查看/审批授权场地集合内的预约；
- **COLLEGE_ADMIN**：仅可查看/审批所属学院场地内的预约；
- 学生访问审批 API 返回 403；
- 越权（非授权场地/学院）统一返回 404，不泄露存在性。

### 3.3 审批前场地可用性复核（APPROVE 专属）

审批通过时在锁内重新复核：
1. 场地仍为 ENABLED；
2. 预约时间仍在开放时间内；
3. 无维护窗口冲突；
4. 无其他有效预约冲突（排除待审批预约自身，因 CONFLICT_BOOKING_STATUSES 含 PENDING_APPROVAL）；
5. 预约未开始（已开始则保守拒绝批准）。

复核失败时不改变预约状态，不产生脏数据。

### 3.4 状态流转

| 操作 | 原状态 | 新状态 |
|---|---|---|
| APPROVE | PENDING_APPROVAL | PENDING_CHECKIN |
| REJECT | PENDING_APPROVAL | REJECTED |

其他状态执行审批一律返回 30011（STATE_INVALID）。

### 3.5 锁与事务

锁序沿用 S4-3/S4-5：`Venue → User（申请人）→ Booking → 场地配置`

- 先无锁定位 venue_id/user_id（仅作锁序依据）；
- 锁内用 FOR UPDATE 当前读重新校验状态、所有者、权限范围；
- 审批字段 + AuditLog + 状态变更同事务提交，失败整体回滚；
- 幂等：状态机保证（重复审批返回 30011）。

---

## 4. 修改与新增文件

### 后端（新增）

| 文件 | 说明 |
|---|---|
| `backend/app/api/admin_bookings.py` | 审批路由（待审批列表 + 审批操作） |
| `backend/tests/test_s46_approval.py` | S4-6 自动化测试（37 例） |

### 后端（修改）

| 文件 | 变更 |
|---|---|
| `backend/app/services/booking_service.py` | 新增 `list_pending_bookings` / `approve_booking` / `_validate_approval_conflict` / `_admin_venue_scope`；补充 `BOOKING_STATUS_REJECTED` 导入 |
| `backend/app/schemas/booking.py` | 新增 `ApproveRequest` / `ApproveData` / `PendingBookingItem` / `PendingListData` |
| `backend/app/main.py` | 注册 `admin_bookings_router` |

### 小程序

**无变更。** S4-4 已实现七种状态映射（PENDING_APPROVAL→待审批、PENDING_CHECKIN→待签到、REJECTED→已拒绝），审批字段（approved_by/approved_at/approve_comment）在详情页已有展示逻辑（仅真实返回时展示）。

---

## 5. 数据库变更

**无。** 完全复用现有 Booking 审批字段，未新建表、未新增索引、未新增 Alembic migration。

---

## 6. 测试结果

### 6.1 后端自动化测试

- 新增 S4-6 测试：**37 passed / 0 failed**
- 全量回归：**306 passed / 0 failed**（原 269 + 新增 37）

S4-6 覆盖用例：

**A. 待审批列表**（11 例）
1. 场地管理员仅看到授权场地 ✅
2. 学院管理员仅看到所属学院 ✅
3. 跨学院数据不泄露 ✅
4. 学生 403 ✅
5. 未登录 401 ✅
6. 只返回 PENDING_APPROVAL ✅
7. 分页正确 ✅
8. page_size 超范围 422 ✅
9. 场地名称和申请人关联正确 ✅
10. matched_rules 快照正确 ✅
11. 稳定排序 ✅

**B. 审批操作**（24 例）
1. 合法审批通过 ✅
2. 合法审批拒绝 ✅
3. 写入 approved_by/approved_at/approve_comment ✅
4. 审批通过写 AuditLog ✅
5. 审批拒绝写 AuditLog ✅
6-11. 六种非 PENDING_APPROVAL 状态拒绝审批 ✅
12. 不存在 404 ✅
13. 学生 403 ✅
14. 未登录 401 ✅
15. 场地管理员越权 404 ✅
16. 学院管理员越权 404 ✅
17. 场地停用拒绝批准 ✅
18. 维护窗口冲突拒绝批准 ✅
19. 非法 decision 422 ✅
20. 拒绝后时段释放 ✅
21. 重复审批 30011 ✅
22. 并发双重审批仅一次成功 ✅
23. 失败无脏数据 ✅
24. extra=forbid 阻止客户端提交审批人 ✅

**C. 回归**（2 例）
1. S4-4 列表正常 ✅
2. S4-5 取消正常 ✅

### 6.2 真实 HTTP 测试（Uvicorn + MySQL）

| 场景 | 结果 |
|---|---|
| CA 待审批列表 | 200, total=141 ✅ |
| VA 待审批列表 | 200, total=1（仅授权场地） ✅ |
| 无 Token 列表 | 401 / 20001 ✅ |
| 学生访问列表 | 403 / 20003 ✅ |
| VA 审批通过 | 200, PENDING_APPROVAL → PENDING_CHECKIN, approver=DEV场地管理员A ✅ |
| 重复审批 | 400 / 30011 ✅ |
| 学生详情状态变化 | 200, status=PENDING_CHECKIN, approved_by=4 ✅ |
| 无 Token 审批 | 401 / 20001 ✅ |

---

## 7. 用户数据隔离证据

- 审批列表按管理员权限范围过滤（VENUE_ADMIN 场地集合 / COLLEGE_ADMIN 学院）；
- 越权审批统一返回 404，不泄露其他场地/学院预约存在性；
- 测试验证场地管理员无法审批其他场地预约、学院管理员无法审批其他学院预约。

---

## 8. 小程序人工验证步骤

1. **导入目录**：微信开发者工具导入 `zhiyue\mini-program`。
2. **编译**：点击「编译」，确认无报错。
3. **登录学生账号**：用 `DEV2024001` 登录。
4. **查看待审批预约**：首页「我的预约」→ 列表中 PENDING_APPROVAL 状态显示「待审批」。
5. **查看审批结果**：管理员审批后，下拉刷新列表，状态变为「待签到」（通过）或「已拒绝」（拒绝）。
6. **详情页审批信息**：点击预约进入详情，审批通过后显示审批人、审批时间、审批意见（仅真实返回时展示）。

> 管理员审批操作通过 API 完成（curl/Postman），本轮不提供管理后台 UI。

---

## 9. 未验证事项

- 小程序真实点击级验证（需人工）
- 真机预览
- admin-web 管理端审批 UI（本轮未开发）

---

## 10. 已知问题

- 审批前复核排除了待审批预约自身（因 CONFLICT_BOOKING_STATUSES 含 PENDING_APPROVAL），确保不会因自身占位导致冲突误报。
- 审批通过时若预约已开始，采取保守拒绝策略（不允许批准已过开始时间的预约）。

---

## 11. S4-7 及以后阶段边界

- 未实现并发与性能专项测试（50 并发审批）
- 未实现签到（POST /api/bookings/{id}/checkin）
- 未实现 NO_SHOW 自动任务
- 未实现信用申诉
- 未实现审批超时
- 未新增 EXPIRED 状态
- 未开发完整管理后台审批 UI

---

## 12. Git 提交与远程同步

提交作者按实际完成者归属：

| Commit | 作者 | 说明 |
|---|---|---|
| `947784a` | 唐子淇 | feat(backend): S4-6 特殊预约审批最小闭环 |
| `6b1a611` | 唐子淇 | docs(stage4): S4-6 特殊预约审批验收报告 |

- 本地 HEAD：`6b1a611`
- 远程 origin/main：`28ee897`
- 本地领先远程 2 笔提交。

**远程同步状态**：推送未成功。本机代理对 GitHub 返回 `502 CONNECT tunnel failed`，清空代理直连则连接被重置。属环境网络问题，非代码问题。待网络/代理恢复后执行 `git push origin main`。代码已完整提交到本地 main，未丢失。
