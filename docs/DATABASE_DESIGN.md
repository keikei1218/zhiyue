# 智约平台 · 数据库设计说明

> 依据 `backend/app/models/*.py`（SQLAlchemy ORM 模型）与 `backend/alembic/versions/`（0001~0007 迁移）整理。
> 所有字段、类型、约束、枚举均以代码与迁移文件为准，未凭空补充字段。

## 1. 概述

- 数据库：MySQL 8.0（utf8mb4）
- ORM：SQLAlchemy 2.0（`app/core/database.py` 定义 `Base`）
- 迁移：Alembic，版本链 `0001 → 0002 → 0003 → 0004 → 0005 → 0006 → 0007`
- 环境隔离：开发 `zhiyue` / 测试 `zhiyue_test` / 生产 `zhiyue_prod`，通过 `ENV_DB_SAFETY_CHECK` + `DB_EXPECTED_NAME` 做 fail-closed 库名校验

## 2. 数据表清单（16 张业务表）

| # | 表名 | 用途 | 对应模型 |
| --- | --- | --- | --- |
| 1 | `colleges` | 学院（组织） | `College` |
| 2 | `users` | 用户（学生/管理员） | `User` |
| 3 | `user_roles` | 用户-角色关联（含场地范围） | `UserRole` |
| 4 | `venues` | 场地信息 | `Venue` |
| 5 | `venue_hours` | 场地开放时间（按星期） | `VenueHours` |
| 6 | `venue_maintenance` | 场地维护时段 | `VenueMaintenance` |
| 7 | `venue_special_rules` | 场地特殊预约条件 | `VenueSpecialRule` |
| 8 | `venue_qr_credentials` | 场地二维码签到凭证 | `VenueQrCredential` |
| 9 | `bookings` | 预约记录 | `Booking` |
| 10 | `booking_checkins` | 签到记录（与预约一对一） | `BookingCheckin` |
| 11 | `credit_accounts` | 用户信用分账户 | `CreditAccount` |
| 12 | `credit_records` | 信用分变动流水 | `CreditRecord` |
| 13 | `no_show_settlements` | 爽约结算记录 | `NoShowSettlement` |
| 14 | `appeals` | 爽约申诉记录 | `Appeal` |
| 15 | `appeal_attachments` | 申诉附件元数据 | `AppealAttachment` |
| 16 | `audit_logs` | 操作审计日志 | `AuditLog` |

> 另有 Alembic 自动维护的 `alembic_version` 表（记录当前迁移版本，1 行）。

## 3. 核心表关系 ER 图

```mermaid
erDiagram
    COLLEGES ||--o{ USERS : "college_id"
    COLLEGES ||--o{ VENUES : "college_id"
    USERS ||--o{ USER_ROLES : "user_id"
    VENUES ||--o{ USER_ROLES : "venue_id"
    VENUES ||--o{ VENUE_HOURS : "venue_id"
    VENUES ||--o{ VENUE_MAINTENANCE : "venue_id"
    VENUES ||--o{ VENUE_SPECIAL_RULES : "venue_id"
    VENUES ||--o{ VENUE_QR_CREDENTIALS : "venue_id"
    USERS ||--o{ BOOKINGS : "user_id"
    VENUES ||--o{ BOOKINGS : "venue_id"
    BOOKINGS ||--o| BOOKING_CHECKINS : "booking_id"
    USERS ||--o| CREDIT_ACCOUNTS : "user_id"
    USERS ||--o{ CREDIT_RECORDS : "user_id"
    BOOKINGS ||--o{ CREDIT_RECORDS : "related_booking_id"
    BOOKINGS ||--o| NO_SHOW_SETTLEMENTS : "booking_id"
    BOOKINGS ||--o| APPEALS : "booking_id"
    APPEALS ||--o{ APPEAL_ATTACHMENTS : "appeal_id"
    USERS ||--o{ AUDIT_LOGS : "operator_id"

    COLLEGES {
        int id PK
        varchar name
        varchar code
    }
    USERS {
        int id PK
        varchar student_no
        varchar name
        varchar password_hash
        varchar phone
        int college_id FK
        bool is_active
    }
    VENUES {
        int id PK
        varchar name
        varchar display_name
        varchar category
        varchar publication_status
        varchar source
        varchar status
        int college_id FK
    }
    BOOKINGS {
        int id PK
        varchar booking_no
        int venue_id FK
        int user_id FK
        datetime start_at
        datetime end_at
        varchar status
    }
    CREDIT_ACCOUNTS {
        int id PK
        int user_id FK
        int score
        datetime suspended_until
    }
```

