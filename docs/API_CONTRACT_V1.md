# 智约平台 API 接口契约 V1

> 版本：V1.1（第一阶段 + 对象存储接入）
> 依据：业务规则卡确认单 V1.1、需求说明书 V1.2、项目总文档 V1.0
> 状态：已实现（含 COS 对象存储与签到照片私有存储）
> 参与：唐子淇、梁润怡

---

## 目录

1. [全局接口规范](#1-全局接口规范)
2. [登录与身份认证](#2-登录与身份认证)
3. [场地列表、详情与空闲时段查询](#3-场地列表详情与空闲时段查询)
4. [创建预约、查询预约、取消预约](#4-创建预约查询预约取消预约)
5. [预约审批](#5-预约审批)
6. [二维码签到、提前结束与签到照片](#6-二维码签到提前结束与签到照片)
7. [信用分及变动记录](#7-信用分及变动记录)
8. [爽约处理与申诉](#8-爽约处理与申诉)
9. [管理端场地、用户与预约管理](#9-管理端场地用户与预约管理)
10. [利用率统计与操作日志](#10-利用率统计与操作日志)
11. [三类角色接口权限矩阵](#11-三类角色接口权限矩阵)
12. [统一错误码与 HTTP 状态码](#12-统一错误码与-http-状态码)
13. [核心接口请求/响应示例](#13-核心接口请求响应示例)
14. [API 验收测试用例](#14-api-验收测试用例)

---

## 1. 全局接口规范

### 1.1 统一响应格式

所有接口统一返回以下信封结构（与第一批后端 `responses.py`、第二批前端请求封装一致）：

```json
{
  "code": 0,
  "message": "success",
  "data": null
}
```

| 字段 | 类型 | 说明 |
|---|---|---|
| `code` | int | 业务码，`0` 表示成功，非 0 表示失败（见 [第 12 节](#12-统一错误码与-http-状态码)） |
| `message` | string | 提示信息，成功为 `success`，失败为错误说明 |
| `data` | any \| null | 业务数据，成功时承载返回体，失败时为 `null` 或错误详情 |

**约定**：`code === 0` 视为成功；前端拦截器据此解包 `data`。HTTP 状态码与业务 `code` 并行维护，**认证/权限错误不使用 HTTP 200**（401/403 透传）。

### 1.2 认证方式

- 认证方式：**Bearer Token**（JWT）。
- 请求头：`Authorization: Bearer <token>`。
- 未登录 / token 失效：HTTP `401`，业务码 `20001`（或 `20401`/`20402`）。
- 已登录但越权 / 数据范围外：HTTP `403`，业务码 `20003`。
  - 既定例外：`PATCH /api/admin/venues/{id}/status` 在"目标场地不属于当前管理员学院"时统一返回 `404`/`10004`，用于不泄露资源存在性，详见 9.1.4。
- Token 由登录接口颁发（见 [第 2 节](#2-登录与身份认证)）。

**Token 存储与过期清理约定（前端）**：

| 端 | 存储位置 | 401 处理 | 403 处理 |
|---|---|---|---|
| 管理端（Axios） | `localStorage['zhiyue_token']` | 清除 token，跳转 `/login` | 提示"无权限"，**不**当作登录失效处理 |
| 学生端（小程序） | `globalData` / `wx.storage` | 清除本地登录态，提示重新登录 | 提示"无权限"，**不**清除登录态 |

- 401 与 403 语义严格区分：**401 表示未登录或登录态失效**，应清除本地 token 并引导重新登录；**403 表示已登录但无权限**，仅提示，不得当作登录失效清除 token。
- 前端在每次请求后依据 HTTP 状态码（`401`/`403`）与业务码（`20001`/`20003`）共同判断，不得仅凭业务码误判。

### 1.3 分页规范

列表类接口统一使用以下查询参数与响应结构：

**请求参数**：

| 参数 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `page` | int | 1 | 页码，从 1 开始 |
| `page_size` | int | 20 | 每页条数，范围 1–100 |

**响应结构**：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "items": [],
    "total": 0,
    "page": 1,
    "page_size": 20
  }
}
```

### 1.4 时间格式与时区

- 所有时间字段统一使用 **ISO 8601** 格式：`YYYY-MM-DDTHH:mm:ss`（如 `2026-11-22T15:00:00`）。
- 时区：**东八区（Asia/Shanghai）**，服务端统一存储与返回北京时间。
- 预约时段的 `start_at` / `end_at` 均须落在 **30 分钟刻度**（分钟为 `00` 或 `30`）。
- 时长判定一律以**服务端时间**为准，客户端不得自行修改时间绕过校验。

### 1.5 参数校验规范

- 入参校验由**后端 Pydantic 完成**，校验失败返回 HTTP `422`，业务码 `10002`。
- **前端不得代替后端进行最终业务校验**：前端仅做交互层面的预校验与友好提示，所有业务规则（预约时长、冲突、窗口、积分、权限）以后端判定为最终结果。

### 1.6 数值与标识约定

- 场地、用户、预约等实体使用自增整数 `id` 作为主键对外暴露。
- 预约编号（booking_no）为服务端生成的业务唯一编号，用于用户侧展示与查询。
- 金额、积分均为整数；积分范围 **0–100**。

---

## 2. 登录与身份认证

### 2.1 登录

```
POST /api/auth/login
```

**请求**：

```json
{
  "username": "2024030202111",
  "password": "******"
}
```

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `username` | string | 是 | 学号（学生）或管理员账号 |
| `password` | string | 是 | 密码 |

**响应（成功）**：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "token": "<jwt>",
    "expires_in": 3600,
    "user": {
      "id": 1,
      "student_no": "2024030202111",
      "name": "唐子淇",
      "role": "STUDENT"
    }
  }
}
```

**字段说明**：

| 字段 | 类型 | 说明 |
|---|---|---|
| `token` | string | JWT 令牌，后续请求放入 `Authorization: Bearer <token>` |
| `expires_in` | int | 令牌有效期，**单位为秒** |
| `user` | object | 当前登录用户信息 |

**有效期单位与换算关系**：

- `expires_in` 统一使用**秒**。
- 后端配置 `access_token_expire_minutes = 60`（分钟）时，响应 `expires_in = 60 × 60 = 3600`（秒）。
- 换算公式：`expires_in(秒) = access_token_expire_minutes(分钟) × 60`。前后端以秒为对外统一单位。

**响应（登录失败——账号或密码错误）**：

```json
{
  "code": 30012,
  "message": "账号或密码错误",
  "data": null
}
```

- HTTP 状态码：`401`（表示认证失败）。
- 业务码：`30012`（`AUTH_CREDENTIALS_INVALID`，账号或密码错误）。
- **注意区分**：HTTP `401` 是传输层状态码，业务码 `30012` 是业务错误标识，二者并行、不互相替代。登录态失效（token 问题）用 `20001/20401/20402`，账号密码错误用 `30012`。

**角色枚举**：`STUDENT`（学生）、`VENUE_ADMIN`（场地管理员）、`COLLEGE_ADMIN`（学院管理员）。

### 2.2 当前用户信息

```
GET /api/users/me
```

**响应**：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "id": 1,
    "student_no": "2024030202111",
    "name": "唐子淇",
    "role": "STUDENT",
    "credit_score": 100,
    "suspended_until": null
  }
}
```

> `suspended_until`：停权到期时间，`null` 表示未停权。停权状态影响预约权限（见 C-07）。

---

## 3. 场地列表、详情与空闲时段查询

### 3.1 场地列表

```
GET /api/venues?page=1&page_size=20
```

**响应**：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "items": [
      {
        "id": 1,
        "name": "研讨室A",
        "location": "图书馆3层",
        "status": "ENABLED",
        "college_id": 1,
        "college_name": "计算机学院",
        "capacity": 12,
        "description": "可容纳12人研讨",
        "created_at": "2026-11-20T10:00:00",
        "updated_at": "2026-11-20T10:00:00",
        "weekly_hours": [
          {"weekday": 0, "open_time": "08:00", "close_time": "12:00"},
          {"weekday": 0, "open_time": "14:00", "close_time": "22:00"}
        ]
      }
    ],
    "total": 1,
    "page": 1,
    "page_size": 20
  }
}
```

**场地状态枚举**：`ENABLED`（启用）、`DISABLED`（停用）。

**说明（S3-7 契约修订，与 S3-3 起的实际实现对齐）**：
- 开放时间自 S3-3 起以 `weekly_hours` 数组返回，**旧版单值 `open_time` / `close_time` 字段已废弃**，不再返回。
- `weekly_hours` 为空数组表示该场地未配置开放时间；多时段、按星期配置均在此数组中完整返回（`weekday` 为 `0`–`6`，`null` 表示每天通用）。
- 列表按 `id` 升序返回，默认包含 `DISABLED` 场地（停用状态由 `status` 字段体现）；阶段四创建预约时须校验场地状态。
- `capacity` 为可空字段，`null` 表示未配置容量；`college_id` / `college_name` 为 S3-2 增加的归属信息。


### 3.2 场地详情

```
GET /api/venues/{venue_id}
```

**响应**：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "id": 1,
    "name": "研讨室A",
    "location": "图书馆3层",
    "status": "ENABLED",
    "college_id": 1,
    "college_name": "计算机学院",
    "capacity": 12,
    "description": "可容纳12人研讨",
    "created_at": "2026-11-20T10:00:00",
    "updated_at": "2026-11-20T10:00:00",
    "weekly_hours": [
      {"weekday": 0, "open_time": "08:00", "close_time": "12:00"},
      {"weekday": 1, "open_time": "08:00", "close_time": "22:00"}
    ]
  }
}
```

**说明（S3-7 契约修订）**：详情返回结构与管理端列表 item 完全一致（含 `weekly_hours`），旧版 `open_time` / `close_time` 单值字段不再返回；场地不存在返回 HTTP `404` + 业务码 `10004`。


### 3.3 空闲时段查询

```
GET /api/venues/{venue_id}/availability?date=2026-11-22
```

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `date` | string | 是 | 查询日期 `YYYY-MM-DD` |

**响应**：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "venue_id": 1,
    "date": "2026-11-22",
    "slots": [
      {
        "start_at": "2026-11-22T08:00:00",
        "end_at": "2026-11-22T08:30:00",
        "available": true
      }
    ]
  }
}
```

> 空闲时段计算需排除：已占用时段、维护窗口、场地停用时段；并遵守 30 分钟粒度与 72 小时提前预约窗口。

---

## 4. 创建预约、查询预约、取消预约

### 4.1 创建预约

```
POST /api/bookings
```

**请求**：

```json
{
  "venue_id": 1,
  "start_at": "2026-11-22T14:00:00",
  "end_at": "2026-11-22T15:00:00"
}
```

**响应（成功）**：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "id": 1001,
    "booking_no": "B20261122001",
    "venue_id": 1,
    "start_at": "2026-11-22T14:00:00",
    "end_at": "2026-11-22T15:00:00",
    "status": "PENDING_CHECKIN"
  }
}
```

**创建时服务端校验的业务规则（C-01~C-12）**：

| 规则 | 说明 | 失败错误码 |
|---|---|---|
| C-01 | 粒度 30 分钟、最短 30 分钟 | `TIME_GRANULARITY_INVALID` / `DURATION_TOO_SHORT` |
| C-02 | 单次最长 120 分钟 | `DURATION_EXCEEDED` |
| C-03 | 同场地时段冲突 | `SLOT_CONFLICT` |
| C-04 | 相邻时段允许紧邻 | —（不报错） |
| C-05 | 72 小时提前预约窗口、不得早于当前 | `WINDOW_EXCEEDED` / `TIME_IN_PAST` |
| C-09 | 维护窗口 / 场地停用 | `VENUE_UNAVAILABLE` |
| C-10 | 禁止跨天 | `CROSS_DAY_NOT_ALLOWED` |
| C-11 | 时间合法性 | `TIME_INVALID` |
| C-12 | 同时有效预约 ≤ 2 条 | `ACTIVE_BOOKING_LIMIT` |

> 若命中特殊预约判定条件（见 TC-26），状态进入 `PENDING_APPROVAL`，否则进入 `PENDING_CHECKIN`。

### 4.2 查询预约

```
GET /api/bookings?status=PENDING_CHECKIN&page=1&page_size=20
GET /api/bookings/{booking_id}
```

**列表响应**：分页结构，`items` 为预约对象数组。

**预约详情对象完整字段清单**（列表项与详情项共用同一对象结构，字段不凭空新增、与数据模型一致）：

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | int | 预约主键 |
| `booking_no` | string | 预约编号（业务唯一） |
| `venue_id` | int | 场地 ID |
| `venue_name` | string | 场地名称（冗余展示字段） |
| `user_id` | int | 预约人用户 ID（仅本人或授权管理员可见） |
| `start_at` | string | 预约开始时间（ISO 8601） |
| `end_at` | string | 预约结束时间（ISO 8601） |
| `status` | string | 预约状态（七种枚举之一） |
| `check_in_at` | string \| null | 实际签到时间，未签到为 `null` |
| `actual_end_at` | string \| null | 实际结束时间，未结束为 `null` |
| `credit_deduction` | int \| null | 本次取消/爽约扣分，无扣分为 `null` 或 `0` |
| `created_at` | string | 创建时间 |

**详情响应示例**：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "id": 1001,
    "booking_no": "B20261122001",
    "venue_id": 1,
    "venue_name": "研讨室A",
    "user_id": 1,
    "start_at": "2026-11-22T14:00:00",
    "end_at": "2026-11-22T15:00:00",
    "status": "CHECKED_IN",
    "check_in_at": "2026-11-22T14:05:00",
    "actual_end_at": null,
    "credit_deduction": null,
    "created_at": "2026-11-21T10:00:00"
  }
}
```

> 学生仅能查询本人预约详情；`user_id` 对他人不暴露（权限见 [第 11 节](#11-三类角色接口权限矩阵)）。字段均对应数据模型的预约表，不新增数据库字段。

### 4.3 取消预约

```
POST /api/bookings/{booking_id}/cancel
```

**响应（成功）**：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "id": 1001,
    "status": "CANCELLED",
    "credit_deduction": 0
  }
}
```

**取消扣分规则（C-08）**：

| 取消时点 | 扣分 |
|---|---|
| `cancel_time ≤ start_at − 30 分钟` | 0 |
| `start_at − 30 分钟 < cancel_time < start_at` | 5 |
| 预约开始后 | 不允许普通取消（返回错误） |

---

## 5. 预约审批

> 仅对命中特殊预约判定条件、进入 `PENDING_APPROVAL` 状态的预约执行审批。

### 5.1 待审批列表

```
GET /api/admin/bookings/pending?page=1&page_size=20
```

### 5.2 审批操作

```
POST /api/admin/bookings/{booking_id}/approve
```

**请求**：

```json
{
  "decision": "APPROVE",
  "comment": "同意预约"
}
```

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `decision` | string | 是 | `APPROVE`（通过）/ `REJECT`（拒绝） |
| `comment` | string | 否 | 审批意见 |

**响应（通过）**：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "id": 1001,
    "status": "PENDING_CHECKIN",
    "approver_id": 10,
    "approver_name": "管理员",
    "approved_at": "2026-11-22T10:00:00",
    "comment": "同意预约"
  }
}
```

> 审批通过后状态 `PENDING_APPROVAL → PENDING_CHECKIN`；拒绝后状态 `PENDING_APPROVAL → REJECTED`。需记录审批人、时间、意见（TC-26）。

---

## 6. 二维码签到、提前结束与签到照片

### 6.1 扫码签到

```
POST /api/bookings/{booking_id}/checkin
```

**请求**：

```json
{
  "venue_id": 1,
  "qr_token": "<扫码得到的场地标识>"
}
```

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `venue_id` | int | 是 | 预约对应的场地 ID |
| `qr_token` | string | 是 | 扫码得到的场地标识（二维码内嵌的场地唯一标识） |

**响应（成功）**：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "id": 1001,
    "status": "CHECKED_IN",
    "check_in_at": "2026-11-22T14:05:00"
  }
}
```

**二维码校验规则**：

- `qr_token` 解析出的场地 ID 必须与请求中的 `venue_id`、以及该预约的 `venue_id` **三者一致**。
- 不一致时**拒绝签到**，返回业务码 `30013`（`QR_VENUE_MISMATCH`，二维码场地不匹配），HTTP `400`。

**签到时间窗口**：

- 签到窗口为**预约开始前 10 分钟至预约开始后 20 分钟**（含两端边界）。
- 提前签到（早于 `start_at − 10 分钟`）：拒绝，返回业务码 `30014`（`CHECKIN_TOO_EARLY`），HTTP `400`。
- 超过允许时间（晚于 `start_at + 20 分钟`）：预约已按 C-06 判定为爽约，返回业务码 `30015`（`CHECKIN_TOO_LATE`），HTTP `400`。
- 非 `PENDING_CHECKIN` 状态签到：返回 `30011`（`STATE_INVALID`），HTTP `400`（TC-20）。

> 签到窗口边界值（开始前 10 分钟、开始后 20 分钟）均计入有效窗口；以服务端时间为准。

### 6.2 提前结束

```
POST /api/bookings/{booking_id}/finish
```

**响应（成功）**：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "id": 1001,
    "status": "COMPLETED",
    "actual_end_at": "2026-11-22T14:40:00",
    "credit_added": 5
  }
}
```

> 仅 `CHECKED_IN` 状态可提前结束；按正常完成处理 +5 分，释放剩余时间。

### 6.3 签到照片上传与读取（对象存储，私有）

```
POST /api/bookings/{booking_id}/checkin/photo
```

**认证**：学生本人（Bearer Token）。

**说明**：仅预约人本人、且预约处于 `CHECKED_IN` 状态时可上传签到照片。照片经后端白名单校验（jpg/png/gif/webp，≤5MB）后上传至对象存储（COS 私有桶），数据库仅保存对象 key，不保存图片二进制。上传不改变签到状态与签到时间，不伪造签到记录。

**请求**：`multipart/form-data`，字段 `file`（图片文件）。

**响应（成功）**：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "booking_id": 1001,
    "photo_key": "uploads/20261213/xxxx.jpg",
    "url": "https://zhiyue-prod-xxx.cos.ap-guangzhou.myqcloud.com/uploads/20261213/xxxx.jpg?q-sign-algorithm=..."
  }
}
```

```
GET /api/bookings/{booking_id}/checkin/photo
```

**认证**：学生本人（Bearer Token）。

**说明**：仅预约人本人可读取本人签到照片；越权 / 不存在统一返回 `404`（不泄露存在性）。返回短时签名 URL（`expires=3600`），私有对象凭签名访问。

**响应（成功）**：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "booking_id": 1001,
    "photo_key": "uploads/20261213/xxxx.jpg",
    "url": "https://zhiyue-prod-xxx.cos.ap-guangzhou.myqcloud.com/uploads/20261213/xxxx.jpg?q-sign-algorithm=..."
  }
}
```

> 错误码：非学生上传/读取返回 `403`（`FORBIDDEN`）；未签到预约上传返回 `400`；无照片读取返回 `404`。

---

## 7. 信用分及变动记录

### 7.1 查询本人信用概览

```
GET /api/users/me/credit
```

**认证**：学生本人（Bearer Token）。

**响应**：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "credit_score": 100,
    "suspended": false,
    "suspended_until": null,
    "no_show_count": 0
  }
}
```

> `suspended` 为服务端按 `now < suspended_until` 实时判定的停权状态；到期即 `false`，`suspended_until` 为 `null`。

### 7.2 信用分变动记录

```
GET /api/users/me/credit-records?page=1&page_size=20
```

**响应**：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "items": [
      {
        "id": 5001,
        "type": "NO_SHOW",
        "change": -20,
        "balance_after": 80,
        "reason": "爽约扣分",
        "related_booking_id": 1002,
        "created_at": "2026-11-22T15:30:00"
      }
    ],
    "total": 1,
    "page": 1,
    "page_size": 20
  }
}
```

**变动类型枚举**：`COMPLETE`（+5）、`CANCEL_LATE`（-5）、`NO_SHOW`（-20）、`APPEAL_REFUND`（申诉返还）。

**积分规则（业务规则卡第 6 项 + 补充说明 5、6）**：

| 事件 | 积分变动 |
|---|---|
| 初始积分 | 100 |
| 正常完成 / 提前结束 | +5 |
| 开始前 ≥30 分钟取消 | 0 |
| 开始前 <30 分钟取消 | -5 |
| 爽约 | -20（`max(0, 原分−20)`） |

> 积分范围 0–100；余额与流水必须一致（NFR-A03）。

---

## 8. 爽约处理与申诉

### 8.1 爽约名单（管理端）

```
GET /api/admin/no-shows?page=1&page_size=20
```

**响应**：分页结构，`items` 为爽约记录（含用户、预约、扣分、停权状态）。

### 8.2 提交申诉

```
POST /api/bookings/{booking_id}/appeal
```

**认证**：学生本人（Bearer Token）。

**请求**：

```json
{
  "reason": "因故未能及时签到"
}
```

**响应**：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "id": 8001,
    "booking_id": 1002,
    "booking_no": "B20261122100102",
    "user_id": 101,
    "reason": "因故未能及时签到",
    "status": "PENDING",
    "no_show_deducted": 20,
    "no_show_at": "2026-11-22T15:30:00",
    "reviewed_by": null,
    "reviewed_at": null,
    "review_comment": null,
    "refunded_score": 0,
    "created_at": "2026-11-22T16:00:00"
  }
}
```

> 申诉须在爽约结算后 3 天内提交（TC-25）；每条爽约仅一次申诉；仅本人可提交。

### 8.2-1 查询本人申诉列表

```
GET /api/appeals/my?page=1&page_size=20
```

**认证**：学生本人。

**响应**：分页结构，`items` 为本人申诉记录（字段同 8.2 响应 data）。

### 8.2-2 查询本人申诉详情

```
GET /api/appeals/my/{appeal_id}
```

**认证**：学生本人（越权统一 404）。

### 8.2.1 附件上传（预留，未实现）

### 8.2.1 附件上传

```
POST /api/uploads
```

> **实现状态说明**：已接入腾讯云 COS 对象存储（S3 兼容），生产环境使用私有桶 + 签名 URL 访问；数据库仅保存对象 key，不保存文件二进制。

**请求**（`multipart/form-data`）：

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `file` | file | 是 | 上传文件 |

**文件类型限制**：仅允许图片（`jpg`/`png`/`jpeg`）与文档（`pdf`），单文件 ≤ 5MB。

**响应（成功）**：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "file_id": "f_123456",
    "url": "https://cdn.example.com/uploads/f_123456.jpg",
    "size": 204800,
    "content_type": "image/jpeg"
  }
}
```

