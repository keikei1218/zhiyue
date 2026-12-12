// 智约学生端登录页：仅调整展示交互，真实登录接口与成功跳转保持原样。
// 保留真实认证 API，不静态 Token、不假登录、不改变后端 RBAC。
const { login } = require('../../api/index')

Page({
  data: {
    username: '',
    password: '',
    loading: false,
    showPassword: false,
    passwordFocus: false,
    focusField: '',
  },
  onUsernameInput(e) {
    this.setData({ username: e.detail.value })
  },
  onPasswordInput(e) {
    this.setData({ password: e.detail.value })
  },
  onInputFocus(e) {
    const field = e.currentTarget.dataset.field || ''
    this.setData({ focusField: field })
  },
  onInputBlur() {
    this.setData({ focusField: '', passwordFocus: false })
  },
  togglePassword() {
    this.setData({ showPassword: !this.data.showPassword })
  },
  focusPassword() {
    this.setData({ passwordFocus: true })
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
  goPrivacy(e) {
    const type = e && e.currentTarget && e.currentTarget.dataset.type
    const isService = type === 'service'
    wx.showModal({
      title: isService ? '服务协议' : '用户隐私保护指引',
      content: '当前小程序未配置该文件的完整内容，请联系平台管理员获取正式文本。',
      showCancel: false,
      confirmText: '知道了',
    })
  },
  goForgotPassword() {
    wx.showModal({
      title: '忘记密码',
      content: '当前小程序未提供自助找回密码服务，请联系平台管理员处理账号密码。',
      showCancel: false,
      confirmText: '知道了',
    })
  },
  goRegister() {
    wx.showModal({
      title: '注册账号',
      content: '当前小程序尚未配置注册页面，请联系平台管理员开通账号。',
      showCancel: false,
      confirmText: '知道了',
    })
  },
})
