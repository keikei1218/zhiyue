# S4-2 微信开发者工具实际运行验证报告

| 项目 | 内容 |
|---|---|
| 报告日期 | 2026-12-09 11:25（北京时间） |
| 验证方式 | 本机实机运行 + 工具日志 + 后端接口实测 + 用户界面截图 |
| 验证人 | 唐子淇（本机执行，WorkBuddy 辅助排查） |
| 报告状态 | **未签字**（本文件为运行记录，不替代验收签字） |
| 适用阶段 | S4-2（场地空档查询） |
| 结论口径 | 只记录有证据的项；无证据一律标 `NOT VERIFIED`，不推定 PASS |

---

## 一、结论摘要

| 维度 | 结论 |
|---|---|
| 微信开发者工具可用性 | **通过**。升级至 2.01.2510260 后，启动、打开项目、编译、模拟器渲染全部正常 |
| 小程序 S4-2 功能（空档查询） | **通过**（只读链路：首页 → 空档查询 → 后端 `/api/venues/available`） |
| 小程序登录链路 | **部分验证**：后端登录接口 4 个账号实测 200；小程序内表单登录的交互过程无机器证据，仅用户口述 |
| 管理员端功能 | **不在小程序内**。`admin-web` 为独立 Web 后台，本次未启动、未验证 |
| S4-3（预约创建） | **未开始**。后端无 booking 路由，前端无预约页面 |
| 本阶段进度判断 | S4-2 范围内无阻塞问题；但"进度没问题"仅限 S4-2 边界，S4-3 尚未动工 |

**一句话结论**：开发者工具侧的环境故障已彻底排除，S4-2 的空档查询链路在真实 Uvicorn + 真实 MySQL + 真实模拟器下跑通；但小程序只有 3 个页面、管理端多为占位页，这是阶段边界而非缺陷。

---

## 二、验证环境

| 项 | 值 |
|---|---|
| 操作系统 | Windows 11 家庭版 64 位，Build 26300 |
| 内存 | 31.6 GB |
| 开发者工具（验证前） | 1.06.2504030（Stable） |
| 开发者工具（验证后） | **2.01.2510260（Stable，官方最新）** |
| 安装目录 | `D:\微信web开发者工具` |
| 用户配置目录 | `C:\Users\keikei\AppData\Local\微信开发者工具\User Data\97c2c3ed9e9b4a343745d4ac3603eef1` |
| 基础库 | 3.18.2（`simulator launch success ... appservice/mainframe?v=3.18.2`） |
| 小程序项目路径 | `C:\Users\keikei\WorkBuddy\2026-12-06-16-35-36\zhiyue\mini-program` |
| 小程序 AppID | `touristappid`（游客模式，`project.config.json`） |
| 后端服务 | Uvicorn，`http://127.0.0.1:8000` |
| 数据库 | MySQL `zhiyue`，迁移版本 0004 |
| 系统代理 | `127.0.0.1:7897`，实测可用（`servicewechat.com` 经代理/直连均可达） |

---

## 三、故障与修复记录（本次实际发生）

### F-1 双击无响应 / 点"导入"无反应

| 项 | 内容 |
|---|---|
| 现象 | 双击图标无新窗口；点击启动页"导入"无任何反应、无弹窗、无报错 |
| 证据 1 | `stdout.log` 连续 8 行"正在现有的浏览器会话中打开。" |
| 证据 2 | 进程命令行含 `--cli --remote-port 3799 --ide-http-port 9420`，父进程 PID 24024 已退出（孤儿进程） |
| 证据 3 | `Default\.cli=3799`、`Default\.ide=9420` 单实例锁文件残留 |
| 证据 4 | `stderr.log`：`GPU process exited unexpectedly: exit_code=5`（10:48:31、11:04:28 各一次） |
| 证据 5 | 点击"导入"期间（11:05–11:06）日志无任何导入记录，窗口枚举无新对话框 |
| 根因 | 上一轮自动化测试以 CLI 模式启动的实例成为孤儿，占住单实例锁与端口；后续每次启动只把 open 事件转交给该僵尸实例，GUI 侧无法创建新窗口/对话框 |
| 处置 | ① 结束全部 9 个残留进程；② 备份并移走 `.cli`/`.ide`/`.ide-status`；③ 以普通模式（无 `--cli`）重启；④ 升级至 2.01.2510260 |
| 结果 | **已解决**。导入按钮恢复响应，GPU 崩溃不再出现 |

### F-2 登录态过期

