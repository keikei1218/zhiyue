// 智约学生端：我的预约列表（S4-4）
// 复用 utils/request.js（统一信封、token 注入、401 处理）与 api/index.js 的封装。
// - 身份由后端从 Token 解析，前端不传 user_id；
// - 时间一律按后端北京时间字符串原样切片展示，不做 toISOString()、不转换时区；
// - 状态文案与项目统一术语一致，不随意改名；
// - 分页加载：onReachBottom 触发，loading 标记防重复请求。
const { getMyBookings } = require('../../api/index')
const { handleUnauthorized } = require('../../utils/request')

// 七种正式预约状态 -> 统一术语文案（阶段七：CHECKED_IN 使用中，与 dict.js 一致）。
const STATUS_TEXT = {
  PENDING_APPROVAL: '待审批',
  PENDING_CHECKIN: '待签到',
  CHECKED_IN: '使用中',
  COMPLETED: '已完成',
  CANCELLED: '已取消',
  NO_SHOW: '爽约',
  REJECTED: '已拒绝',
}

// 状态筛选栏：全部 + 七种状态。
const STATUS_FILTERS = [
  { code: '', label: '全部' },
  { code: 'PENDING_APPROVAL', label: '待审批' },
  { code: 'PENDING_CHECKIN', label: '待签到' },
  { code: 'CHECKED_IN', label: '使用中' },
  { code: 'COMPLETED', label: '已完成' },
  { code: 'CANCELLED', label: '已取消' },
  { code: 'NO_SHOW', label: '爽约' },
  { code: 'REJECTED', label: '已拒绝' },
]

// 后端字段 -> 展示字段：时间只切片，不 new Date()。
const normalizeItem = (item) => {
  // 可操作标记：前端仅用于展示提示，真正的权限/状态判定由后端负责。
  const canCancel = item.status === 'PENDING_APPROVAL' || item.status === 'PENDING_CHECKIN'
  const canFinish = item.status === 'CHECKED_IN'
  return {
    ...item,
    statusText: STATUS_TEXT[item.status] || item.status,
    dateText: (item.start_at || '').slice(0, 10),
    startText: (item.start_at || '').slice(11, 16),
    endText: (item.end_at || '').slice(11, 16),
    // 场地名缺失时用安全兜底，不展示内部编码。
    venueNameText: (item.venue_name && String(item.venue_name).trim()) || '历史场地信息待完善',
    canCancel,
    canFinish,
  }
}

Page({
  data: {
    filters: STATUS_FILTERS,
    activeStatus: '',
    items: [],
    total: 0,
    page: 1,
    pageSize: 20,
    hasMore: false,
    loading: false,
    errorMsg: '',
    loaded: false,
  },

  onLoad(options) {
    // 从个人中心进入时可携带初始状态筛选（如 status=PENDING_CHECKIN）。
    if (options && options.status) {
      this.setData({ activeStatus: options.status })
    }
    this.fetchList(true)
  },

  onPullDownRefresh() {
    Promise.resolve(this.fetchList(true)).then(() => wx.stopPullDownRefresh())
  },

  onReachBottom() {
    this.loadMore()
  },

  onFilterTap(e) {
    const status = e.currentTarget.dataset.status
    if (status === this.data.activeStatus) return
    this.setData({ activeStatus: status })
    this.fetchList(true)
  },

  fetchList(reset) {
    if (this.data.loading) return Promise.resolve()
    const page = reset ? 1 : this.data.page + 1
    this.setData({ loading: true, errorMsg: '' })

    return getMyBookings({
      status: this.data.activeStatus,
      page,
      pageSize: this.data.pageSize,
    })
      .then((data) => {
        const rows = (reset ? [] : this.data.items).concat((data.items || []).map(normalizeItem))
        const total = data.total || 0
        this.setData({
          items: rows,
          total,
          page,
          hasMore: rows.length < total,
          loading: false,
          loaded: true,
        })
      })
      .catch((err) => {
        if (err && err.httpStatus === 401) {
          handleUnauthorized()
          this.setData({ loading: false })
          return
        }
        if (err && err.httpStatus === 403) {
          this.setData({
            loading: false,
            errorMsg: '当前账号无权查看预约（仅学生可访问）',
          })
          if (reset) this.setData({ items: [], total: 0, hasMore: false, loaded: true })
          return
        }
        const msg = (err && err.message) || '加载失败，请稍后重试'
        this.setData({ loading: false, errorMsg: msg })
        if (reset) this.setData({ items: [], total: 0, hasMore: false, loaded: true })
      })
  },

  loadMore() {
    if (!this.data.hasMore || this.data.loading) return
    this.fetchList(false)
  },

  retry() {
    this.fetchList(true)
  },

  openDetail(e) {
    const id = e.currentTarget.dataset.id
    if (!id) return
    wx.navigateTo({ url: `/pages/booking-detail/index?id=${id}` })
  },
})