**访问权限**：

- 申诉附件仅**本人**及**授权管理人员**（本场地管理员、学院管理员）可访问，其他用户返回 403。
- 上传后的 `file_id` 用于在申诉接口 `attachments` 中引用。

### 8.3 审核申诉（管理端）

```
POST /api/admin/appeals/{appeal_id}/review
```

**认证**：管理员（VENUE_ADMIN / COLLEGE_ADMIN）。

**请求**：

```json
{
  "decision": "APPROVE",
  "comment": "情况属实，予以返还"
}
```

`decision` 取值：`APPROVE`（通过）/ `REJECT`（驳回）。

**响应（通过）**：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "id": 8001,
    "booking_id": 1002,
    "status": "APPROVED",
    "refunded_score": 20,
    "reviewed_at": "2026-11-23T10:00:00",
    "review_comment": "情况属实，予以返还"
  }
}
```

**申诉状态枚举**：`PENDING`（待审核）、`APPROVED`（通过）、`REJECTED`（驳回）。

> 申诉通过：返还本次**实际扣除**积分（非固定 20），并撤销该爽约关联且仍有效的停权；驳回保留原扣分与停权；重复审核返回业务错误，不产生二次返还（TC-25）。

### 8.3-1 管理员申诉列表

```
GET /api/admin/appeals?status=PENDING&page=1&page_size=20
```

`status` 可选（PENDING/APPROVED/REJECTED），不传返回全部。

```
GET /api/admin/appeals/pending?page=1&page_size=20
```

仅待审核申诉。

### 8.3-2 管理员申诉详情

```
GET /api/admin/appeals/{appeal_id}
```

---

## 9. 管理端场地、用户与预约管理

### 9.1 场地管理

| 接口 | 方法 | 说明 | 权限 |
|---|---|---|---|
| 场地列表 | `GET /api/admin/venues` | 管理端场地列表（按角色数据范围过滤，`items` 含 `weekly_hours`；支持 `page`/`page_size`/`keyword`/`status`） | VENUE_ADMIN（本场地）/ COLLEGE_ADMIN |
| 新增场地 | `POST /api/admin/venues` | 新增场地 | COLLEGE_ADMIN |
| 编辑场地 | `PUT /api/admin/venues/{id}` | 编辑场地信息 | COLLEGE_ADMIN / VENUE_ADMIN（本场地） |
| 停用/启用场地 | `PATCH /api/admin/venues/{id}/status` | 切换场地状态 | COLLEGE_ADMIN |
| 设置维护窗口 | `POST /api/admin/venues/{id}/maintenance` | 设置维护时段 | VENUE_ADMIN（本场地）/ COLLEGE_ADMIN |
| 查询维护窗口 | `GET /api/admin/venues/{id}/maintenance` | 查询场地维护窗口记录（S3-4 补充） | VENUE_ADMIN（本场地）/ COLLEGE_ADMIN |
| 查询开放时间 | `GET /api/admin/venues/{id}/hours` | 查询场地周期开放时间（S3-3 补充） | VENUE_ADMIN（本场地）/ COLLEGE_ADMIN |
| 替换开放时间 | `PUT /api/admin/venues/{id}/hours` | 整体替换场地周期开放时间（S3-3 补充） | VENUE_ADMIN（本场地）/ COLLEGE_ADMIN |
| 查询特殊预约条件 | `GET /api/admin/venues/{id}/special-rules` | 查询场地特殊预约条件（S3-5 补充） | COLLEGE_ADMIN |
| 替换特殊预约条件 | `PUT /api/admin/venues/{id}/special-rules` | 整体替换场地特殊预约条件（S3-5 补充） | COLLEGE_ADMIN |

#### 9.1.1 周期开放时间（S3-3 补充）

开放时间按星期配置，字段为 `weekday`（`0`=周一 … `6`=周日，`null`=每天通用）、`open_time`/`close_time`（`HH:MM`，24 小时制）。

**查询开放时间** `GET /api/admin/venues/{id}/hours` 响应：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "venue_id": 1,
    "hours": [
      {"weekday": 0, "open_time": "08:00", "close_time": "12:00"},
      {"weekday": 0, "open_time": "14:00", "close_time": "22:00"},
      {"weekday": 1, "open_time": "08:00", "close_time": "22:00"}
    ]
  }
}
```

