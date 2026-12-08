// 智约学生端登录页（第一阶段布局演示，暂不接入真实认证）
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
    // Mock：仅跳转首页演示，真实登录在身份权限模块接入
    this.setData({ loading: true })
    setTimeout(() => {
      this.setData({ loading: false })
      wx.showToast({ title: '登录成功（Mock）', icon: 'success' })
      wx.reLaunch({ url: '/pages/index/index' })
    }, 400)
  },
})