| 项 | 内容 |
|---|---|
| 现象 | `errcode=42001 INVALID_LOGIN, access_token expired` 反复出现 |
| 影响 | 导入、预览、上传等需账号校验的动作静默失败 |
| 处置 | 用户扫码重新登录；升级到 2.01 后再次要求登录（`41001 access_token missing`），已重新扫码 |
| 结果 | **已解决** |

### F-3 误建空模板工程

| 项 | 内容 |
|---|---|
| 现象 | 故障期间在 `C:\Users\keikei\WeChatProjects\zhiyue` 生成了默认模板工程（非本项目代码） |
| 处置 | 保留未删（个人目录，需本人确认后再清理）；启动页该卡片不应使用 |
| 结果 | 待处理（不影响本项目） |

---

## 四、运行时验证矩阵

> 结论取值：`PASS` 有机器证据 / `PASS(截图)` 用户界面截图佐证 / `CONFIRMED-BY-CODE` 代码层面确认 / `NOT VERIFIED` 无证据

| 编号 | 验证项 | 预期 | 实测 | 证据 | 结论 |
|---|---|---|---|---|---|
| V-01 | 开发者工具启动 | 主窗口出现且版本正确 | 成功 | 窗口标题 `微信开发者工具 Stable v2.01.2510260` | PASS |
| V-02 | 项目导入/打开 | 项目被加载 | `cli open` 返回 `√ open`，窗口标题变为 `zhiyue-mini-program - 微信开发者工具 Stable v2.01.2510260` | 会话日志 `2026-12-09-11-16-22-842-DkyfTWEyoz.log`：`cli: openProject: open project done` | PASS |
| V-03 | 小程序编译 | 无编译失败 | 编译完成，appservice 正常 | 日志 `11:16:27 restart appservice compile` → `11:16:38 simulator launch success` → `11:16:39 appservice webview loadstop` | PASS |
| V-04 | 首页渲染 | 显示两个入口 | 显示"场地空档查询""我的（待接入）" | 用户截图（11:19） | PASS(截图) |
| V-05 | 空档查询页渲染 | 展示场地与可约时段 | 展示 `S42_PERF_001` 720 分钟、`08:00-14:30` / `16:30-22:00` 等 | 用户截图（11:19） | PASS(截图) |
| V-06 | 后端健康检查 | 200 且数据库可用 | `{"code":0,"status":"ok","database":{"available":true}}` | curl 实测 11:24 | PASS |
| V-07 | 空档接口可用 | 200 且返回场地 | `total=98`（date=2026-12-10） | curl 实测 11:24 | PASS |
| V-08 | 登录接口 | 4 个 DEV 账号均 200 | 全部 `code:0` 并返回 token | curl 实测 11:22 | PASS |
| V-09 | 小程序内表单登录 | 输入账号密码后跳首页 | 用户称已登录并进入首页 | **仅有用户口述，无日志/截图证明登录态** | NOT VERIFIED |
| V-10 | 管理员账号登录小程序 | — | 进入学生端首页 | `pages/login/index.js` 登录成功后无条件 `reLaunch('/pages/index/index')`，无角色判断、无管理员页面 | CONFIRMED-BY-CODE（属当前设计，非缺陷） |
| V-11 | 预约创建 | 可提交预约 | 无入口、无接口 | `app/main.py` 未注册 booking 路由；`api/bookings.py` 不存在 | NOT VERIFIED（功能未开发） |
| V-12 | 真机预览 / 上传 | 可生成二维码 | 不可用 | AppID 为 `touristappid`，日志 `41002 appid missing` | NOT VERIFIED（受 AppID 限制） |
| V-13 | 管理端 `admin-web` | 可登录并操作 | 本次未启动 | 代码层面：仅 `views/venues` 为实页（1371 行），其余 6 模块为 7 行占位组件 | NOT VERIFIED |

---

## 五、数据基线（实测，11:24）

| 指标 | 值 | 说明 |
|---|---|---|
| `venues` 总行数 | 102 | 其中 `ENABLED` 101、`DISABLED` 1 |
| 压测种子场地 | 90 | `name LIKE 'S42_PERF%'`，由 `scripts/seed_s42_test_data.py` 注入，**非真实场地** |
| 真实基线场地 | 12 | 排除 `S42_PERF` 后的数量 |
| 当日可约场地 | 98 | `/api/venues/available?date=2026-12-10` 的 `total` |
| `bookings` 行数 | 10004 | 历史/测试数据，非本次产生 |
| `users` 行数 | 4 | 均为 seed 生成的 DEV 账号 |