**整体替换开放时间** `PUT /api/admin/venues/{id}/hours` 请求与响应（`hours` 为空数组表示清空）：

```json
{
  "hours": [
    {"weekday": 0, "open_time": "08:00", "close_time": "12:00"},
    {"weekday": 0, "open_time": "14:00", "close_time": "22:00"}
  ]
}
```

规则（S3-1 已确认）：
- 同一星期允许多个开放区间，区间不得重叠，允许首尾紧邻；完全重复的时段拒绝。
- `open_time` 必须早于 `close_time`，本阶段不支持跨午夜时段。
- `weekday=null`（每天通用）与具体星期配置不能混用。
- 采用整体替换，同一事务内删除旧记录、写入新记录，任一失败整体回滚。
- 公开接口 `GET /api/venues`、`GET /api/venues/{id}` 增加 `weekly_hours` 数组字段，供阶段四空档查询读取真实开放时段。
- 管理端列表 `GET /api/admin/venues` 的 `items[]` 同样携带 `weekly_hours` 数组字段（S3-6 补充），每个 item 结构与公开列表一致；后端对当前页通过权限与数据范围过滤后的场地做一次批量查询，未配置开放时间的场地返回空数组，不改变分页、筛选、排序语义。

#### 9.1.2 维护窗口（S3-4 补充）

