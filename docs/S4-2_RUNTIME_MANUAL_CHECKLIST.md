# S4-2 小程序人工运行验证环境准备清单

> 本轮仅准备环境 + 只读核验 + 静态检查与一处必要修复。
> **未在微信开发者工具中执行编译、未运行模拟器、未做任何运行验证。真实运行验证由项目负责人人工完成。**
> 未修改 `.env`、未重置数据库、未改动既有业务数据、未提交、未推送。
> 时间：2026-12-09 10:50（北京时间）

---

## 一、环境就绪状态（实测）

| 项目 | 状态 | 证据 |
|---|---|---|
| MySQL | **运行中** | `127.0.0.1:3306` `connect_ex = 0` |
| 目标库 | `zhiyue` | `SELECT DATABASE() = zhiyue` |
| 迁移版本 | `0004_booking_special_fields` | `SELECT version_num FROM alembic_version` |
| `DB_READY` | `true` | 运行时 `settings.db_ready = True`（读自 `backend/.env`，**本轮未改**） |
| 后端 HTTP 服务 | **已启动并监听** | `uvicorn` PID 7244，`http://127.0.0.1:8000`，`Application startup complete` |
| 端口 8000 | 单一实例 | 启动前 `NO_LISTENER`，启动后仅 1 个进程；无重复启动 |
| 微信号开发者工具 | 已安装且处于登录态 | `cli islogin` 返回 `{"login":true}`（仅在 CLI 层确认登录态，未做编译/运行） |

后端启动命令（已在后台运行，无需你重复执行）：

```powershell
cd C:\Users\keikei\WorkBuddy\2026-12-06-16-35-36\zhiyue\backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

> 停止服务：在运行该命令的终端按 `Ctrl+C`，或结束 PID 7244。

---

## 二、真实 HTTP 请求验证结果（本轮实测）

### `GET /api/health`

```text
HTTP 200
{"code":0,"message":"success","data":{"status":"ok","app":"智约","env":"development",
 "database":{"available":true,"detail":"ok"}}}
```

### `GET /api/venues/available?date=2026-12-10&page_size=3`

```text
HTTP 200 | code 0 | total 98 | items 3
window: now=2026-12-09T10:49:06, latest_bookable_at=2026-12-12T10:49:06
 - 54 S42_PERF_001 capacity=15 slots=2 min=720
   slot1 2026-12-10T08:00:00 ~ 2026-12-10T14:30:00
 - 55 S42_PERF_002 capacity=20 slots=1 min=840
 - 56 S42_PERF_003 capacity=25 slots=3 min=630 rule_hint=[SPECIAL_EQUIPMENT]
