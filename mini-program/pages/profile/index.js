// 智约个人中心 — ZHiyue Doodle Campus
// 奶油手绘校园风 + 双猪 IP + 信用分三阶段进度条
// 信用阶段对齐业务规则卡 V1.1：
//   0–50 限制预约（红） / 50–80 注意提升（黄） / 80–100 信用良好（绿）
const { getCurrentUser, getCreditSummary } = require('../../api/index')
const { handleUnauthorized } = require('../../utils/request')
const { icon } = require('../../utils/icons')
const { mascot, decoration } = require('../../utils/mascot')

// 角色 -> 中文身份标签
const ROLE_TEXT = {
  STUDENT: '学生',
  VENUE_ADMIN: '场地管理员',
  COLLEGE_ADMIN: '学院管理员',
}

// 信用分阶段判定（对齐业务规则卡 V1.1）
// >=80 信用良好（绿）/ 50–79 注意提升（黄）/ <50 限制预约（红）
function creditStage(score) {
  if (score === null || score === undefined) return { stage: 'unknown', label: '加载中', color: '#B8A595', bg: '#F0E6D8', pig: 'pigAvatar', barPct: 0 }
  if (score >= 80) return { stage: 'good', label: '信用良好', color: '#5B9D5B', bg: '#D9EAD3', pig: 'pigCreditGood', barPct: score }
  if (score >= 50) return { stage: 'warn', label: '注意提升', color: '#D4A534', bg: '#F7E2C2', pig: 'pigCreditWarn', barPct: score }
  return { stage: 'danger', label: '限制预约', color: '#D65555', bg: '#FAD9D9', pig: 'pigCreditDanger', barPct: score }
}

Page({
  data: {
    user: null,
    name: '',
    identityText: '',
    creditScore: null,
    suspended: false,
    suspendedUntilText: '',
    noShowCount: 0,
    loading: false,
    errorMsg: '',
    // 信用阶段
    creditStage: 'unknown',
    creditLabel: '加载中',
    creditColor: '#B8A595',
    creditBg: '#F0E6D8',
    creditBarPct: 0,
    creditPig: '',
    // 素材
    mascotAvatar: mascot('pigAvatar'),
    decSparkle: decoration('sparkle'),
    decWave: decoration('wave'),
    pigCreditGood: mascot('pigCreditGood'),
    pigCreditWarn: mascot('pigCreditWarn'),
    pigCreditDanger: mascot('pigCreditDanger'),
    icons: {
      calendar: icon('calendar', '#B8303A'),
      clock: icon('clock', '#B8303A'),
      location: icon('location', '#B8303A'),
      shield: icon('shield', '#B8303A'),
      file: icon('file', '#B8303A'),
      lock: icon('lock', '#B8303A'),
      logout: icon('logout', '#B8303A'),
      settings: icon('settings', '#B8303A'),
      help: icon('help', '#B8303A'),
      info: icon('shield', '#A9CBE2'),
    },
  },

  onLoad() {
    this.fetchAll()
  },

  onShow() {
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
        const score = data.credit_score
        const st = creditStage(score)
        const until = data.suspended_until || ''
        this.setData({
          creditScore: score,
          suspended: !!data.suspended,
          suspendedUntilText: until ? until.slice(0, 16) : '',
          noShowCount: data.no_show_count || 0,
          creditStage: st.stage,
          creditLabel: st.label,
          creditColor: st.color,
          creditBg: st.bg,
          creditBarPct: st.barPct,
          creditPig: mascot(st.pig),
        })
      })
      .catch((err) => {
        if (err && err.httpStatus === 401) {
          handleUnauthorized()
          return
        }
      })
  },

  goMyBookings() {
    wx.navigateTo({ url: '/pages/my-bookings/index' })
  },
  goPendingCheckin() {
    wx.navigateTo({ url: '/pages/my-bookings/index?status=PENDING_CHECKIN' })
  },
  goInUse() {
    wx.navigateTo({ url: '/pages/my-bookings/index?status=CHECKED_IN' })
  },
  goCredit() {
    wx.navigateTo({ url: '/pages/credit/index' })
  },
  goAppeals() {
    wx.navigateTo({ url: '/pages/appeals/index' })
  },
  goPrivacy() {
    wx.showModal({
      title: '隐私与服务协议',
      content: '智约尊重并保护用户隐私。本平台仅收集预约所需的必要信息，用于空间预约与信用管理。',
      showCancel: false,
      confirmText: '知道了',
    })
  },
  goSettings() {
    wx.showToast({ title: '设置功能即将上线', icon: 'none' })
  },
  goHelp() {
    wx.showModal({
      title: '使用帮助',
      content: '1. 搜索或分类查找场地\n2. 选择时段创建预约\n3. 到场后扫码签到\n4. 信用分影响预约权限\n\n如有问题请联系管理员。',
      showCancel: false,
      confirmText: '知道了',
    })
  },

  onLogout() {
    wx.showModal({
      title: '退出登录',
      content: '确定要退出当前账号吗？',
      confirmText: '退出',
      confirmColor: '#B8303A',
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
