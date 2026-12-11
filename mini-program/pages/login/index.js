// 智约学生端登录页（阶段七整改：Apple 风格 + 完整品牌视觉）
// 保留真实认证 API，不静态 Token、不假登录、不改变后端 RBAC。
const { login } = require('../../api/index')
const { mascot, decoration } = require('../../utils/mascot')

Page({
  data: {
    username: '',
    password: '',
    loading: false,
    mascotWelcome: mascot('pigWelcome'),
    mascotAvatar: mascot('pigAvatar'),
    decSparkle: decoration('sparkle'),
  },
  onUsernameInput(e) {
    this.setData({ username: e.detail.value })
  },
  onPasswordInput(e) {
    this.setData({ password: e.detail.value })
  },
  onSubmit() {
    const { username, password } = this.data
    if (!username) {
      wx.showToast({ title: '请输入账号', icon: 'none' })
      return
    }
    if (!password) {
      wx.showToast({ title: '请输入密码', icon: 'none' })
      return
    }
    this.setData({ loading: true })
    login({ username, password })
      .then((data) => {
        wx.setStorageSync('zhiyue_token', data.token)
        wx.setStorageSync('zhiyue_user', data.user || null)
        const app = getApp()
        if (app && app.globalData) app.globalData.userInfo = data.user || null
        wx.showToast({ title: '登录成功', icon: 'success' })
        wx.reLaunch({ url: '/pages/index/index' })
      })
      .catch((err) => {
        wx.showToast({ title: err.message || '登录失败', icon: 'none' })
      })
      .finally(() => {
        this.setData({ loading: false })
      })
  },
  goPrivacy() {
    wx.showModal({
      title: '隐私与服务协议',
      content: '智约尊重并保护用户隐私。本平台仅收集预约所需的必要信息，用于空间预约与信用管理。',
      showCancel: false,
      confirmText: '知道了',
    })
  },
})