> 说明：截图中的 `S42_PERF_001/002/003` 属压测种子数据，界面演示时建议以真实 12 条场地为准。

---

## 六、进度判断（回答"目前进度有没有问题"）

**S4-2 范围内：没有问题。** 只读链路（首页 → 空档查询 → `/api/venues/available`）在真实环境下跑通，界面、接口、数据三者一致；此前的环境故障（导入无响应、打不开）已定位并修复，非代码缺陷。

**超出 S4-2 的部分：尚未开始，不能算"进度正常"。**

| 模块 | 状态 |
|---|---|
| 小程序页面 | 3 个（登录 / 首页 / 空档查询），无预约、无"我的" |
| 后端路由 | 6 组（health / auth / users / venues / admin_users / venues_admin），无 booking |
| 关键缺口 | `api/bookings.py`、`services/booking_service.py`、`schemas/booking.py` 均不存在 |
| 错误码 | `codes.py` 仅到 30015，S4-3 规划所需的 30016/30018 未添加 |
| 管理端 | 8 个菜单，仅"场地管理"为实页 |
| S4-3 决策 | Q5/Q7/D-10/D-2/fail-closed/Q8 仍为待批准草案，未落库落码 |

---

## 七、遗留问题与风险

1. **AppID 为游客态**：`touristappid` 只能本地模拟，预览/真机上架全部不可用，需替换真实 AppID（涉及 `project.config.json`，须由项目负责人确认后修改）。
2. **压测数据污染演示**：90 条 `S42_PERF_*` 场地混在空档列表里，演示前应清理或加过滤。
3. **小程序无角色分流**：管理员账号进小程序仍为学端界面。若产品要求管理员也能在小程序审批，属新增需求，应并入 S4-3 契约统一定义，不建议临时补丁。
4. **误建工程** `C:\Users\keikei\WeChatProjects\zhiyue` 待清理（需本人确认）。
5. **登录交互缺机器证据**：V-09 建议补一次带时间戳的截图或录屏，方可计入验收。
6. **S4-3 未开工**：预约创建、审批、信用扣减、爽约、申诉等均未实现，28 项测试与 50 并发压测尚未执行，任何相关结论一律 `NOT TESTED`。

---

## 八、证据附录

### 8.1 版本变更

```
注册表 DisplayName : 微信开发者工具 2.01.2510260
注册表 DisplayIcon : D:\微信web开发者工具\微信开发者工具.exe
窗口标题           : zhiyue-mini-program - 微信开发者工具 Stable v2.01.2510260
```

### 8.2 编译与模拟器启动（会话 `2026-12-09-11-16-22-842-DkyfTWEyoz.log`）

```
[11:16:27.777] restart appservice compile
[11:16:27.796] appservice create webview done
[11:16:38.773] simulator launch success, set src http://127.0.0.1:15999/appservice/mainframe?v=3.18.2
[11:16:39.305] appservice webview loadstop
```

### 8.3 故障期关键日志（已修复）

```
[10:49:42.246] Error: ENOENT: no such file or directory,
              open 'C:\Users\keikei\WeChatProjects\zhiyue\project.config.json'
[11:04:28.194] ERROR:gpu_process_host.cc(1006)] GPU process exited unexpectedly: exit_code=5
stdout.log   : 正在现有的浏览器会话中打开。   × 8
进程命令行    : 微信开发者工具.exe . --cli --remote-port 3799 --ide-http-port 9420
```

### 8.4 接口实测

```
GET  /api/health
     200 {"code":0,"data":{"status":"ok","database":{"available":true}}}

GET  /api/venues/available?date=2026-12-10&page_size=1
     200 total=98

POST /api/auth/login  (DEV2024001 / DEV2024002 / DEVADMINA / DEVVENUEA)
     200 × 4，均返回 token
```

### 8.5 相关文件

- 项目：`mini-program/app.json`（3 页面）、`mini-program/pages/index/index.wxml`（2 入口）
- 后端：`backend/app/main.py`（6 组路由）、`backend/app/core/codes.py`（至 30015）
- 管理端：`admin-web/src/config/roles.js`、`admin-web/src/views/*/index.vue`

---

## 九、声明

1. 本报告仅记录 2026-12-09 本机实机验证结果，不外推到其他机器、其他版本或其他数据状态。
2. 标记 `NOT VERIFIED` 的项均未取得证据，**不得在验收文件中引用为通过**。
3. 本报告未经双方签字，不构成 S4-2 验收结论；验收仍以双方确认后的正式签字文件为准。
4. 报告未包含任何密钥、密码或连接串明文。
