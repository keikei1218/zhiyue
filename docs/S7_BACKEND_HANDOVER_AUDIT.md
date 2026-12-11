# 智约平台 阶段七后端收尾与前端开发交接审计报告

生成时间：2026-12-11
审计范围：阶段七结束后，后端是否具备支持学生端全面产品化改造的条件
审计方式：只读代码审阅 + 真实接口探测（未修改任何业务规则）
结论：**B — 修复少量 P0 后可以冻结（P0 仅 2 项，均为配置/前端占位，非核心业务缺陷）**

> 更新（2026-12-11 晚）：P0-1（操作日志查询接口缺失）已在本轮补齐，见 `docs/S7_AUDIT_LOG_API_REPORT.md`。当前仅剩 P0-2（生产云桶未配置）一项，属阶段八部署配置项，代码层已就绪。

---

## 一、审计结论（先给结论）

**后端核心业务闭环已完整，可以进入前端专项打磨，但需先补齐 2 项 P0：**

1. **P0-1**：`users` 管理页、`logs` 操作日志页为前端占位，但 `logs` 页面对应的后端接口（操作日志查询）**不存在**——这是「前端需要但后端尚未提供」的唯一实质性缺口。
2. **P0-2**：生产环境对象存储未配置（`storage_backend=local`），7-E 真实云桶上传 BLOCKED。

除上述两项外，**所有学生端业务接口均已实现、鉴权完整、数据范围正确、错误码映射齐全**，可以支持前端全面产品化改造。

---

## 二、已完成的后端接口（学生端全量）

| # | 业务能力 | 接口 | 鉴权 | 状态 |
|---|---|---|---|---|
| 1 | 登录 | `POST /api/auth/login` | 公开 | ✅ 完整（账号枚举防护） |
| 2 | 用户信息 | `GET /api/users/me` | 学生 | ✅ 完整（含信用分/停权） |
| 3 | 信用概览 | `GET /api/users/me/credit` | 学生 | ✅ 完整 |
| 4 | 积分流水 | `GET /api/users/me/credit-records` | 学生 | ✅ 完整（分页） |
| 5 | 场地分类 | `GET /api/venues/categories` | 公开 | ✅ 完整 |
| 6 | 场地列表 | `GET /api/venues` | 公开 | ✅ 完整（分类/关键词/容量/设备筛选） |
| 7 | 场地详情 | `GET /api/venues/{id}` | 公开 | ✅ 完整（含开放时间/中文映射） |
| 8 | 空档查询 | `GET /api/venues/available` | 公开 | ✅ 完整（72h 窗口校验） |
| 9 | 预约创建 | `POST /api/bookings` | 学生 | ✅ 完整（并发锁+规则校验） |
| 10 | 预约列表 | `GET /api/bookings` | 学生 | ✅ 完整（状态筛选+分页） |
| 11 | 预约详情 | `GET /api/bookings/{id}` | 学生 | ✅ 完整（越权 404） |
| 12 | 预约取消 | `POST /api/bookings/{id}/cancel` | 学生 | ✅ 完整 |
| 13 | 提前结束 | `POST /api/bookings/{id}/finish` | 学生 | ✅ 完整 |
| 14 | 二维码签到 | `POST /api/bookings/{id}/checkin` | 学生 | ✅ 完整（凭证联合校验） |
| 15 | 申诉提交 | `POST /api/bookings/{id}/appeal` | 学生 | ✅ 完整 |
| 16 | 申诉列表 | `GET /api/appeals/my` | 学生 | ✅ 完整 |
| 17 | 申诉详情 | `GET /api/appeals/my/{id}` | 学生 | ✅ 完整 |
| 18 | AI 找位 | `POST /api/ai/find` | 学生 | ✅ 完整（真实模型+降级兜底） |

### 已完成的管理端接口