## 4. 各表字段明细

### 4.1 `colleges` — 学院

| 字段 | 类型 | 可空 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| `id` | int | 否 | 自增 | 主键 |
| `name` | varchar(100) | 否 | — | 学院名称（唯一） |
| `code` | varchar(32) | 否 | — | 学院编码（唯一） |
| `created_at` | datetime | 否 | now() | 创建时间 |

索引：`name` 唯一、`code` 唯一。

### 4.2 `users` — 用户

| 字段 | 类型 | 可空 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| `id` | int | 否 | 自增 | 主键 |
| `student_no` | varchar(32) | 是 | — | 学号（学生唯一） |
| `name` | varchar(50) | 否 | — | 姓名 |
| `password_hash` | varchar(255) | 是 | — | 密码哈希（禁止明文） |
| `phone` | varchar(20) | 是 | — | 手机号（脱敏展示） |
| `college_id` | int | 是 | — | 所属学院（FK → colleges，SET NULL） |
| `is_active` | bool | 否 | true | 账号是否启用 |
| `created_at` | datetime | 否 | now() | 创建时间 |
| `updated_at` | datetime | 否 | now() | 更新时间 |

索引：`student_no` 唯一、`phone` 唯一、`college_id` 普通。

### 4.3 `user_roles` — 用户角色关联

| 字段 | 类型 | 可空 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| `id` | int | 否 | 自增 | 主键 |
| `user_id` | int | 否 | — | 用户（FK → users，CASCADE） |
| `role` | varchar(32) | 否 | — | 角色：STUDENT / VENUE_ADMIN / COLLEGE_ADMIN |
| `venue_id` | int | 是 | — | 授权场地（仅场地管理员，FK → venues，CASCADE） |
| `created_at` | datetime | 否 | now() | 创建时间 |

约束：`UNIQUE(user_id, role, venue_id)`；索引：`user_id`、`role`、`venue_id`。

### 4.4 `venues` — 场地

| 字段 | 类型 | 可空 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| `id` | int | 否 | 自增 | 主键 |
| `name` | varchar(100) | 否 | — | 场地名称（内部/历史字段） |
| `display_name` | varchar(100) | 是 | — | 用户可读名称（空回退 name） |
| `category` | varchar(32) | 是 | — | 分类（受控枚举，见 §5.1） |
| `building` | varchar(100) | 是 | — | 建筑/区域 |
| `floor` | varchar(32) | 是 | — | 楼层 |
| `room_label` | varchar(64) | 是 | — | 房间号/位置标识 |
| `location` | varchar(200) | 是 | — | 位置 |
| `equipment` | JSON | 是 | — | 已配备设备（数组） |
| `image_url` | varchar(500) | 是 | — | 场地图片 URL |
| `publication_status` | varchar(16) | 否 | DRAFT | 发布状态（见 §5.2） |
| `source` | varchar(16) | 否 | OFFICIAL | 数据来源（见 §5.3） |
| `status` | varchar(16) | 否 | ENABLED | 状态（见 §5.4） |
| `college_id` | int | 是 | — | 所属学院（FK → colleges，SET NULL） |
| `capacity` | int | 是 | — | 容量（空=未配置） |
| `description` | text | 是 | — | 描述 |
| `created_at` | datetime | 否 | now() | 创建时间 |
| `updated_at` | datetime | 否 | now() | 更新时间 |