维护窗口字段：`venue_id`、`start_at`、`end_at`、`reason`（可选，≤255）。时间格式 ISO 8601（Asia/Shanghai），`start_at` 必须早于 `end_at`。

**创建维护窗口** `POST /api/admin/venues/{id}/maintenance` 请求：

```json
{
  "start_at": "2026-12-09T14:00:00+08:00",
  "end_at": "2026-12-09T16:00:00+08:00",
  "reason": "设备检修"
}
```

响应（方案 B：正常保存维护窗口，并返回受影响的活跃预约；不自动取消/迁移/修改预约、不扣分）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "maintenance": {
      "id": 1,
      "venue_id": 1,
      "start_at": "2026-12-09T14:00:00",
      "end_at": "2026-12-09T16:00:00",
      "reason": "设备检修"
    },
    "affected_count": 2,
    "affected_bookings": [
      {
        "booking_id": 1001,
        "booking_no": "B202612090001",
        "user_name": "张三",
        "start_at": "2026-12-09T14:30:00",
        "end_at": "2026-12-09T15:30:00",
        "status": "PENDING_CHECKIN"
      }
    ]
  }
}
```

**时间格式说明（S3-7 契约修订）**：请求可携带时区偏移（如 `+08:00`），服务端按其表示的东八区时间入库；**响应统一按 1.4 约定返回不带时区偏移的北京时间** `YYYY-MM-DDTHH:mm:ss`。

冲突判断规则（S3-1 已确认）：
- 时间区间重叠判断：`booking.start_at < 维护 end_at AND booking.end_at > 维护 start_at`（半开区间，首尾紧邻不算重叠）。
- 仅统计仍可能受影响的活跃预约状态：`PENDING_APPROVAL`、`PENDING_CHECKIN`、`CHECKED_IN`；已完成/已取消/爽约/已拒绝的预约不受未来维护窗口影响。
- 维护窗口创建不自动取消、迁移、删除预约，不自动扣除信用分，交由管理员按后续规则处理。

#### 9.1.3 特殊预约条件（S3-5 补充）

特殊预约条件按场地独立配置，由**学院管理员**设置和修改（场地管理员、学生不可操作）。四种规则类型（`rule_type`）：

| rule_type | 说明 | config 结构 |
|---|---|---|
| `PARTICIPANTS_THRESHOLD` | 预约人数达到阈值 | `{"min_participants": 30}`（正整数，非空时 > 0） |
| `ACTIVITY_TYPE` | 特定活动用途 | `{"activity_types": ["ACADEMIC_LECTURE", "COMPETITION"]}` |
| `EXTERNAL_PARTICIPANTS` | 涉及校外人员 | `{}` |
| `SPECIAL_EQUIPMENT` | 特殊设备或场地布置 | `{"equipment_types": ["PROFESSIONAL_AUDIO"]}` |

活动类型枚举：`ACADEMIC_LECTURE`（学术讲座）、`COMPETITION`（竞赛活动）、`COLLEGE_OFFICIAL_EVENT`（学院正式活动）、`CLUB_LARGE_EVENT`（社团大型活动）。
设备/布置枚举：`PROFESSIONAL_AUDIO`（专业音响）、`MULTIPLE_WIRELESS_MICROPHONES`（多套无线麦克风）、`SPECIAL_SEATING_LAYOUT`（特殊桌椅布置）、`EXTRA_EQUIPMENT`（额外设备借用）。

**查询特殊预约条件** `GET /api/admin/venues/{id}/special-rules` 响应：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "venue_id": 1,
    "rules": [
      {"rule_type": "PARTICIPANTS_THRESHOLD", "is_enabled": true, "config": {"min_participants": 30}},
      {"rule_type": "ACTIVITY_TYPE", "is_enabled": true, "config": {"activity_types": ["COMPETITION"]}}
    ]
  }
}
```

