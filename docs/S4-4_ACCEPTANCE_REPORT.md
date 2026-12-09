# S4-4 验收报告：我的预约列表与详情

> 阶段：阶段四（S4）· S4-4 本人预约列表与详情
> 生成时间：2026-12-09（北京时间）
> 接手账号：新 WorkBuddy 账号（延续旧账号 S4-3 成果）

---

## 1. 阶段目标

让学生能够：

1. 在小程序首页点击「我的」入口进入本人预约列表；
2. 查看当前账号创建的所有预约，按接口契约支持的状态条件筛选；
3. 使用分页加载预约，支持下拉刷新；
4. 点击某条预约查看详情（预约编号、场地、时间、人数、状态、特殊规则快照等）；
5. 返回列表后保留合理的筛选与分页状态；
6. 全程使用真实 FastAPI + MySQL，不允许前端 Mock 数据冒充。

---

## 2. 旧账号交接核验结果

### 2.1 Git 状态核验

| 项 | 值 |
|---|---|
| 当前分支 | `main` |
| 本地 HEAD | `c082a3be8939ab40119b5e776015e2474961ce9a` |
| origin/main | `c082a3be8939ab40119b5e776015e2474961ce9a` |
| 本地与远程差异 | 一致（0 ahead / 0 behind） |
| 工作区状态 | 干净（无已修改 / 未跟踪 / 暂存内容） |
| `c9badf7` | 已在远程 main（`origin/main`、`origin/HEAD` 均包含） |

`c9badf7`（作者：梁润怡）为 S4-3 小程序预约创建表单与入口提交，已核实确实在远程 main 中。

### 2.2 S4-3 代码入库核验

- 后端预约创建 `6e01763 feat(backend): S4-3 预约创建后端核心能力` ✅ 已提交
- 小程序预约创建 `c9badf7 feat(mini-program): S4-3 预约创建表单与入口` ✅ 已提交
- S4-3 交接报告 `c082a3b docs: update S4-3 WorkBuddy handoff` ✅ 已提交
- S4-3 验收报告 `40ff5dd docs(stage4): S4-3 预约创建阶段文档与验收报告` ✅ 已提交

### 2.3 遗留事项 A：project.config.json

该文件当前含开发者工具自动加入的 `minifyWXML: true`，且文件末尾无换行。经核查：

- 该配置属于微信开发者工具编译优化的常规配置项，不影响编译与运行；
- 文件末尾换行差异为工具自动改写，属无害格式变化；
- **结论**：保留现状，不阻塞 S4-4。建议后续由项目负责人决定是否统一格式，不纳入本轮处理。

### 2.4 遗留事项 B：goMine()

`mini-program/pages/index/index.js` 中的 `goMine()` 原为占位 Toast（`该功能将在后续模块接入`），`index.wxml` 已绑定 `bindtap="goMine"`。本轮已完成接入（见第 6 节），点击「我的」进入真实的「我的预约」列表页。

### 2.5 数据库核验

| 项 | 值 | 与报告对比 |
|---|---|---|
| 数据库 | MySQL（本机 3306，库 `zhiyue`） | 一致 |
| Alembic 版本 | `0004_booking_special_fields` | 一致 |
| bookings | 10004 | 一致 |
| users | 4 | 一致 |
| venues | 102 | 一致 |
| venue_hours | 102 | 一致 |
| venue_special_rules | 33 | 一致 |
| venue_maintenance | 0 | 一致 |
| user_roles | 4 | 一致 |
| credit_accounts | 4 | 一致 |

数据库原有数据保持原样，未做任何 TRUNCATE / 清空 / 删除 / 迁移操作。

### 2.6 尚未验证的 S4-3 项目（继续记录为 NOT VERIFIED）

- 小程序人工点击预约提交（需微信开发者工具人工操作）
- 真机预览
- admin-web 验证
- 管理端加锁对抗测试
- 真实 HTTP 下的 50 并发（S4-3 并发证据来自 TestClient）

---

## 3. 实际完成内容

### 3.1 后端接口

| 接口 | 方法 | 说明 |
|---|---|---|
| `GET /api/bookings` | GET | 本人预约列表：分页 + 状态筛选 + 数据隔离 + 场地名关联 |
| `GET /api/bookings/{booking_id}` | GET | 本人预约详情：越权保护 |

复用现有 `get_current_user`、`Booking` ORM、`Booking` Schema、`booking_service`、`booking_status`、统一响应信封、`time_utils`，未创建第二套 ORM / Schema / 数据表。

**列表实现要点：**

- 用户 ID 从 Token 获取，不接受客户端传入 `user_id`；
- 仅纯学生可查询（`scopes.is_student`），非学生角色返回 403；
- 状态筛选 `status` 非空时校验为七种正式状态之一，非法值返回 422；
- 分页参数遵循契约：`page` 从 1 开始，`page_size` 范围 1–100（越界 422）；
- 场地名称通过一次 `JOIN Venue` 关联，避免 N+1；
- 数据库分页（`offset/limit` 下推），不在 Python 层做全量分页；
- 稳定排序：`start_at DESC, id DESC`（同开始时间按主键倒序兜底）。

