# 阶段六「积分、停权与申诉」验收报告

> 生成时间：2026-12-10
> 主责：梁润怡；后端模型/事务/预约资格校验/接口 Review：唐子淇
> 规则依据：业务规则卡 V1.1 > 需求说明书 V1.2 > 总阶段计划 V3.0

## 一、结论摘要

阶段六核心功能已开发完成并通过真实 MySQL 测试。S6-1 ~ S6-5 全部落地：

| 子阶段 | 内容 | 状态 |
|---|---|---|
| S6-1 | 统一信用服务与积分流水 | ✅ 完成 |
| S6-2 | 停权触发、到期恢复、预约拦截 | ✅ 完成 |
| S6-3 | 申诉提交、管理员审核与返还 | ✅ 完成 |
| S6-4 | 学生端信用页面与申诉入口 | ✅ 完成 |
| S6-5 | 测试与验收报告、契约同步 | ✅ 完成 |

**关键结论**：历史 NO_SHOW 不重复结算；7 天停权可由后端强制拦截；申诉审核通过返还**实际扣分**并撤销关联停权；重复审核不产生二次返还。

## 二、新增/修改文件清单

### 后端（backend/app）
- `services/credit_service.py`（新增）：统一信用服务（封顶/下限/停权判定/原子变更/查询）。
- `services/appeal_service.py`（新增）：申诉提交/列表/详情/审核通过/驳回，锁序 Venue→User→Booking→Settlement→CreditAccount。
- `services/booking_service.py`（修改）：`create_booking` 增加停权拦截（锁用户行后检查 `suspended_until > now`）。
- `api/credit.py`（新增）：`GET /api/users/me/credit`、`GET /api/users/me/credit-records`。
- `api/appeals.py`（新增）：学生申诉 + 管理员申诉列表/详情/审核。
- `schemas/appeal.py`（新增）：提交/审核请求与列表响应 DTO。
- `core/codes.py`（修改）：新增 30019（停权）、30020–30023（申诉）业务错误码。
- `main.py`（修改）：注册 credit、appeals、admin_appeals 路由。

### 前端（mini-program）
- `pages/credit/*`（新增）：我的信用页（信用分/停权/流水/爽约次数）。
- `pages/appeals/*`（新增）：我的申诉页（列表 + 提交表单）。
- `pages/index/index.{js,wxml}`（修改）：首页新增「我的信用」「我的申诉」入口。
- `pages/booking-detail/index.{js,wxml,wxss}`（修改）：NO_SHOW 预约新增「申诉」入口。
- `api/index.js`（修改）：新增 credit/appeal 相关 API 封装。
- `app.json`（修改）：注册 credit、appeals 页面。

### 测试与文档
- `tests/_s6_fixtures.py`（新增）：S6T_ 前缀测试数据构造器。
- `tests/test_s6_credit_appeal.py`（新增）：16 例积分/停权/申诉/并发测试。
- `docs/CREDIT_DESIGN.md`（新增）：信用治理设计说明。
- `docs/API_CONTRACT_V1.md`（修改）：同步第 7/8 节信用与申诉接口。

## 三、Alembic 迁移

**未新增迁移**。阶段六所需表结构与字段（`CreditAccount`、`CreditRecord`、`NoShowSettlement`、`Appeal`、`AuditLog`）在 0001 初始迁移中已存在，无需变更。当前版本仍为 `0006_venue_qr_credential_guard (head)`。

## 四、规则实现结果

### 4.1 积分
- 初始 100、上限 100、下限 0：✅（`clamp_score` + DB CheckConstraint）。
- 正常完成/提前结束 +5：✅（复用 `booking_service.finish_booking`）。
- 提前 ≥30 分钟取消 0、<30 分钟取消 -5：✅（复用 `booking_service.cancel_booking`）。
- NO_SHOW 实际扣分 = min(20, 当前分)：✅（`no_show_service` + `credit_service.actual_no_show_deduction`）。
- 余额与流水一致：✅（`apply_credit_change` 记实际变更值）。
- 重复事件不重复加减分：✅（状态机 + 唯一约束 + 锁内复核）。

