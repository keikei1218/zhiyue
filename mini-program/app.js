// 智约学生端小程序入口（M1-4：登录态恢复）
App({
  globalData: {
    // 后端 API 基础地址：本地模拟器统一用 127.0.0.1（避免 localhost 解析到 IPv6 ::1 导致连接失败）
    // 真机调试时改为局域网 IP，例如：http://192.168.x.x:8000
    apiBaseUrl: 'http://127.0.0.1:8000',
    userInfo: null,
  },
  onLaunch() {
    // 登录态恢复：从 storage 读取 token 与用户信息。
    this.globalData.userInfo = wx.getStorageSync('zhiyue_user') || null
  },
})
