// 智约学生端：个人中心（阶段七整改）
// - 第一屏：头像 + 姓名 + 账号身份（GET /api/users/me）
// - 信用积分卡片：实时 GET /api/users/me/credit，不写死 100 分
// - 功能入口：预约管理 / 信用管理 / 账户管理（退出登录）
const { getCurrentUser, getCreditSummary } = require('../../api/index')
const { handleUnauthorized } = require('../../utils/request')
const { icon } = require('../../utils/icons')

// 角色 -> 中文身份标签（用于个人中心展示，不改变后端 RBAC）。
const ROLE_TEXT = {
  STUDENT: '学生',
  VENUE_ADMIN: '场地管理员',
  COLLEGE_ADMIN: '学院管理员',
}

Page({
  data: {
    user: null,           // { id, student_no, name, role, credit_score, suspended_until }
    name: '',
    identityText: '',
    creditScore: null,
    suspended: false,
    suspendedUntilText: '',
    noShowCount: 0,
    loading: false,
    errorMsg: '',
    icons: {
      calendar: icon('calendar'),
      clock: icon('clock'),
      location: icon('location'),
      shield: icon('shield'),
      file: icon('file'),
      lock: icon('lock'),
      logout: icon('logout', '#dc2626'),
    },
  },

  onLoad() {
    this.fetchAll()
  },

  onShow() {
    // 从信用/申诉页返回时刷新积分，保证数字最新。
    this.fetchCredit()
  },

  onPullDownRefresh() {
    Promise.all([this.fetchUser(), this.fetchCredit()]).then(() => wx.stopPullDownRefresh())
  },

  fetchAll() {
    this.setData({ loading: true, errorMsg: '' })
    this.fetchUser()
    this.fetchCredit()
  },

  fetchUser() {
    return getCurrentUser()
      .then((data) => {
        this.setData({
          user: data,
          name: data.name || '智约用户',
          identityText: ROLE_TEXT[data.role] || '学生',
          loading: false,
          errorMsg: '',
        })
      })
      .catch((err) => {
        if (err && err.httpStatus === 401) {
          handleUnauthorized()
          return
        }
        this.setData({ loading: false, errorMsg: (err && err.message) || '加载个人信息失败' })
      })
  },

  fetchCredit() {
    return getCreditSummary()
      .then((data) => {
        const until = data.suspended_until || ''
        this.setData({
          creditScore: data.credit_score,
          suspended: !!data.suspended,
          suspendedUntilText: until ? until.slice(0, 16) : '',
          noShowCount: data.no_show_count || 0,
        })
      })
      .catch((err) => {
        if (err && err.httpStatus === 401) {
          handleUnauthorized()
          return
        }
        // 信用加载失败不阻断个人中心，静默处理（下拉可重试）。
      })
  },

  // 预约管理
  goMyBookings() {
    wx.navigateTo({ url: '/pages/my-bookings/index' })
  },
  goPendingCheckin() {
    wx.navigateTo({ url: '/pages/my-bookings/index?status=PENDING_CHECKIN' })
  },
  goInUse() {
    wx.navigateTo({ url: '/pages/my-bookings/index?status=CHECKED_IN' })
  },

  // 信用管理
  goCredit() {
    wx.navigateTo({ url: '/pages/credit/index' })
  },
  goAppeals() {
    wx.navigateTo({ url: '/pages/appeals/index' })
  },

  // 账户管理
  goPrivacy() {
    wx.showModal({
      title: '隐私与服务协议',
      content: '智约尊重并保护用户隐私。本平台仅收集预约所需的必要信息，用于空间预约与信用管理。',
      showCancel: false,
      confirmText: '知道了',
    })
  },

  // 退出登录：二次确认 -> 清本地登录态 -> 回登录页（不删除数据库账户）。
  onLogout() {
    wx.showModal({
      title: '退出登录',
      content: '确定要退出当前账号吗？',
      confirmText: '退出',
      confirmColor: '#e5484d',
      success: (res) => {
        if (res.confirm) {
          wx.removeStorageSync('zhiyue_token')
          wx.removeStorageSync('zhiyue_user')
          const app = getApp()
          if (app && app.globalData) app.globalData.userInfo = null
          wx.reLaunch({ url: '/pages/login/index' })
        }
      },
    })
  },

  retry() {
    this.fetchAll()
  },
})