**详情实现要点：**

- 仅返回 `booking_id` 与 `user_id` 同时匹配的记录；
- 越权 / 不存在统一返回 404，不泄露其他用户预约存在性；
- 详情字段仅在数据真实存在时返回，不伪造审批 / 签到 / 扣分信息。

### 3.2 响应字段

列表项与详情项共用同一预约对象结构（与 API 契约 4.2 节一致）：

列表项核心字段：`id`、`booking_no`、`venue_id`、`venue_name`、`start_at`、`end_at`、`status`，另含 `expected_participants`、`activity_type`、`has_external_participants`、`requested_equipment`、`created_at`。

详情额外字段：`user_id`、`check_in_at`、`actual_end_at`、`credit_deduction`、`approved_by`、`approved_at`、`approve_comment`、`matched_rules`。

---

## 4. 修改与新增文件

### 后端（修改）

| 文件 | 变更 |
|---|---|
| `backend/app/api/bookings.py` | 新增 `GET /api/bookings` 与 `GET /api/bookings/{booking_id}` 端点，及 `_to_list_item` / `_to_detail` 序列化 |
| `backend/app/services/booking_service.py` | 新增 `list_my_bookings` / `get_my_booking` 服务方法 |
| `backend/app/schemas/booking.py` | 新增 `BookingListItem` / `BookingDetailData` / `BookingListData` 响应模型 |

### 后端（新增）

| 文件 | 说明 |
|---|---|
| `backend/tests/test_s44_my_bookings.py` | S4-4 自动化测试（17 例） |

### 小程序（新增）

| 文件 | 说明 |
|---|---|
| `mini-program/pages/my-bookings/index.js` | 我的预约列表页逻辑 |
| `mini-program/pages/my-bookings/index.json` | 页面配置（含下拉刷新） |
| `mini-program/pages/my-bookings/index.wxml` | 列表页结构 |
| `mini-program/pages/my-bookings/index.wxss` | 列表页样式 |
| `mini-program/pages/booking-detail/index.js` | 预约详情页逻辑 |
| `mini-program/pages/booking-detail/index.json` | 页面配置 |
| `mini-program/pages/booking-detail/index.wxml` | 详情页结构 |
| `mini-program/pages/booking-detail/index.wxss` | 详情页样式 |

### 小程序（修改）

| 文件 | 变更 |
|---|---|
| `mini-program/api/index.js` | 新增 `getMyBookings` / `getMyBookingDetail` |
| `mini-program/app.json` | 注册 `pages/my-bookings/index` 与 `pages/booking-detail/index` |
| `mini-program/pages/index/index.js` | `goMine()` 从占位 Toast 改为跳转「我的预约」列表页 |
| `mini-program/pages/index/index.wxml` | 「我的（待接入）」改为「我的预约」，更新提示文案 |

---

## 5. 数据库变更

**无。** 本轮未新增 Alembic 迁移，数据库仍为 `0004_booking_special_fields`。列表/详情为只读接口，不新增索引（现有 `ix_bookings_user_status` 已覆盖 `user_id`+`status` 查询路径）。

---

## 6. 测试结果

### 6.1 后端自动化测试

- 新增 S4-4 测试：**17 passed / 0 failed**
- 全量回归：**241 passed / 0 failed**（原 224 + 新增 17）

S4-4 覆盖的测试用例：

1. 登录用户查询本人预约列表成功 ✅
2. 未登录访问列表返回 401 ✅
3. 非学生角色访问符合权限规则（403） ✅
4. 用户 A 查询列表只能得到 A 的预约 ✅
5. 用户 B 的预约不能出现在 A 的列表中 ✅
6. 用户 A 查看自己预约详情成功 ✅
7. 用户 A 通过 B 的 booking_id 不能读取 B 的详情（404） ✅
8. 不存在的 booking_id 返回正确错误（404） ✅
9. 分页边界正确 ✅
10. page_size 超出范围拒绝（422） ✅
11. 状态过滤正确 ✅
12. 七种状态筛选与展示字段正确 ✅
13. 空列表返回正确结构 ✅
14. 多条预约场地名称关联正确 ✅
15. 特殊规则快照读取正确 ✅
16. 结果排序稳定 ✅
17. 详情越权 / 未登录保护 ✅

### 6.2 回归测试

- 原有 224 项后端测试 ✅ 全部通过
- S4-2 空档查询测试 ✅
- S4-3 预约创建测试 ✅
- 第三阶段场地管理、特殊规则、权限回归 ✅
- 小程序 JS 静态语法检查（`node --check`）✅
- JSON 解析检查 ✅
- WXML 结构检查 ✅