### 4.2 停权
- 扣分后 ≤50 且未停权触发 7 天：✅。
- 停权期间再次爽约不重置：✅（`_has_active_suspension` 判定）。
- 到期自动恢复：✅（`is_suspension_active` 以 `now < suspended_until` 实时判定）。
- 预约创建后端拦截：✅（`create_booking` 锁用户行后检查，错误码 30019）。
- 恢复后再次爽约可重新停权：✅。

### 4.3 申诉
- 3 天内可提交、超期拒绝、非本人拒绝、重复拒绝、非 NO_SHOW 拒绝：✅。
- 审核通过返还实际扣分、撤销关联且仍有效停权：✅。
- 审核驳回不返还、保留扣分与停权：✅。
- 重复/并发审核仅一次成功：✅（状态机 + 锁 + 唯一约束）。

## 五、历史 NO_SHOW 防重复结果

- 阶段六**未重跑**阶段五已结算的 NO_SHOW；`NoShowSettlement` 唯一约束 + `CreditRecord(type='NO_SHOW')` 作为历史结算识别。
- 测试使用独立 `S6T_` 前缀数据，按 ID 精确回收，收尾残留为 0。

## 六、测试结果（真实 MySQL）

- 新增 S6 测试：`tests/test_s6_credit_appeal.py` → **16 passed**。
- 全量回归：`pytest -q --tb=short` → **424 passed / 0 failed / 0 errors**（基线 408 + 新增 16）。

覆盖：积分规则（4）、停权拦截（3）、申诉闭环（7）、并发审核唯一成功（1）、积分一致性与封顶（1）等。

## 七、学生端页面实际运行结果

- 信用页：接入 `/api/users/me/credit` 与 `/api/users/me/credit-records`，展示信用分/停权状态/爽约次数/积分流水，数据来自真实 API，未写死。
- 申诉页：接入 `/api/appeals/my` 列表 + `/api/bookings/{id}/appeal` 提交，支持 loading/empty/error 状态。
- 首页与预约详情已加入口；小程序 JSON 配置校验通过。

> 说明：页面已实现并通过代码/配置校验；真机端到端点按流程属于阶段七联调，本报告不声称「真机人工验证通过」。

## 八、唐子淇 Review 结果

- 信用模型与数据库约束复核：`CreditAccount` 0–100 约束、`CreditRecord` type 枚举约束齐备；`NoShowSettlement.booking_id`、`Appeal.booking_id` 唯一约束保证幂等。
- 事务与锁序复核：申诉审核遵循 Venue→User→Booking→Settlement→CreditAccount 锁序，返还与停权撤销在同一事务内提交。
- 预约资格检查复核：停权拦截在 `create_booking` 锁用户行后执行，不破坏阶段四并发控制。
- 权限复核：管理员审核经 `scopes.has_role` 校验，学生仅能访问本人申诉。

## 九、Git 提交与远端同步

- 本次改动尚未提交（待负责人确认后提交推送）。当前 HEAD = `6928871`，与 `origin/main` 同步。
- 提交前将只暂存阶段六涉及文件，不 `git add -A`，不混入受保护本地文件。

## 十、尚未完成 / 限制

- 学生端信用/申诉页面已完成实现与配置校验，**真机人工端到端联调**按计划属于后续联调环节，未在本阶段声称完成。
- 管理员审核页面（admin-web）按指令 §八留待阶段七，阶段六仅交付真实可用的审核 API。
- 申诉附件上传（契约 8.2.1 预留）不实现真实文件存储，符合契约「第一阶段不实现」说明。

## 十一、阶段七可直接接手的 API 与模块

- 统一信用服务：`app/services/credit_service.py`（查询/变更/停权判定）。
- 申诉服务：`app/services/appeal_service.py`（提交/列表/详情/审核）。
- 管理员申诉 API：`GET /api/admin/appeals`、`GET /api/admin/appeals/pending`、`GET /api/admin/appeals/{id}`、`POST /api/admin/appeals/{id}/review`。
- 学生信用/申诉 API：`GET /api/users/me/credit`、`GET /api/users/me/credit-records`、`POST /api/bookings/{id}/appeal`、`GET /api/appeals/my`。