索引：`category`、`publication_status`、`college_id`。

### 4.5 `venue_hours` — 场地开放时间

| 字段 | 类型 | 可空 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| `id` | int | 否 | 自增 | 主键 |
| `venue_id` | int | 否 | — | 场地（FK → venues，CASCADE） |
| `weekday` | int | 是 | — | 星期 0-6（0=周一，空=每天） |
| `open_time` | time | 否 | — | 开放开始时间 |
| `close_time` | time | 否 | — | 开放结束时间 |

索引：`venue_id`。

### 4.6 `venue_maintenance` — 维护时段

| 字段 | 类型 | 可空 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| `id` | int | 否 | 自增 | 主键 |
| `venue_id` | int | 否 | — | 场地（FK → venues，CASCADE） |
| `start_at` | datetime | 否 | — | 维护开始时间 |
| `end_at` | datetime | 否 | — | 维护结束时间 |
| `reason` | varchar(255) | 是 | — | 维护原因 |

索引：`venue_id`。

### 4.7 `venue_special_rules` — 特殊预约条件

| 字段 | 类型 | 可空 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| `id` | int | 否 | 自增 | 主键 |
| `venue_id` | int | 否 | — | 场地（FK → venues，CASCADE） |
| `rule_type` | varchar(32) | 否 | — | 规则类型（见 §5.5） |
| `is_enabled` | bool | 否 | true | 是否启用 |
| `config` | JSON | 否 | — | 结构化配置 |
| `created_at` | datetime | 否 | now() | 创建时间 |
| `updated_at` | datetime | 否 | now() | 更新时间 |

约束：`UNIQUE(venue_id, rule_type)`；索引：`venue_id`。

### 4.8 `venue_qr_credentials` — 二维码签到凭证

| 字段 | 类型 | 可空 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| `id` | int | 否 | 自增 | 主键 |
| `venue_id` | int | 否 | — | 绑定场地（FK → venues，CASCADE） |
| `token` | varchar(128) | 否 | — | 凭证令牌（`secrets.token_urlsafe`，唯一） |
| `mode` | varchar(16) | 否 | — | 模式：production / development（无默认值） |
| `issuance` | varchar(24) | 否 | legacy | 签发来源：seed_tool / legacy |
| `is_active` | bool | 否 | true | 是否有效（撤销即 False） |
| `expires_at` | datetime | 是 | — | 过期时间（NULL=不过期） |
| `created_at` | datetime | 否 | now() | 创建时间 |

索引：`token` 唯一、`venue_id`、`(venue_id, is_active)`、`(venue_id, mode, is_active)`。

### 4.9 `bookings` — 预约

| 字段 | 类型 | 可空 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| `id` | int | 否 | 自增 | 主键 |
| `booking_no` | varchar(32) | 否 | — | 预约编号（业务唯一） |
| `venue_id` | int | 否 | — | 场地（FK → venues，RESTRICT） |
| `user_id` | int | 否 | — | 预约人（FK → users，RESTRICT） |
| `start_at` | datetime | 否 | — | 开始时间 |
| `end_at` | datetime | 否 | — | 结束时间 |
| `status` | varchar(32) | 否 | — | 状态（见 §5.6，CHECK 约束） |
| `check_in_at` | datetime | 是 | — | 实际签到时间 |
| `actual_end_at` | datetime | 是 | — | 实际结束时间 |
| `credit_deduction` | int | 是 | — | 取消/爽约扣分 |
| `approved_by` | int | 是 | — | 审批人（FK → users，SET NULL） |
| `approved_at` | datetime | 是 | — | 审批时间 |
| `approve_comment` | varchar(255) | 是 | — | 审批意见 |
| `expected_participants` | int | 是 | — | 预计参与人数 |
| `activity_type` | varchar(32) | 是 | — | 活动类型 |
| `has_external_participants` | bool | 是 | — | 是否有校外人员 |
| `requested_equipment` | JSON | 是 | — | 申请的特殊设备数组 |
| `matched_rules` | JSON | 是 | — | 命中规则快照（服务端生成） |
| `created_at` | datetime | 否 | now() | 创建时间 |
| `updated_at` | datetime | 否 | now() | 更新时间 |

