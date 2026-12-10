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
  // S4-4：进入「我的预约」列表页。身份由后端从 Token 解析，前端不传 user_id。
  goMine() {
    if (!wx.getStorageSync('zhiyue_token')) {
      wx.showToast({ title: '请先登录', icon: 'none' })
      setTimeout(() => {
        wx.navigateTo({ url: '/pages/login/index' })
      }, 600)
      return
    }
    wx.navigateTo({ url: '/pages/my-bookings/index' })
  },
  // S6-4：进入「我的信用」页。
  goCredit() {
    if (!wx.getStorageSync('zhiyue_token')) {
      wx.showToast({ title: '请先登录', icon: 'none' })
      setTimeout(() => {
        wx.navigateTo({ url: '/pages/login/index' })
      }, 600)
      return
    }
    wx.navigateTo({ url: '/pages/credit/index' })
  },
  // S6-4：进入「我的申诉」页。
  goAppeals() {
    if (!wx.getStorageSync('zhiyue_token')) {
      wx.showToast({ title: '请先登录', icon: 'none' })
      setTimeout(() => {
        wx.navigateTo({ url: '/pages/login/index' })
      }, 600)
      return
    }
    wx.navigateTo({ url: '/pages/appeals/index' })
  },
})