**整体替换特殊预约条件** `PUT /api/admin/venues/{id}/special-rules` 请求（`rules` 为空数组表示清空全部规则）：

```json
{
  "rules": [
    {"rule_type": "PARTICIPANTS_THRESHOLD", "is_enabled": true, "config": {"min_participants": 30}},
    {"rule_type": "EXTERNAL_PARTICIPANTS", "is_enabled": true, "config": {}}
  ]
}
```

规则（S3-5 已确认）：
- 一个场地可配置多项特殊条件；同一 `rule_type` 最多出现一次（唯一约束 `venue_id + rule_type`）。
- 任意一项条件命中即属于特殊预约，进入 `PENDING_APPROVAL`；多条件命中时记录全部命中原因。
- 规则独立启用/关闭；未配置特殊条件的场地，行为与普通预约一致。
- 采用整体替换，同一事务内删除旧记录、写入新记录并写审计，任一失败整体回滚。
- 规则修改仅影响修改后新提交的预约，不批量修改已有及待审批预约。
- 特殊预约是进入人工审批的条件，不代表自动获得预约资格；基础预约业务校验（C-01~C-12）在阶段四统一执行。

为阶段四预约判定预留的预约属性（本阶段不实现预约创建与审批）：`expected_participants`（预计人数）、`activity_type`（活动类型）、`has_external_participants`（是否含校外人员）、`requested_equipment`（申请的特殊设备/布置）。判定采用 OR 逻辑，服务端读取场地规则匹配，判定结果结构为 `requires_approval` + `matched_rules`。

#### 9.1.4 场地 CRUD 与状态接口（S3-7 契约补充）

**管理端场地列表** `GET /api/admin/venues`

查询参数：

| 参数 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `page` | int | 1 | 页码，从 1 开始 |
| `page_size` | int | 20 | 每页条数，1–100 |
| `keyword` | string | 无 | 按场地名称模糊搜索 |
| `status` | string | 无 | 按状态筛选：`ENABLED` / `DISABLED` |

响应为统一分页结构（见 1.3），`items[]` 每项与 3.1 公开列表 item 结构一致（含 `weekly_hours`）。
数据范围由后端强制：`COLLEGE_ADMIN` 仅本学院场地，`VENUE_ADMIN` 仅已授权场地；无管理角色返回 `403`。

**新增场地** `POST /api/admin/venues`（仅 `COLLEGE_ADMIN`）

```json
{
  "name": "研讨室A",
  "location": "图书馆3层",
  "capacity": 12,
  "description": "可容纳12人研讨"
}
```

- `name` 必填（≤100，去空格后不得为空）；`location` ≤200；`capacity` 可空，非空时须 > 0；`description` 可空。
- **归属学院由后端根据当前登录管理员的学院上下文确定，请求体不接受 `college_id`**；客户端传入会被忽略，不参与归属判定。
- 新建场地初始状态为 `ENABLED`。响应为单个场地对象（同 3.1 item 结构，含空的 `weekly_hours`）。
- 校验失败返回 `422` + `10002`；非学院管理员返回 `403` + `20003`。

**编辑场地** `PUT /api/admin/venues/{id}`（`COLLEGE_ADMIN` 本学院 / `VENUE_ADMIN` 本场地）

