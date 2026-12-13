// 智约学生端小程序入口（M1-4：登录态恢复）
App({
  globalData: {
    // 后端 API 基础地址：公网联调统一走腾讯云服务器 IP（Nginx /api 反代到 FastAPI）。
    // 说明：当前无域名与 HTTPS，仅用于开发调试，不宣称正式上线；
    // 微信开发者工具需开启「不校验合法域名、TLS 版本及 HTTPS 证书」方可访问 HTTP。
    apiBaseUrl: 'http://129.204.149.242',
    userInfo: null,
  },
  onLaunch() {
    // 登录态恢复：从 storage 读取 token 与用户信息。
    this.globalData.userInfo = wx.getStorageSync('zhiyue_user') || null
  },
})