约束：`CHECK(status IN 七种状态)`；索引：`booking_no` 唯一、`venue_id`、`user_id`、`status`、`(venue_id, start_at, end_at)`、`(user_id, status)`。

### 4.10 `booking_checkins` — 签到记录

| 字段 | 类型 | 可空 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| `id` | int | 否 | 自增 | 主键 |
| `booking_id` | int | 否 | — | 预约（FK → bookings，CASCADE，唯一） |
| `qr_token` | varchar(128) | 是 | — | 二维码标识 |
| `check_in_at` | datetime | 否 | — | 签到时间 |
| `created_at` | datetime | 否 | now() | 记录创建时间 |

索引：`booking_id` 唯一。

### 4.11 `credit_accounts` — 信用分账户

| 字段 | 类型 | 可空 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| `id` | int | 否 | 自增 | 主键 |
| `user_id` | int | 否 | — | 用户（FK → users，CASCADE，唯一） |
| `score` | int | 否 | 100 | 当前信用分（0-100） |
| `suspended_until` | datetime | 是 | — | 停权到期时间（NULL=未停权） |
| `updated_at` | datetime | 否 | now() | 更新时间 |

约束：`CHECK(score >= 0 AND score <= 100)`；索引：`user_id` 唯一。

### 4.12 `credit_records` — 信用分流水

| 字段 | 类型 | 可空 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| `id` | int | 否 | 自增 | 主键 |
| `user_id` | int | 否 | — | 用户（FK → users，CASCADE） |
| `type` | varchar(32) | 否 | — | 变动类型（见 §5.7） |
| `change` | int | 否 | — | 变动分值（可正可负） |
| `balance_after` | int | 否 | — | 变动后余额 |
| `reason` | varchar(255) | 是 | — | 原因 |
| `related_booking_id` | int | 是 | — | 关联预约（FK → bookings，SET NULL） |
| `created_at` | datetime | 否 | now() | 创建时间 |

约束：`CHECK(type IN 四种类型)`；索引：`user_id`、`type`、`related_booking_id`。

### 4.13 `no_show_settlements` — 爽约结算

| 字段 | 类型 | 可空 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| `id` | int | 否 | 自增 | 主键 |
| `booking_id` | int | 否 | — | 预约（FK → bookings，CASCADE，唯一） |
| `user_id` | int | 否 | — | 用户（FK → users，CASCADE） |
| `deducted_score` | int | 否 | — | 扣分（爽约 -20） |
| `suspension_applied` | bool | 否 | false | 是否触发停权 |
| `settled_at` | datetime | 否 | now() | 结算时间 |

索引：`booking_id` 唯一（保证幂等）、`user_id`。

### 4.14 `appeals` — 申诉

| 字段 | 类型 | 可空 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| `id` | int | 否 | 自增 | 主键 |
| `booking_id` | int | 否 | — | 关联爽约预约（FK → bookings，CASCADE，唯一） |
| `user_id` | int | 否 | — | 申诉人（FK → users，CASCADE） |
| `reason` | varchar(500) | 否 | — | 申诉理由 |
| `status` | varchar(16) | 否 | PENDING | 状态：PENDING/APPROVED/REJECTED |
| `reviewed_by` | int | 是 | — | 审核人（FK → users，SET NULL） |
| `reviewed_at` | datetime | 是 | — | 审核时间 |
| `review_comment` | varchar(255) | 是 | — | 审核意见 |
| `created_at` | datetime | 否 | now() | 提交时间 |

索引：`booking_id` 唯一、`user_id`、`status`。