| 业务能力 | 接口 | 鉴权 | 状态 |
|---|---|---|---|
| 场地列表（含草稿） | `GET /api/admin/venues` | 管理员 | ✅ |
| 新增场地 | `POST /api/admin/venues` | COLLEGE_ADMIN | ✅ |
| 编辑场地 | `PUT /api/admin/venues/{id}` | 管理员 | ✅ |
| 启停场地 | `PATCH /api/admin/venues/{id}/status` | COLLEGE_ADMIN | ✅ |
| 发布/下架 | `PATCH /api/admin/venues/{id}/publication` | COLLEGE_ADMIN | ✅ |
| 开放时间 | `GET/PUT /api/admin/venues/{id}/hours` | 管理员 | ✅ |
| 维护窗口 | `GET/POST /api/admin/venues/{id}/maintenance` | 管理员 | ✅ |
| 特殊预约条件 | `GET/PUT /api/admin/venues/{id}/special-rules` | COLLEGE_ADMIN | ✅ |
| 待审批预约 | `GET /api/admin/bookings/pending` | 管理员 | ✅ |
| 审批预约 | `POST /api/admin/bookings/{id}/approve` | 管理员 | ✅ |
| 爽约名单 | `GET /api/admin/no-shows` | 管理员 | ✅ |
| 申诉待审 | `GET /api/admin/appeals/pending` | 管理员 | ✅ |
| 申诉列表/详情 | `GET /api/admin/appeals` / `/{id}` | 管理员 | ✅ |
| 申诉审核 | `POST /api/admin/appeals/{id}/review` | 管理员 | ✅ |
| 用户列表/详情 | `GET /api/admin/users` / `/{id}` | COLLEGE_ADMIN | ✅ |
| 角色调整 | `PATCH /api/admin/users/{id}/role` | COLLEGE_ADMIN | ✅ |
| 停权/恢复 | `POST /api/admin/users/{id}/suspend` | COLLEGE_ADMIN | ✅ |
| 图片上传 | `POST /api/uploads/images` | 管理员 | ✅（local 后端） |

---

## 三、尚未完成的后端能力

| # | 能力 | 缺口说明 | 优先级 |
|---|---|---|---|
| 1 | **操作日志查询接口** | admin-web `logs` 页面为占位，但后端**没有** `GET /api/admin/audit-logs` 接口。AuditLog 表有写入（场地/用户操作均写审计），但缺少查询读取接口。 | **P0** |
| 2 | 真实云对象存储 | `storage_backend=local`，S3/COS 未配置，7-E 真实云桶上传 BLOCKED。 | **P0** |
| 3 | 数据统计接口 | admin-web `stats` 页面占位，后端无 `/api/admin/stats` 聚合统计接口（场地利用率等）。 | P1（可延期） |
| 4 | 用户管理前端 | 后端接口齐全，但 admin-web `users` 页面仍是占位（7-F P1 范畴）。 | P1 |

---

## 四、学生端页面与 API 对照表

| 小程序页面 | 使用的后端 API | 前端状态 | 后端状态 |
|---|---|---|---|
| login | `POST /api/auth/login` | ✅ | ✅ |
| index（首页） | `GET /api/venues`（分类/搜索） | ✅ | ✅ |
| venues（找空间） | `GET /api/venues` + `/categories` | ✅ | ✅ |
| venue-detail | `GET /api/venues/{id}` | ✅ | ✅ |
| availability（空档） | `GET /api/venues/available` | ✅ | ✅ |
| booking-create | `POST /api/bookings` | ✅ | ✅ |
| my-bookings | `GET /api/bookings` | ✅ | ✅ |
| booking-detail | `GET /api/bookings/{id}` + cancel/finish/checkin | ✅ | ✅ |
| profile | `GET /api/users/me` | ✅ | ✅ |
| credit | `GET /api/users/me/credit` + `/credit-records` | ✅ | ✅ |
| appeals | `POST /api/bookings/{id}/appeal` + `GET /api/appeals/my` + `/{id}` | ✅ | ✅ |
| ai-find | `POST /api/ai/find` | ✅ | ✅ |

**结论：12 个小程序页面全部有对应的、已实现的后端接口支撑，无「前端需要但后端缺失」的接口。**

---

## 五、管理端页面与 API 对照表

| admin-web 页面 | 使用的后端 API | 前端状态 | 后端状态 |
|---|---|---|---|
| login | `POST /api/auth/login` | ✅ | ✅ |
| home | `/api/health` + 当前用户 | ✅ | ✅ |
| venues | 场地 CRUD + hours/maintenance/special-rules/publication + uploadImage | ✅（已实现） | ✅ |
| bookings | pending + approve | ✅（已实现） | ✅ |
| no-shows | `/api/admin/no-shows` | ✅（已实现） | ✅ |
| appeals | pending/all/detail/review | ✅（已实现） | ✅ |
| users | `/api/admin/users` 系列 | ⚠️ **占位符** | ✅ 接口齐全 |
| stats | — | ⚠️ 占位符 | ❌ 无统计接口 |
| logs | — | ⚠️ 占位符 | ❌ **无日志查询接口** |