```json
{
  "name": "研讨室A（改造后）",
  "location": "图书馆3层东侧",
  "capacity": 20,
  "description": "增加移动白板"
}
```

- 各字段均可选，仅更新传入字段；`null` 或缺省表示不修改（不支持通过该接口把字段清空为 `null`）。
- 越权 / 数据范围外返回 `403` + `20003`；场地不存在返回 `404` + `10004`。

**启用/停用场地** `PATCH /api/admin/venues/{id}/status`（仅 `COLLEGE_ADMIN` 本学院）

```json
{
  "status": "DISABLED"
}
```

- `status` 仅支持 `ENABLED` / `DISABLED`，其他值返回 `422` + `10002`。
- 停用不删除历史预约，不修改既有预约状态，不扣信用分。
- 非 `COLLEGE_ADMIN` 返回 `403` + `20003`；**目标场地不属于当前管理员学院时统一返回 `404` + `10004`**（沿用"不泄露资源存在性"约定，与 `PUT` 的 `403` 语义差异属既定设计，见 1.2 说明）。

**审计**：新增、编辑、启用/停用、开放时间替换、维护窗口创建、特殊预约条件替换均写入 `AuditLog`，`action` 分别为 `venue_create`、`venue_update`、`venue_status_change`、`venue_hours_update`、`venue_maintenance_create`、`venue_special_rules_update`，`target_type` 为 `venue`，`target_id` 为场地 ID，且与业务写入同事务（业务失败时审计不单独落库）。

### 9.2 用户与角色管理

| 接口 | 方法 | 说明 | 权限 |
|---|---|---|---|
| 用户列表 | `GET /api/admin/users?page=1&page_size=20` | 用户列表（手机号默认脱敏） | COLLEGE_ADMIN |
| 用户详情 | `GET /api/admin/users/{id}` | 用户详情 | COLLEGE_ADMIN |
| 调整角色 | `PATCH /api/admin/users/{id}/role` | 变更用户角色 | COLLEGE_ADMIN |
| 停权处理 | `POST /api/admin/users/{id}/suspend` | 手动停权/恢复 | COLLEGE_ADMIN |

### 9.3 预约管理

| 接口 | 方法 | 说明 | 权限 |
|---|---|---|---|
| 预约列表 | `GET /api/admin/bookings?page=1&page_size=20` | 管理端预约列表（可按场地/状态筛选） | VENUE_ADMIN（本场地）/ COLLEGE_ADMIN |
| 预约详情 | `GET /api/admin/bookings/{id}` | 预约详情 | VENUE_ADMIN（本场地）/ COLLEGE_ADMIN |

---

## 10. 利用率统计与操作日志

### 10.1 利用率统计

```
GET /api/admin/stats/utilization?venue_id=1&start_date=2026-11-01&end_date=2026-11-30
```

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `venue_id` | int | 否 | 场地（不传则统计授权范围内全部场地） |
| `start_date` | string | 是 | 起始日期（含，`YYYY-MM-DD`） |
| `end_date` | string | 是 | 结束日期（含，`YYYY-MM-DD`） |

**权限**：仅 `COLLEGE_ADMIN` / `VENUE_ADMIN` 可访问；学生 403，未登录 401。

**数据范围**（后端强制，不信任前端 `venue_id`）：
- `COLLEGE_ADMIN`：仅所属学院场地（`Venue.college_id == user.college_id`）；
- `VENUE_ADMIN`：仅授权场地（`Venue.id ∈ venue_admin_scope`）；
- 指定 `venue_id` 超出授权范围返回 `403`（不泄露存在性）。

**响应**：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "utilization": 0.62,
    "total_booked_minutes": 7200,
    "total_open_minutes": 11600,
    "by_venue": [
      {
        "venue_id": 1,
        "venue_name": "研讨室A",
        "utilization": 0.62,
        "total_booked_minutes": 7200,
        "total_open_minutes": 11600
      }
    ]
  }
}
```

> 利用率 = 有效预约时长 / 场地开放时长，统一口径计算（权限矩阵"统计报表"）。

**计算口径**（S7-F 实现确认）：
- **分母**（`total_open_minutes`）：按 `venue_hours` 展开统计周期内开放时长（分钟）。具体星期配置优先于 `weekday IS NULL` 通用配置；同一场地同一天多条开放区间先合并去重，避免重叠重复累计；`close_time <= open_time` 的规则视为跨天/无效，保守跳过。
- **分子**（`total_booked_minutes`）：有效预约时长（分钟）。有效状态 = `PENDING_APPROVAL` / `PENDING_CHECKIN` / `CHECKED_IN` / `COMPLETED`（排除 `CANCELLED` / `REJECTED` / `NO_SHOW`）。预约只计与统计周期相交的部分，且进一步裁剪到开放时段内（不把开放时间之外的预约计入）。
- **除零保护**：场地无开放规则或开放时长为 0 时，`utilization` 返回 `0`。
- 统计使用真实数据库数据，日期边界与时间计算使用项目统一北京时间工具。

### 10.2 操作日志

```
GET /api/admin/audit-logs
```

权限：仅 `COLLEGE_ADMIN` 可访问；场地管理员 `VENUE_ADMIN` 与学生一律 403，未登录 401。

> 权限说明：`AuditLog` 表无场地维度，无法可靠还原日志的场地归属，故本接口**不对场地管理员开放**，仅学院管理员可访问（最保守策略），避免跨场地信息泄露。

数据范围：按「操作者所属学院」过滤——管理员只能看到操作者归属本学院的日志，跨学院不可见（不信任前端传入的 college_id）。

**查询参数**（全部可选）：

| 参数 | 类型 | 说明 |
|---|---|---|
| page | int | 页码，默认 1（ge=1） |
| page_size | int | 每页条数，默认 20（1~100） |
| operator_id | int | 操作人 ID |
| action | string | 操作类型 |
| target_type | string | 业务对象类型（user / venue / booking / appeal） |
| target_id | int | 业务对象 ID |
| start_at | datetime | 时间范围起点（含，作用于 created_at） |
| end_at | datetime | 时间范围终点（含） |

**排序**：默认最新优先（`created_at desc, id desc`）。

**响应**（统一信封 + 分页结构，字段严格对齐 `AuditLog` 模型，不虚构字段）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "items": [
      {
        "id": 3254,
        "operator_id": 3,
        "operator_name": "DEV学院管理员A",
        "action": "venue_create",
        "target_type": "venue",
        "target_id": 1995,
        "detail": "{\"name\": \"...\"}",
        "ip_address": null,
        "created_at": "2026-12-11T13:30:23"
      }
    ],
    "total": 1957,
    "page": 1,
    "page_size": 20
  }
}
```

`detail` 为 JSON 文本（写入时已确保不含密码/Token/AppSecret 等敏感字段），前端自行 parse。

> 日志只追加、不可修改、不可删除（NFR-S02）；学生不可见。

---

## 11. 三类角色接口权限矩阵

依据需求说明书权限矩阵（数据对象 × 角色）。