### 4.15 `appeal_attachments` — 申诉附件

| 字段 | 类型 | 可空 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| `id` | int | 否 | 自增 | 主键 |
| `appeal_id` | int | 否 | — | 申诉（FK → appeals，CASCADE） |
| `file_name` | varchar(255) | 否 | — | 文件名 |
| `file_key` | varchar(500) | 是 | — | 存储 key/路径 |
| `file_type` | varchar(64) | 是 | — | MIME 类型 |
| `file_size` | int | 是 | — | 文件大小（字节） |
| `created_at` | datetime | 否 | now() | 上传时间 |

索引：`appeal_id`。

### 4.16 `audit_logs` — 审计日志

| 字段 | 类型 | 可空 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| `id` | int | 否 | 自增 | 主键 |
| `operator_id` | int | 是 | — | 操作者（FK → users，SET NULL） |
| `action` | varchar(64) | 否 | — | 操作类型 |
| `target_type` | varchar(64) | 是 | — | 操作对象类型 |
| `target_id` | int | 是 | — | 操作对象 ID |
| `detail` | text | 是 | — | 操作详情（JSON 文本） |
| `ip_address` | varchar(64) | 是 | — | 来源 IP |
| `created_at` | datetime | 否 | now() | 操作时间 |

索引：`operator_id`、`action`、`created_at`。

## 5. 关键字段枚举与业务含义

### 5.1 场地分类 `category`（`app/core/venue_catalog.py`）

| 值 | 含义 |
| --- | --- |
| `STUDY_ROOM` | 自习空间 |
| `GROUP_ROOM` | 小组研讨室 |
| `ACTIVITY_ROOM` | 活动空间 |
| `CLASSROOM` | 普通教室 |
| `OTHER` | 其他/未分类 |

### 5.2 发布状态 `publication_status`

| 值 | 含义 |
| --- | --- |
| `DRAFT` | 草稿：未发布，不进学生公开列表 |
| `PUBLISHED` | 已发布：学生端可见 |
| `DISABLED` | 已下架：不进入学生公开列表 |

### 5.3 数据来源 `source`

| 值 | 含义 |
| --- | --- |
| `OFFICIAL` | 正式数据 |
| `DEMO` | 演示数据 |
| `LEGACY` | 历史测试数据（仅内部，学生端过滤） |

### 5.4 场地状态 `status`

| 值 | 含义 |
| --- | --- |
| `ENABLED` | 启用 |
| `DISABLED` | 停用（运营停用，与发布状态正交） |

### 5.5 特殊规则类型 `rule_type`（`app/core/special_rules.py`）

| 值 | config 结构 |
| --- | --- |
| `PARTICIPANTS_THRESHOLD` | `{"min_participants": int}` |
| `ACTIVITY_TYPE` | `{"activity_types": [str, ...]}` |
| `EXTERNAL_PARTICIPANTS` | `{}` |
| `SPECIAL_EQUIPMENT` | `{"equipment_types": [str, ...]}` |

### 5.6 预约状态 `status`（`app/models/booking_status.py`）

| 值 | 含义 |
| --- | --- |
| `PENDING_APPROVAL` | 待审批（命中特殊条件） |
| `PENDING_CHECKIN` | 待签到（普通预约初始态） |
| `CHECKED_IN` | 已签到 |
| `COMPLETED` | 已完成 |
| `CANCELLED` | 已取消 |
| `NO_SHOW` | 爽约 |
| `REJECTED` | 已拒绝（审批拒绝） |

### 5.7 信用变动类型 `type`（`credit_records`）

| 值 | 分值 | 含义 |
| --- | --- | --- |
| `COMPLETE` | +5 | 正常完成/提前结束 |
| `CANCEL_LATE` | -5 | 开始前 <30 分钟取消 |
| `NO_SHOW` | -20 | 爽约 |
| `APPEAL_REFUND` | 返还 | 申诉通过返还扣除分 |

