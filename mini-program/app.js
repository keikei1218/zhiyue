// 智约学生端小程序入口（M1-4：登录态恢复）
App({
  globalData: {
    // 后端 API 基础地址：开发期指向本地后端，联调时按实际地址修改
    apiBaseUrl: 'http://localhost:8000',
    userInfo: null,
  },
  onLaunch() {
    // 登录态恢复：从 storage 读取 token 与用户信息。
    this.globalData.userInfo = wx.getStorageSync('zhiyue_user') || null
  },
})