| 数据对象 / 接口 | 学生 STUDENT | 场地管理员 VENUE_ADMIN | 学院管理员 COLLEGE_ADMIN |
|---|---|---|---|
| 个人信息 | 本人 | 本场地预约所需（最小必要、脱敏） | 全院（管理所需） |
| 预约记录 | 本人读写 | 本场地读取；审批/管理范围操作 | 全院读取；管理范围操作 |
| 场地信息 | 全院开放场地只读 | 本场地读写 | 全院读写 |
| 统计报表 | 不可见 | 本场地只读 | 全院只读 |
| 操作日志 | 不可见 | 不可见 | 全院只读 |
| 信用分与爽约记录 | 本人 | 本场地预约处理所需只读 | 全院读写/处理 |
| 申诉材料 | 本人提交与查看 | 本场地相关只读/授权处理 | 全院审核处理 |

**关键约束**：

- 学生**不得访问他人预约详情**（TC-16 → 403）。
- 场地管理员仅能访问**本场地**数据，跨场地返回 403 或空范围结果（TC-19）。
- 未登录请求返回 401（TC-17）。
- 学生调用管理接口返回 403（TC-18）。
- 手机号单独控制，列表默认脱敏。

---

## 12. 统一错误码与 HTTP 状态码

### 12.1 系统层错误码（与第一批 `codes.py` 对齐）

| code | HTTP | 说明 |
|---|---|---|
| `0` | 200 | 成功 |
| `10001` | 400 | 请求参数错误 |
| `10002` | 422 | 参数校验失败 |
| `10004` | 404 | 资源不存在 |
| `10005` | 405 | 请求方法不允许 |
| `10500` | 500 | 服务器内部错误 |
| `20001` | 401 | 未登录或登录态失效 |
| `20003` | 403 | 无权限访问该资源 |
| `20401` | 401 | 令牌无效 |
| `20402` | 401 | 令牌已过期 |
| `90000` | 500 | 未知错误 |

### 12.2 业务错误码（本契约定稿）

> **数据类型与映射要求**：前后端响应统一使用**整数 code**；字符串标识仅作为后端代码中的常量名与文档可读名，**不直接返回给前端**。后端须在 `codes.py`（或业务模块）中建立「字符串标识 → 整数 code」的映射字典，例如 `BUSINESS_CODES = {"SLOT_CONFLICT": 30004, ...}`，业务模块抛错时引用字符串常量、序列化时输出整数。

| 字符串标识 | 整数 code | HTTP | 说明 | 对应约束/用例 |
|---|---|---|---|---|
| `TIME_GRANULARITY_INVALID` | 30001 | 400 | 时段不满足 30 分钟刻度 | C-01 / TC-10 |
| `DURATION_TOO_SHORT` | 30002 | 400 | 时长不足 30 分钟 | C-01 |
| `DURATION_EXCEEDED` | 30003 | 400 | 时长超过 120 分钟 | C-02 / TC-11 |
| `SLOT_CONFLICT` | 30004 | 400 | 时段冲突 | C-03 / TC-06、TC-15 |
| `WINDOW_EXCEEDED` | 30005 | 400 | 超出 72 小时提前预约窗口 | C-05 / TC-12 |
| `TIME_IN_PAST` | 30006 | 400 | 预约开始时间早于当前 | C-05 |
| `VENUE_UNAVAILABLE` | 30007 | 400 | 场地维护/停用 | C-09 / TC-13 |
| `CROSS_DAY_NOT_ALLOWED` | 30008 | 400 | 跨天预约 | C-10 / TC-09 |
| `TIME_INVALID` | 30009 | 400 | 时间非法 | C-11 / TC-14 |
| `ACTIVE_BOOKING_LIMIT` | 30010 | 400 | 有效预约超上限 | C-12 / TC-05 |
| `STATE_INVALID` | 30011 | 400 | 预约状态不允许该操作 | TC-20 |
| `AUTH_CREDENTIALS_INVALID` | 30012 | 401 | 账号或密码错误 | 登录 |
| `QR_VENUE_MISMATCH` | 30013 | 400 | 二维码场地与预约不匹配 | 签到 |
| `CHECKIN_TOO_EARLY` | 30014 | 400 | 提前签到（早于开始前 10 分钟） | 签到 |
| `CHECKIN_TOO_LATE` | 30015 | 400 | 超时签到（晚于开始后 20 分钟） | 签到 |
| `CAPACITY_EXCEEDED` | 30016 | 400 | 参与人数超过场地容量 | S4-3 |
| `RULE_INPUT_INVALID` | 30018 | 400 | 特殊预约入参不合法 | S4-3 |
| `SUSPENDED` | 30019 | 400 | 账号处于停权期，无法预约 | S6-2 / TC-26 |
| `APPEAL_ALREADY_EXISTS` | 30020 | 400 | 该爽约已提交过申诉 | S6-3 / TC-25 |
| `APPEAL_NOT_ALLOWED` | 30021 | 400 | 当前记录不允许申诉 | S6-3 |
| `APPEAL_EXPIRED` | 30022 | 400 | 已超过申诉期限 | S6-3 / TC-25 |
| `APPEAL_STATE_INVALID` | 30023 | 400 | 申诉状态不允许该操作 | S6-3 |

---

## 13. 核心接口请求/响应示例

> 完整示例已内嵌于上文各节。此处仅汇总核心接口清单。

| # | 方法 + 路径 | 说明 | 主要角色 |
|---|---|---|---|
| 1 | `POST /api/auth/login` | 登录 | 全角色 |
| 2 | `GET /api/users/me` | 当前用户 | 全角色 |
| 3 | `GET /api/venues` | 场地列表 | 全角色 |
| 4 | `GET /api/venues/{id}` | 场地详情 | 全角色 |
| 5 | `GET /api/venues/{id}/availability` | 空闲时段 | 学生 |
| 6 | `POST /api/bookings` | 创建预约 | 学生 |
| 7 | `GET /api/bookings` | 我的预约列表 | 学生 |
| 8 | `GET /api/bookings/{id}` | 预约详情 | 学生本人 |
| 9 | `POST /api/bookings/{id}/cancel` | 取消预约 | 学生本人 |
| 10 | `POST /api/bookings/{id}/checkin` | 扫码签到 | 学生本人 |
| 11 | `POST /api/bookings/{id}/finish` | 提前结束 | 学生本人 |
| 12 | `POST /api/bookings/{id}/appeal` | 提交申诉 | 学生本人 |
| 13 | `POST /api/bookings/{id}/checkin/photo` | 上传签到照片（COS 私有存储） | 学生本人 |
| 14 | `GET /api/bookings/{id}/checkin/photo` | 读取签到照片（签名 URL） | 学生本人 |
| 15 | `POST /api/uploads/images` | 图片上传（管理员，COS 存储） | 管理员 |
| 16 | `GET /api/users/me/credit` | 我的信用分 | 学生本人 |
| 17 | `GET /api/users/me/credit-records` | 积分流水 | 学生本人 |
| 18 | `GET /api/admin/bookings/pending` | 待审批列表 | 管理员 |
| 19 | `POST /api/admin/bookings/{id}/approve` | 审批预约 | 管理员 |
| 20 | `GET /api/admin/venues` | 场地管理列表 | 管理员 |
| 21 | `POST /api/admin/venues` | 新增场地 | 学院管理员 |
| 22 | `PUT /api/admin/venues/{id}` | 编辑场地 | 管理员 |
| 23 | `PATCH /api/admin/venues/{id}/status` | 停用/启用 | 学院管理员 |
| 24 | `POST /api/admin/venues/{id}/maintenance` | 维护窗口 | 管理员 |
| 25 | `GET /api/admin/users` | 用户列表 | 学院管理员 |
| 26 | `PATCH /api/admin/users/{id}/role` | 调整角色 | 学院管理员 |
| 27 | `POST /api/admin/users/{id}/suspend` | 停权处理 | 学院管理员 |
| 28 | `GET /api/admin/bookings` | 管理端预约列表 | 管理员 |
| 29 | `GET /api/admin/no-shows` | 爽约名单 | 管理员 |
| 30 | `POST /api/admin/appeals/{id}/review` | 审核申诉 | 管理员 |
| 31 | `GET /api/admin/stats/utilization` | 利用率统计 | 管理员 |
| 32 | `GET /api/admin/audit-logs` | 操作日志 | 管理员 |
| 33 | `GET /api/appeals/my` | 我的申诉列表 | 学生本人 |
| 34 | `GET /api/appeals/my/{id}` | 我的申诉详情 | 学生本人 |
| 35 | `GET /api/admin/appeals` | 申诉列表（可按状态筛选） | 管理员 |
| 36 | `GET /api/admin/appeals/pending` | 待审核申诉列表 | 管理员 |
| 37 | `GET /api/admin/appeals/{id}` | 申诉详情 | 管理员 |