**关键缺口：`logs` 页面对应后端接口缺失（P0）；`stats` 页面缺统计接口（P1）；`users` 页面仅前端占位（P1，后端已就绪）。**

---

## 六、P0 阻断问题（需冻结前修复）

### P0-1：操作日志查询接口缺失（✅ 已解决）
- **现象**：`AuditLog` 表已有完整写入（场地 CRUD、开放时间、特殊规则、维护窗口、角色调整、停权等均写审计），但无 `GET /api/admin/audit-logs` 读取接口，admin-web `logs` 页面无法实现。
- **修复**：已新增 `GET /api/admin/audit-logs` 只读分页接口（复用 AuditLog 表，无需迁移），支持操作人/操作类型/对象类型/对象 ID/时间范围筛选，按操作者学院范围过滤。**仅学院管理员可访问**（AuditLog 无场地维度，场地管理员 403，避免跨场地泄露）。详见 `docs/S7_AUDIT_LOG_API_REPORT.md`。
- **状态**：✅ 已关闭，接口真实可调用（19 个新增测试通过，完整后端 463 passed）。

### P0-2：生产对象存储未配置
- **现象**：`.env` 无 S3/COS 凭据，`storage_backend=local`，生产环境场地图片无法持久化到云。
- **影响**：7-E 真实云桶上传 BLOCKED，场地图片上传仅本地可用。
- **建议**：阶段八部署时配置 S3/COS 桶与凭据，将 `storage_backend` 切为 `s3`。代码层面已就绪（S3Storage 懒加载 boto3 + 缺凭据返回 503 不伪造成功）。

---

## 七、P1 可延期问题

1. **数据统计接口**（`/api/admin/stats`）：场地利用率等聚合统计，7-F 范畴。
2. **用户管理前端页面**：后端接口齐全，前端占位，7-F 范畴。
3. **操作日志前端页面**：后端接口已补齐（P0-1 已关闭），前端 logs 页面待 7-F 实现。
4. **AI 找位深度能力**：当前已支持真实模型+降级，但缺「多轮对话补充条件」「历史找位记录」等增强（非必须）。

---

## 八、前端可以直接使用的接口（无需等待后端改动）

以下接口**已冻结、可直接对接**，前端改造期间不会变：

**学生端（17 个）**：
- 登录、用户信息、信用概览、积分流水
- 场地分类/列表/详情/空档查询
- 预约创建/列表/详情/取消/提前结束/二维码签到
- 申诉提交/列表/详情
- AI 找位

**管理端（18 个）**：
- 场地全套 CRUD + 开放时间 + 维护窗口 + 特殊规则 + 发布/下架
- 预约审批（待审列表 + 通过/拒绝）
- 爽约名单、申诉审核
- 用户列表/详情/角色调整/停权
- 图片上传（local）

---

## 九、需要新增或调整的接口

| 接口 | 用途 | 优先级 | 状态 |
|---|---|---|---|
| `GET /api/admin/audit-logs` | 操作日志查询（分页+筛选） | **P0** | ✅ 已实现（本轮） |
| `GET /api/admin/stats/utilization` | 场地利用率聚合统计 | P1 | ✅ 已实现（本轮 7-F） |
| （其余学生端接口） | — | — | 无需调整，已冻结 |

---

## 十、前端改造期间禁止随意改变的业务规则（冻结项）

以下业务规则已稳定、经测试验证，前端改造**不得改变**：

1. **预约时段规则**：30 分钟刻度、30–120 分钟时长、72 小时提前窗口、不跨天（错误码 30001–30009）。
2. **预约状态机**：PENDING_APPROVAL → PENDING_CHECKIN → CHECKED_IN → COMPLETED / CANCELLED / REJECTED / NO_SHOW，状态流转由后端唯一裁决。
3. **签到时间窗口**：开始前 10 分钟 ~ 开始后 20 分钟（30014/30015）。
4. **签到凭证校验**：mode/issuance/is_active/expires_at/venue_id 联合校验，development 凭证 production 环境一律拒绝（30013）。
5. **信用停权规则**：爽约扣分、停权判断、申诉退款逻辑（阶段六成果）。
6. **管理员数据范围**：COLLEGE_ADMIN 仅本学院、VENUE_ADMIN 仅授权场地，越权统一 403/404（不泄露存在性）。
7. **分类/设备受控枚举**：场地分类（5 类）、设备枚举由 `venue_catalog.py` 统一，不得在前后端各自硬编码不一致。
8. **公开场地过滤**：学生端仅返回 `publication_status=PUBLISHED` 且 `status=ENABLED` 的场地，历史测试数据（LEGACY/DRAFT/S42_*）永不外泄。
9. **审批前置复核**：APPROVE 时重新复核场地可用性，避免审批通过后时段已被占用。

