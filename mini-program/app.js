// 智约学生端小程序入口（第一阶段基础工程）
App({
  globalData: {
    // 后端 API 基础地址：开发期指向本地后端，联调时按实际地址修改
    apiBaseUrl: 'http://localhost:8000',
    userInfo: null,
  },
  onLaunch() {
    // 预留登录态初始化，暂不接入真实认证
  },
})