---

## 14. API 验收测试用例

以下验收用例与需求说明书 V1.2 的 TC-01~TC-27 一一对应，作为 API 契约的验收依据（业务模块实现后逐条验证）。

| 用例 | 类型 | 验收要点 | 预期 HTTP / 业务码 |
|---|---|---|---|
| TC-01 | 正常 | 创建 14:00–15:00 预约 | 200，`PENDING_CHECKIN`（或按审批规则 `PENDING_APPROVAL`） |
| TC-02 | 正常 | 签到窗口内扫码签到 | 200，`CHECKED_IN`，记录签到时间 |
| TC-03 | 正常 | 已签到预约提前结束 | 200，`COMPLETED`，+5 分 |
| TC-04 | 正常 | 开始前 ≥30 分钟取消 | 200，`CANCELLED`，0 分 |
| TC-05 | 正常 | 第 3 条有效预约 | 400，`ACTIVE_BOOKING_LIMIT` |
| TC-06 | 边界 | 10:30–11:30 重叠 10:00–11:00 | 400，`SLOT_CONFLICT` |
| TC-07 | 边界 | 11:00–12:00 紧邻 10:00–11:00 | 200，成功 |
| TC-08 | 边界 | 10:00–11:00 紧邻 11:00–12:00 | 200，成功 |
| TC-09 | 边界 | 23:30–次日00:30 跨天 | 400，`CROSS_DAY_NOT_ALLOWED` |
| TC-10 | 边界 | 09:00–09:50 结束非刻度 | 400，`TIME_GRANULARITY_INVALID` |
| TC-11 | 边界 | 09:00–11:30 时长 2.5h | 400，`DURATION_EXCEEDED` |
| TC-12 | 边界 | 超出 72h 窗口 | 400，`WINDOW_EXCEEDED` |
| TC-13 | 边界 | 维护窗口内预约 | 400，`VENUE_UNAVAILABLE` |
| TC-14 | 边界 | 结束早于开始 | 400，`TIME_INVALID` |
| TC-15 | 并发 | 50 请求同时段 | 最多 1 成功，其余 `SLOT_CONFLICT` |
| TC-16 | 权限 | 学生访问他人预约详情 | 403 |
| TC-17 | 权限 | 未登录访问预约列表 | 401 |
| TC-18 | 权限 | 学生调用审批接口 | 403 |
| TC-19 | 权限 | 场地管理员跨场地访问 | 403 或空范围 |
| TC-20 | 状态流转 | 已取消预约签到 | 400，`STATE_INVALID` |
| TC-21 | 状态流转 | 开始超 20 分钟未签到 | 定时任务置 `NO_SHOW`，只结算一次 |
| TC-22 | 状态流转 | 60 分爽约 | 40 分，触发 7 天停权 |
| TC-23 | 状态流转 | 停权到期正常完成 | +5 分，权限恢复 |
| TC-24 | 状态流转 | 45 分再次爽约 | 25 分，再次停权 7 天 |
| TC-25 | 状态流转 | 申诉通过 | 返还积分，撤销停权，`APPROVED` |
| TC-26 | 正常 | 特殊预约审批 | `PENDING_APPROVAL → PENDING_CHECKIN`，记录审批 |
| TC-27 | 边界 | 开始前 <30 分钟取消 | `CANCELLED`，-5 分，记流水 |
| TC-28 | 边界 | 签到窗口边界：开始前恰好 10 分钟签到 | 200，`CHECKED_IN`（窗口含边界） |
| TC-29 | 边界 | 提前签到：开始前 15 分钟（早于窗口） | 400，`CHECKIN_TOO_EARLY` |
| TC-30 | 边界 | 超时签到：开始后 21 分钟（晚于窗口） | 400，`CHECKIN_TOO_LATE` |
| TC-31 | 边界 | 二维码场地与预约 venue_id 不匹配 | 400，`QR_VENUE_MISMATCH`，不签到 |
| TC-32 | 状态流转 | 爽约重复触发（定时任务重复执行） | 同一预约仅结算一次，积分只扣一次（幂等） |
| TC-33 | 状态流转 | 爽约并发触发（两个任务同时结算） | 仅一次状态变更、一次积分扣减 |
| TC-34 | 正常 | 审批拒绝后时段释放 | `PENDING_APPROVAL → REJECTED`，该时段重新可预约 |
| TC-35 | 边界 | 上传非图片/pdf 或超 5MB 附件 | 400，拒绝上传 |
| TC-36 | 权限 | 非本人/非授权管理员访问申诉附件 | 403 |

> 说明：TC-01~TC-27 为需求说明书 V1.2 原始用例，TC-28~TC-36 为本契约补充的边界/幂等/权限用例。

---

## 附录：预约状态机

```
                 ┌───────────────┐
                 │ PENDING_APPROVAL │ ──approve──▶ PENDING_CHECKIN
                 └──────┬────────┘   （reject → REJECTED）
                        │
      create（普通）     │
                 ┌──────▼────────┐
                 │ PENDING_CHECKIN │ ──checkin──▶ CHECKED_IN
                 └──────┬────────┘   ──cancel──▶ CANCELLED
                        │ 超20分钟未签到
                        ▼
                    NO_SHOW
                 ┌──────▼────────┐
                 │  CHECKED_IN    │ ──finish──▶ COMPLETED
                 └───────────────┘
```

状态枚举：`PENDING_APPROVAL`、`PENDING_CHECKIN`、`CHECKED_IN`、`COMPLETED`、`CANCELLED`、`NO_SHOW`、`REJECTED`。