---

## 十一、阶段八部署和集成注意事项

1. **JWT 密钥**：生产环境必须通过 `JWT_SECRET` 配置强随机密钥（≥32 字节），`config.py` 已内置启动期校验（弱密钥直接 `RuntimeError` 拒绝启动）。
2. **对象存储**：生产切 `storage_backend=s3`，配置 `S3_BUCKET`/`S3_ACCESS_KEY_ID`/`S3_SECRET_ACCESS_KEY`（腾讯 COS 用 `S3_ENDPOINT_URL` 指向 `cos.*.myqcloud.com`）；密钥仅环境变量，绝不下发前端。
3. **AI 配置**：`AI_API_KEY`/`AI_BASE_URL`/`AI_MODEL` 从环境变量读取；AI 失败自动降级规则解析（degraded=true），不会阻断找位功能。
4. **敏感信息保护**：`.env`、`.seed_credentials.txt`、`backend/storage/` 均已 Git 忽略；数据库连接串/JWT/AI/S3 密钥绝不入库或提交。
5. **数据库迁移**：当前 Alembic 版本 0007；本轮（首页筛选+7-C/D/E+seed 修复）**无新增迁移**，无需 `alembic upgrade`。
6. **演示数据隔离**：DEMO 场地（college=120）、DEV 账号（college=1/2）、历史压测数据（S42_*，100 场地 + 10028 预约）三套数据互不干扰；学生端仅见 PUBLISHED 演示场地（10 个）。
7. **并发安全**：预约创建/场地配置修改均按「场地行锁 → 用户行锁 → 冲突行锁」顺序加锁，开放时间/特殊规则整体替换用 `SELECT ... FOR UPDATE` 当前读，避免 RR 快照覆盖。
8. **CORS**：已配置 `cors_origins`，阶段八若前端域名变化需同步更新。

---

## 十二、技术风险核查清单

| 风险项 | 核查结果 | 说明 |
|---|---|---|
| QR Token 明文存储 | ✅ 已加固 | `qr_credential.py` fail-closed 联合校验：mode/issuance/is_active/expires_at/venue_id 六重校验，development 凭证 production 环境拒绝；拒绝原因统一 30013 防探测 |
| AI 调用超时/异常兜底 | ✅ 已兜底 | `timeout=settings.ai_timeout_seconds`，任何模型异常捕获后降级规则解析（degraded=true），不阻断 |
| 对象存储访问权限 | ⚠️ 部分 | local 后端可用；S3 缺凭据返回 503 不伪造成功；但生产云桶未配置（P0-2） |
| 管理员数据范围 | ✅ 正确 | `college_admin_scope`/`venue_admin_scope` 双重过滤，越权统一 403/404 |
| MySQL 事务/并发 | ✅ 正确 | 行锁 + 当前读 + 审计同事务，整体替换避免 1062 唯一约束冲突 |
| 生产配置/敏感信息 | ✅ 正确 | JWT 弱密钥启动期拦截；`.env`/`.seed_credentials.txt`/`storage/` 已忽略；密钥仅环境变量 |

---

## 十三、最终结论

**结论：B — 修复少量 P0 后可以冻结，进入前端专项打磨。**

依据：
- ✅ 学生端 12 个页面所需的后端接口**全部实现且冻结**，无缺口。
- ✅ 管理端 9 个模块中 6 个已完整（场地/审批/爽约/申诉/用户后端/上传），权限与数据范围正确。
- ✅ 核心业务闭环（找场地 → 预约 → 审批 → 签到 → 爽约扣分 → 申诉退款）数据正确、权限安全、可交付。
- ✅ P0-1（操作日志查询接口）已在本轮补齐并验证（463 passed，仅学院管理员可访问）。
- ⚠️ 仅剩 1 项 P0-2（生产云桶未配置），为阶段八部署配置项，代码层已就绪，非核心业务逻辑缺陷。

**建议路径**：阶段八部署时配置云存储（P0-2）即可将后端冻结，前端全面进入产品化打磨。操作日志接口已就绪，可直接支撑 admin-web logs 页面实现。