### 6.3 真实 HTTP 测试（Uvicorn + MySQL）

| 场景 | 结果 |
|---|---|
| 学生 A 登录 + 列表 | 200，total=10004，字段完整 |
| 学生 B 登录 + 列表 | 200，total=0（数据隔离正确） |
| 无 Token 访问列表 | 401 / code 20001 |
| 管理员（非学生）访问列表 | 403 / code 20003 |
| A 状态筛选 `PENDING_CHECKIN` | 200，total=494 |
| A 查看本人详情 | 200，user_id=1 |
| B 读 A 的详情 | 404 / code 10004 |
| page_size=101 | 422 / code 10002 |

---

## 7. 用户数据隔离证据

- 后端列表与详情接口强制以 `user_id`（取自 Token）过滤，不接受客户端传入 `user_id`；
- 测试 `test_list_data_isolation_a_vs_b` 与 `test_detail_cross_user_forbidden` 验证：B 的预约不进入 A 的列表，B 用 A 的 booking_id 读取详情返回 404；
- 真实 HTTP 验证：学生 B（无预约）列表 total=0，读 A 的详情返回 404；
- 越权/不存在统一返回 404，不泄露其他用户预约的存在性差异。

---

## 8. 小程序人工验证步骤（需人工在微信开发者工具操作）

1. **导入目录**：微信开发者工具导入 `C:\Users\keikei\WorkBuddy\2026-12-06-16-35-36\zhiyue\mini-program`（appid 为 `touristappid`）。
2. **编译**：点击「编译」，确认无报错。
3. **登录**：首页点击「我的预约」，未登录时提示登录 → 跳转登录页；用 `DEV2024002`（学生 B，无预约）或 `DEV2024001`（学生 A，10004 条预约）登录（凭据见 `backend/.seed_credentials.txt`）。
4. **进入「我的」**：登录后返回首页，点击「我的预约」。
5. **查看列表**：应展示预约卡片（编号、场地名、日期时间、状态）。
6. **切换状态筛选**：点击顶部筛选栏（全部/待审批/待签到/已签到/已完成/已取消/爽约/已拒绝），列表按状态刷新。
7. **打开详情**：点击某条预约卡片，进入详情页，查看编号、场地、时间、人数、状态、特殊规则快照等。
8. **应出现的信息**：详情页展示后端真实返回的字段；命中特殊规则的预约展示「特殊预约规则」区块；有审批信息时展示「审批信息」区块。
9. **出现错误时的截图位置**：网络错误/401（登录态失效）/403（非学生）/404（越权或不存在）时，页面显示错误文案与「重新加载」按钮，请截图该状态。

真实点击操作由人工完成，WorkBuddy 不代点。

---

## 9. 未验证事项

- 小程序真实点击级验证（需人工在微信开发者工具操作）
- 真机预览 / 上传（受 `touristappid` 限制）
- admin-web 管理端验证（本轮未改动 admin-web）

---

## 10. 已知问题

- `mini-program/project.config.json` 的 `minifyWXML` 与末尾换行为开发者工具自动改写，本轮保留，待项目负责人决定是否统一（不影响功能）。
- 列表/详情为只读接口，未做审计日志（读取接口按现有项目规则无需审计）。

---

## 11. S4-5 及以后阶段边界（本轮未实现）

- 未实现取消预约（`POST /api/bookings/{booking_id}/cancel`）
- 未实现提前结束（`POST /api/bookings/{booking_id}/finish`）
- 未实现扫码签到、审批操作、二维码、NO_SHOW 自动任务
- 未新增 EXPIRED 状态
- 未重做积分/信用模块

---

## 12. Git 提交与远程同步

提交作者按实际完成者归属：

| Commit | 作者 | 说明 |
|---|---|---|
| `f113be5` | 唐子淇 | feat(backend): S4-4 本人预约列表与详情接口 |
| `45fbfea` | 梁润怡 | feat(mini-program): S4-4 我的预约列表与详情页面 |
| `cb3ff87` | 唐子淇 | docs(stage4): S4-4 我的预约列表与详情验收报告 |

- 本地 HEAD：`cb3ff87f105e58487cc217bced5cb65a4f36e6e0`
- 远程 origin/main：`c082a3be8939ab40119b5e776015e2474961ce9a`
- 本地领先远程 3 笔提交。

**远程同步状态**：推送未成功。本机代理（`http_proxy`/`https_proxy` 指向 `127.0.0.1`）对 GitHub 返回 `502 CONNECT tunnel failed`；清空代理直连则超时（无法连接 `github.com:443`）。与旧账号交接报告第 2 节记录的「本机代理常 502」一致，属环境网络问题，非代码问题。

待办：待网络/代理恢复后执行 `git push origin main` 完成远程同步。代码已完整提交到本地 main，未丢失。