```

响应时间字符串为 `YYYY-MM-DDTHH:mm:ss`，无 `Z`、无偏移，符合北京时间口径。

---

## 三、小程序静态检查结果

### 3.1 文件完整性（`zhiyue/mini-program`）

| 文件 | 状态 |
|---|---|
| `project.config.json` | 存在，`appid=touristappid`，`urlCheck=false`，`compileType=miniprogram`，`libVersion=3.5.0` |
| `app.js` | 存在，`apiBaseUrl = 'http://localhost:8000'` |
| `app.json` | 存在，`pages` 为 login / index / availability 三页，无 tabBar |
| `app.wxss`、`sitemap.json` | 存在 |
| `pages/availability/index.{js,json,wxml,wxss}` | 4 个文件齐全；`enablePullDownRefresh=true` |
| `pages/index/*`、`pages/login/*` | 齐全 |
| `utils/request.js` | 存在（统一信封、token 注入、401 处理） |
| `api/index.js` | 存在（`getAvailableVenues` 等） |

与已提交版本一致性：`git diff e6b1d7e -- mini-program` **输出为空**，即当前工作区与 S4-2 提交版本逐字节一致（md5 差异仅由 `core.autocrlf=true` 的行尾转换造成，非内容差异）。

### 3.2 语法与配置校验

- `node --check`：6 个 JS 文件全部通过。
- JSON 解析：6 个 JSON 文件全部通过。
- 时间处理：**未使用 `toISOString()`**；仅用 `new Date(y, m, d)` 构造本地日历日期（不涉及时区换算），时段展示用字符串切片 `slice(11,16)`。
- 事件绑定完整性：三页 `bindtap/bindinput/bindchange/bindconfirm` 全部有同名方法，无缺失。

### 3.3 发现的问题与修复（1 处）

| 问题 | 影响 | 处理 |
|---|---|---|
| `pages/index/index.wxml` 绑定 `bindtap="goMine"`，但 `pages/index/index.js` 无该方法 | 点击「我的（待接入）」时 Console 抛出 `Component "pages/index/index" does not have a method "goMine"`，会让 Console 出现红色告警，干扰「无关键运行时异常」的判定 | 已在 `pages/index/index.js` 补 3 行同名方法，点击弹出 Toast「该功能将在后续模块接入」；已同步到隔离副本 |

改动仅限该文件（`git status` 显示 `M mini-program/pages/index/index.js`），未提交。其余文件零改动。

### 3.4 未发现的问题（已确认正常）

- 请求封装未重复造轮子：`pages/availability` 复用 `api/index.js` → `utils/request.js`。
- 前端不自算 slots，只渲染后端返回值。
- 设备筛选文案为「需要特殊设备（需审批）」并附「不代表场地已配备该设备」提示，符合 D-4 口径。
- 分页：`page_size=20`，`hasMore = rows.length < total`，加载更多逻辑正确。

---

## 四、人工验证操作清单

### 4.0 导入哪个目录

优先导入**冻结副本**（已与仓库同版本，且不会被后续 S4-3 改动影响）：

```text
C:\Users\keikei\AppData\Local\Temp\zhiyue-s42-runtime-check\mini-program
```

备选（当前内容与上面完全一致，但后续会被 S4-3 修改）：

```text
C:\Users\keikei\WorkBuddy\2026-12-06-16-35-36\zhiyue\mini-program
```

> 该目录当前可能已由 CLI 在开发者工具中打开过一次；若窗口里已有此项目，直接使用即可，否则按 4.1 导入。

### 4.1 导入与设置

1. 打开 `D:\微信web开发者工具\微信开发者工具.exe`。
2. 首页点 **「导入项目」**（或 `+` → 导入）。
3. **目录**：粘贴上面的路径。
4. **AppID**：点「测试号」/ 保持 `touristappid`（不要填别人的 AppID，不要登录他人微信账号）。
5. 点 **「导入」**。
6. 进入后点右上角 **「详情」** → **「本地设置」** → 勾选
   **「不校验合法域名、web-view（业务域名）、TLS 版本以及 HTTPS 证书」**
   （`project.config.json` 已写 `urlCheck: false`，一般会自动勾上，确认一下即可）。
7. 点顶部 **「编译」**（或 `Ctrl+B`）。

**预期看到**：模拟器加载出首页，Console 无红色报错。

### 4.2 首页

页面：`pages/index/index`（启动即进入；若启动落在登录页，见 4.6）

**预期看到**：
- 标题「欢迎使用智约」
- 副标题「校园共享空间预约平台 · 学生端」
- 两个按钮：「场地空档查询」「我的（待接入）」
- 底部灰字「空档查询已接入；其余业务功能将在后续模块接入」

### 4.3 进入空档查询页

**点击**：「场地空档查询」

**预期**：
- 页面标题「场地空档查询」
- 顶部「查询日期 2026-12-10」（默认 = 明天）
- 「最小容量」输入框 + 「应用」按钮
- 「需要特殊设备（需审批）」+ 4 个可点标签
- 一条灰底提示：`可预约窗口：2026-12-09T10:xx:xx ~ 2026-12-12T10:xx:xx`（时间随运行时刻变化，格式必须无 `Z`）

### 4.4 列表基线（默认条件）

**预期看到**：
- 卡片列表，共 **98** 个场地（`total=98`，首屏 20 条）
- 第一张卡片：`S42_PERF_001`，右侧「720 分钟」，位置/学院一行，容量「15」
- 可预约时段（北京时间）两段：`08:00 - 14:30`、`16:30 - 22:00`
- 底部有「加载更多」

> `S42_PERF_*`、`S42_FUNC_*` 是 S4-2 验收用的测试场地（100 个性能场地 + 功能夹具），名称看起来像测试数据属正常，不是 bug。

### 4.5 交互逐项验证

| # | 操作 | 预期结果 | 判定 |
|---|---|---|---|
| 1 | 点「加载更多」1 次 | 追加 20 条，总数仍 98 | |
| 2 | 继续点到没有更多 | 底部显示「已全部加载（共 98 个场地）」（共 5 页） | |
| 3 | 容量输入 `30` → 点「应用」 | 列表刷新为 **41** 个场地 | |
| 4 | 勾选「专业音响」 | 列表为 **16** 个场地；卡片出现「含特殊预约审批条件（提交后可能需要审批）」 | |
| 5 | 取消「专业音响」勾选 | 恢复 98 个 | |
| 6 | 容量改 `9999` → 应用 | 显示「当前条件下没有可预约时段」 | |
| 7 | 日期切到 `2026-12-11` / `2026-12-12` | 有数据（12-12 之后不可选，picker 上限为当前+3 天） | |
| 8 | 下拉刷新 | 顶部转圈后消失，列表重载 | |
| 9 | **8 小时偏移检查** | 所有时段都是 `08:00`、`14:30`、`22:00` 这类整/半点，**不应**出现 `00:00`、`16:00` 之类错位；窗口字符串不应带 `Z` | |
| 10 | 打开 Console | 无红色报错；可有普通 `request` 日志 | |
| 11 | 打开 Network（调试器 → Network） | 能看到 `http://localhost:8000/api/venues/available?date=...&page_size=20`，状态 **200**，响应 `code: 0` | |
| 12 | 点「我的（待接入）」 | Toast「该功能将在后续模块接入」，Console **不出现** `does not have a method "goMine"` | |

### 4.6 若启动落在登录页

`app.json` 第一个页面是 `pages/login/index`，所以正常启动会先到登录页。两条路：

- **A（推荐，免登录）**：顶部工具栏「普通编译」下拉 → **「添加编译模式」** → 启动页面选 `pages/availability/index`，启动参数留空 → 确定 → 编译。该接口公开只读，不需要 token。
- **B（走完整流程）**：用本地 seed 账号登录。账号形如 `DEV2024001`（学生）、`DEVADMINA`（学院管理员）、`DEVVENUEA`（场地管理员）；**密码请自行打开 `backend/.seed_credentials.txt` 查看**（该文件已被 gitignore，未提交，我不在此处打印）。

### 4.7 `localhost` 与 `127.0.0.1` 两种 baseURL

- 默认：`http://localhost:8000`（已在 `app.js`，本轮后端两种地址均实测 200）。
- 若模拟器提示域名/连接失败：把**副本**的 `app.js` 第 5 行改成 `http://127.0.0.1:8000`，重新编译；两种结果都请记录。
- **只改副本，不要改仓库目录的 `app.js`**。

### 4.8 后端关闭时的错误提示

1. 结束后端进程（PID 7244，或运行 uvicorn 的终端 `Ctrl+C`）。
2. 在小程序里点「加载更多」或下拉刷新。
3. **预期**：页面出现错误提示条 + 「重试」按钮（文案为 `request:fail ...`，属预期，因为不是 HTTP 业务错误）。
4. 重新启动后端 → 点「重试」→ 恢复列表。

---

## 五、需要截图给我的情况

| 触发条件 | 截图内容 |
|---|---|
| 编译失败 / 白屏 | 整个模拟器 + Console 面板 |
| Network 里 `available` 请求状态非 200 | Network 面板该请求的 Headers + Response |
| Console 出现 `request:fail`、域名不合法、`url not in domain list` | Console 完整报错文本 |
| 列表为空但 4.4 预期应有 98 条 | 页面 + Network 响应体 |
| 时段出现 8 小时错位（如 `00:00-06:30`） | 卡片区域 + 页面顶部窗口时间 |
| Console 有其他红色异常 | Console 面板 |

---

## 六、本轮未做 / 交付边界

- **未**在开发者工具中编译或运行，**未**代表你完成任何运行验证；第 4 节全部为「待你执行」的步骤。
- **未**使用自动化脚本操作 GUI（已按你的要求停止该方向）。
- **未**修改 `.env`、`DB_READY`、`DATABASE_URL`、`JWT_SECRET`。
- **未**执行迁移、**未**写入/清理任何业务数据；测试数据沿用 S4-2 既有基线（102 场地 / 10004 预约）。
- **未**提交、**未**推送；唯一代码改动为 `mini-program/pages/index/index.js` 补 `goMine` 方法（未提交，待人工验证通过后再按分工提交）。
- 隔离副本位置：`C:\Users\keikei\AppData\Local\Temp\zhiyue-s42-runtime-check\mini-program`（仓库外，可随时删除，不影响仓库）。

---

## 七、验证完成后请回传

1. 每项判定的结论：PASS / FAIL / BLOCKED（按 4.5 表格逐项）。
2. 视觉与后端不一致的地方（数值、时段、卡片数量）。
3. 截图（如有）。
4. 是否允许按「梁润怡」身份提交这处 `goMine` 修复提交（或你希望改法不同）。
