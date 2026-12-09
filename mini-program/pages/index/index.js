// 智约学生端首页（第一阶段入口占位）
Page({
  data: {
    health: null,
  },
  onLoad() {
    // 联调演示：调用健康检查接口；后端未启动时静默失败，不影响页面展示
    this.checkHealth()
  },
  checkHealth() {
    // 使用封装后的请求，统一适配 {code, message, data}
    const { getHealth } = require('../../api/index')
    getHealth()
      .then((data) => {
        this.setData({ health: data })
      })
      .catch(() => {
        this.setData({ health: null })
      })
  },
  // S4-2-3：进入空档查询页（公开只读，无需登录）。
  goAvailability() {
    wx.navigateTo({ url: '/pages/availability/index' })
  },
  // 「我的」入口尚未接入（阶段六/七）：wxml 已绑定 bindtap，此处必须有同名方法，
  // 否则点击会触发 "does not have a method goMine" 的运行时告警。
  goMine() {
    wx.showToast({ title: '该功能将在后续模块接入', icon: 'none' })
  },
})