### 5.8 凭证签发来源 `issuance`（`venue_qr_credentials`）

| 值 | 含义 |
| --- | --- |
| `seed_tool` | 本项目签发工具显式写入（服务端唯一信任来源） |
| `legacy` | 历史来源不明，服务端 fail-closed 一律拒绝 |

## 6. 预约状态流转

```mermaid
stateDiagram-v2
    [*] --> PENDING_APPROVAL : 命中特殊条件
    [*] --> PENDING_CHECKIN : 普通预约
    PENDING_APPROVAL --> PENDING_CHECKIN : 审批通过
    PENDING_APPROVAL --> REJECTED : 审批拒绝
    PENDING_CHECKIN --> CHECKED_IN : 扫码签到
    PENDING_CHECKIN --> NO_SHOW : 超时未签到（Worker）
    PENDING_CHECKIN --> CANCELLED : 取消
    CHECKED_IN --> COMPLETED : 正常/提前结束
    COMPLETED --> [*]
    CANCELLED --> [*]
    NO_SHOW --> [*]
    REJECTED --> [*]
```

## 7. 积分相关表关系

- `users` 与 `credit_accounts` **一对一**（`credit_accounts.user_id` 唯一），账户存当前分值 `score` 与停权到期 `suspended_until`。
- `credit_records` 是**只追加不可变流水**，每条记录 `change`（变动值）+ `balance_after`（变动后余额），并可选关联 `related_booking_id`。
- `no_show_settlements` 与 `bookings` **一对一**（`booking_id` 唯一），保证爽约只结算一次（幂等）。
- `appeals` 与 `bookings` **一对一**（`booking_id` 唯一），一次爽约一条申诉；申诉通过后走 `APPEAL_REFUND` 返还。

**积分一致性约束**：`credit_accounts.score` 必须等于该用户 `credit_records` 流水累加结果（NFR-A03「余额与流水必须一致」）。

## 8. 外键删除策略汇总

| 外键 | ondelete | 说明 |
| --- | --- | --- |
| `users.college_id` → colleges | SET NULL | 学院删除后用户保留 |
| `venues.college_id` → colleges | SET NULL | 学院删除后场地保留 |
| `user_roles.user_id` → users | CASCADE | 用户删除连带角色 |
| `user_roles.venue_id` → venues | CASCADE | 场地删除连带授权 |
| `venue_hours.venue_id` → venues | CASCADE | 场地删除连带开放时间 |
| `venue_maintenance.venue_id` → venues | CASCADE | 场地删除连带维护 |
| `venue_special_rules.venue_id` → venues | CASCADE | 场地删除连带规则 |
| `venue_qr_credentials.venue_id` → venues | CASCADE | 场地删除连带凭证 |
| `bookings.venue_id` → venues | RESTRICT | 有预约时禁止删场地 |
| `bookings.user_id` → users | RESTRICT | 有预约时禁止删用户 |
| `bookings.approved_by` → users | SET NULL | 审批人删除后置空 |
| `booking_checkins.booking_id` → bookings | CASCADE | 预约删除连带签到 |
| `credit_accounts.user_id` → users | CASCADE | 用户删除连带账户 |
| `credit_records.user_id` → users | CASCADE | 用户删除连带流水 |
| `credit_records.related_booking_id` → bookings | SET NULL | 预约删除后流水保留 |
| `no_show_settlements.booking_id` → bookings | CASCADE | 预约删除连带结算 |
| `no_show_settlements.user_id` → users | CASCADE | 用户删除连带结算 |
| `appeals.booking_id` → bookings | CASCADE | 预约删除连带申诉 |
| `appeals.user_id` → users | CASCADE | 用户删除连带申诉 |
| `appeals.reviewed_by` → users | SET NULL | 审核人删除后置空 |
| `appeal_attachments.appeal_id` → appeals | CASCADE | 申诉删除连带附件 |
| `audit_logs.operator_id` → users | SET NULL | 操作者删除后置空 |
