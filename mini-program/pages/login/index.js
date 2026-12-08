// 智约学生端登录页（M1-4：接入真实登录态）
const { login } = require('../../api/index')

Page({
  data: {
    username: '',
    password: '',
    loading: false,
  },
  onUsernameInput(e) {
    this.setData({ username: e.detail.value })
  },
  onPasswordInput(e) {
    this.setData({ password: e.detail.value })
  },
  onSubmit() {
    const { username, password } = this.data
    if (!username || !password) {
      wx.showToast({ title: '请输入账号和密码', icon: 'none' })
      return
    }
    this.setData({ loading: true })
    // 对接真实登录接口；后端统一返回 {token, expires_in, user}。
    login({ username, password })
      .then((data) => {
        // 登录态持久化：token + 用户信息写入 storage（登录态恢复用）。
        wx.setStorageSync('zhiyue_token', data.token)
        wx.setStorageSync('zhiyue_user', data.user || null)
        wx.showToast({ title: '登录成功', icon: 'success' })
        wx.reLaunch({ url: '/pages/index/index' })
      })
      .catch((err) => {
        // 错误码语义由后端决定，前端不自行判断角色/权限。
        wx.showToast({ title: err.message || '登录失败', icon: 'none' })
      })
      .finally(() => {
        this.setData({ loading: false })
      })
  },
})
