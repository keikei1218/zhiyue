# 智约 · 前端启动说明（第一阶段基础工程）

本目录包含两个前端工程，均处于**第一阶段基础骨架**阶段：依赖仅声明、未安装，登录暂为 Mock 演示，业务功能未接入。

## 一、管理后台（admin-web）

技术栈：Vue 3 + Vite + Element Plus + Pinia + Vue Router + ECharts + Axios。

### 启动步骤

```bash
cd admin-web
npm install        # 首次安装依赖（当前阶段未执行）
npm run dev        # 启动开发服务器，默认 http://localhost:5173
```

### 环境变量

- 模板文件：`.env.example`（提交）、`.env.development`（开发期默认值）。
- 可在 `.env.development.local` 覆盖本地值（已被 gitignore 忽略）。

| 变量 | 说明 | 默认值 |
|---|---|---|
| `VITE_API_BASE_URL` | 后端 API 基础地址（开发期由 Vite proxy 转发 /api） | `http://localhost:8000` |

### 页面结构

- `/login`：登录页（Mock 演示）。
- `/`：主布局，默认重定向到 `/home` 首页。

## 二、学生端（mini-program）

技术栈：微信原生小程序 + 原生 `wx.request` 封装。

### 启动步骤

1. 用微信开发者工具导入本目录（`mini-program/`）。
2. `project.config.json` 中 `appid` 当前为 `touristappid`（游客模式），正式开发请替换为真实 AppID。
3. 编译运行即可查看登录页与首页。

### 后端地址

在 `app.js` 的 `globalData.apiBaseUrl` 中配置（默认 `http://localhost:8000`），联调时按实际后端地址修改。

## 三、统一响应格式

两端均适配后端统一信封：

```json
{ "code": 0, "message": "success", "data": null }
```

- `code === 0` 表示成功，返回 `data`。
- 其余 `code` 为业务错误，HTTP 状态码与业务 code 并行（401/403 等不返回 200）。

## 四、Mock 范围说明

- 登录逻辑（管理端 `/login`、小程序登录页）当前为**界面演示**，点击后直接跳转，**未接入真实认证**，待身份权限模块（M1）实现。
- 首页的健康检查联调入口在请求后端未启动时会静默失败，不影响页面展示。
- 禁止用 Mock 数据冒充真实业务功能；后端数据库层始终保持真实 MySQL 8 接入结构。
