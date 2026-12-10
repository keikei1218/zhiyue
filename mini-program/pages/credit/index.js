// 智约学生端：我的信用（S6-4）
// 数据来自真实后端 API，不写死 100 分、不使用静态假流水。
// - 信用分 + 停权状态 + NO_SHOW 次数来自 /api/credit/summary；
// - 积分流水来自 /api/credit/records（分页加载）。
const { getCreditSummary, getCreditRecords } = require('../../api/index')
const { handleUnauthorized } = require('../../utils/request')

// 后端事件 -> 普通学生能理解的中文文案。
const EVENT_TEXT = {
  COMPLETE: '正常完成预约',
  CANCEL_LATE: '临近开始取消',
  NO_SHOW: '未按时签到',
  APPEAL_REFUND: '申诉通过返还',
}

Page({
  data: {
    score: 0,
    suspended: false,
    suspendedUntilText: '',
    noShowCount: 0,
    records: [],
    total: 0,
    page: 1,
    pageSize: 20,
    hasMore: false,
    loading: false,
    recordsLoading: false,
    errorMsg: '',
    loaded: false,
  },

  onLoad() {
    this.fetchSummary()
    this.fetchRecords(true)
  },

  onPullDownRefresh() {
    Promise.all([this.fetchSummary(), this.fetchRecords(true)]).then(() => wx.stopPullDownRefresh())
  },

  onReachBottom() {
    this.loadMore()
  },

  fetchSummary() {
    return getCreditSummary()
      .then((data) => {
        const suspendedUntil = data.suspended_until || ''
        this.setData({
          score: data.credit_score,
          suspended: !!data.suspended,
          suspendedUntilText: suspendedUntil ? suspendedUntil.slice(0, 16) : '',
          noShowCount: data.no_show_count || 0,
          loaded: true,
          errorMsg: '',
        })
      })
      .catch((err) => {
        if (err && err.httpStatus === 401) {
          handleUnauthorized()
          return
        }
        this.setData({ errorMsg: (err && err.message) || '加载信用信息失败' })
      })
  },

  fetchRecords(reset) {
    if (this.data.recordsLoading) return Promise.resolve()
    const page = reset ? 1 : this.data.page + 1
    this.setData({ recordsLoading: true })

    return getCreditRecords({ page, pageSize: this.data.pageSize })
      .then((data) => {
        const rows = (reset ? [] : this.data.records).concat(
          (data.items || []).map((r) => ({
            id: r.id,
            type: r.type,
            eventText: EVENT_TEXT[r.type] || r.type,
            change: r.change,
            changeText: r.change > 0 ? `+${r.change}` : `${r.change}`,
            positive: r.change > 0,
            balanceAfter: r.balance_after,
            reason: r.reason,
            timeText: (r.created_at || '').slice(0, 16),
          }))
        )
        const total = data.total || 0
        this.setData({
          records: rows,
          total,
          page,
          hasMore: rows.length < total,
          recordsLoading: false,
        })
      })
      .catch((err) => {
        if (err && err.httpStatus === 401) {
          handleUnauthorized()
          this.setData({ recordsLoading: false })
          return
        }
        this.setData({ recordsLoading: false })
        if (reset) this.setData({ records: [], total: 0, hasMore: false })
      })
  },

  loadMore() {
    if (!this.data.hasMore || this.data.recordsLoading) return
    this.fetchRecords(false)
  },

  retry() {
    this.fetchSummary()
    this.fetchRecords(true)
  },

  goAppeals() {
    wx.navigateTo({ url: '/pages/appeals/index' })
  },
})
