// 智约学生端小程序入口（M1-4：登录态恢复）
App({
  globalData: {
    // 后端 API 基础地址：真机/模拟器统一走局域网 IP（后端已监听 0.0.0.0:8000）
    // 注意：手机热点 IP 是动态的，重连热点后以 ipconfig 里 WLAN 的最新 IP 为准，需同步改这里。
    apiBaseUrl: 'http://10.145.63.210:8000',
    userInfo: null,
  },
  onLaunch() {
    // 登录态恢复：从 storage 读取 token 与用户信息。
    this.globalData.userInfo = wx.getStorageSync('zhiyue_user') || null
  },
})
