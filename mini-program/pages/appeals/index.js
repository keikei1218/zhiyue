// 智约学生端：我的申诉（S6-4）
// - 列表来自 /api/appeals/my（本人申诉记录）；
// - 从「我的预约」爽约项可携带 bookingId 进入，展示提交表单；
// - 提交走 /api/appeals（后端校验 3 天期限 / 本人 / 唯一）。
const { getMyAppeals, submitAppeal, getMyBookingDetail } = require('../../api/index')
const { handleUnauthorized } = require('../../utils/request')

// 申诉状态 -> 中文。
const APPEAL_STATUS_TEXT = {
  PENDING: '审核中',
  APPROVED: '已通过',
  REJECTED: '已驳回',
}

Page({
  data: {
    items: [],
    total: 0,
    page: 1,
    pageSize: 20,
    hasMore: false,
    loading: false,
    errorMsg: '',
    loaded: false,

    // 提交表单（有 bookingId 时展示）。
    showForm: false,
    bookingId: null,
    bookingInfo: null,
    reason: '',
    submitting: false,
    submitMsg: '',
  },

  onLoad(query) {
    if (query && query.bookingId) {
      this.setData({ showForm: true, bookingId: Number(query.bookingId) })
      this.fetchBookingInfo(Number(query.bookingId))
    }
    this.fetchList(true)
  },

  onPullDownRefresh() {
    Promise.resolve(this.fetchList(true)).then(() => wx.stopPullDownRefresh())
  },

  onReachBottom() {
    this.loadMore()
  },

  fetchBookingInfo(bookingId) {
    getMyBookingDetail(bookingId)
      .then((data) => {
        this.setData({
          bookingInfo: {
            bookingNo: data.booking_no,
            venueName: data.venue_name || '',
            startAt: (data.start_at || '').slice(0, 16),
            endAt: (data.end_at || '').slice(11, 16),
          },
        })
      })
      .catch((err) => {
        if (err && err.httpStatus === 401) {
          handleUnauthorized()
          return
        }
        this.setData({ submitMsg: (err && err.message) || '加载预约信息失败' })
      })
  },

  fetchList(reset) {
    if (this.data.loading) return Promise.resolve()
    const page = reset ? 1 : this.data.page + 1
    this.setData({ loading: true, errorMsg: '' })

    return getMyAppeals({ page, pageSize: this.data.pageSize })
      .then((data) => {
        const rows = (reset ? [] : this.data.items).concat(
          (data.items || []).map((a) => ({
            id: a.id,
            bookingNo: a.booking_no,
            status: a.status,
            statusText: APPEAL_STATUS_TEXT[a.status] || a.status,
            reason: a.reason,
            deducted: a.no_show_deducted,
            refunded: a.refunded_score,
            noShowAt: (a.no_show_at || '').slice(0, 16),
            reviewComment: a.review_comment,
            createdAt: (a.created_at || '').slice(0, 16),
          }))
        )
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
        this.setData({
          loading: false,
          errorMsg: (err && err.message) || '加载申诉记录失败',
        })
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

  onReasonInput(e) {
    this.setData({ reason: e.detail.value })
  },

  closeForm() {
    this.setData({ showForm: false, bookingId: null, bookingInfo: null, reason: '', submitMsg: '' })
  },

  doSubmit() {
    if (this.data.submitting) return
    const reason = (this.data.reason || '').trim()
    if (!reason) {
      this.setData({ submitMsg: '请填写申诉理由' })
      return
    }
    this.setData({ submitting: true, submitMsg: '' })

    submitAppeal(this.data.bookingId, { reason })
      .then((data) => {
        this.setData({
          submitting: false,
          submitMsg: '申诉已提交，等待审核',
          reason: '',
        })
        wx.showToast({ title: '申诉已提交', icon: 'success' })
        this.fetchList(true)
      })
      .catch((err) => {
        if (err && err.httpStatus === 401) {
          handleUnauthorized()
          this.setData({ submitting: false })
          return
        }
        this.setData({ submitting: false, submitMsg: (err && err.message) || '提交失败' })
      })
  },
})
