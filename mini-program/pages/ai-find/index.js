const { aiFindVenues } = require('../../api/index')
const { categoryText } = require('../../utils/dict')

const CATEGORY_LABELS = {
  STUDY_ROOM: '自习空间',
  GROUP_ROOM: '小组研讨室',
  ACTIVITY_ROOM: '活动空间',
  CLASSROOM: '普通教室',
  OTHER: '其他场地',
}

Page({
  data: {
    query: '',
    submitting: false,
    parsed: null,
    candidates: [],
    missingHint: '',
    errorMsg: '',
    degraded: false,
    categoryLabel: '',
  },

  onQueryInput(e) {
    this.setData({ query: e.detail.value })
  },

  useExample() {
    this.setData({ query: '明天下午两点到四点，四个人，想找有投影的讨论空间' })
  },

  async onSubmit() {
    const query = (this.data.query || '').trim()
    if (!query) {
      wx.showToast({ title: '请先输入找位需求', icon: 'none' })
      return
    }
    this.setData({
      submitting: true,
      parsed: null,
      candidates: [],
      missingHint: '',
      errorMsg: '',
      degraded: false,
    })
    try {
      const data = await aiFindVenues(query)
      const parsed = data.parsed || {}
      this.setData({
        parsed,
        candidates: data.candidates || [],
        missingHint: data.missing_hint || '',
        degraded: !!data.degraded,
        categoryLabel: CATEGORY_LABELS[parsed.category] || parsed.category || '—',
      })
    } catch (err) {
      this.setData({ errorMsg: (err && err.message) || '找位失败，请稍后重试' })
    } finally {
      this.setData({ submitting: false })
    }
  },

  // 点击候选 -> 进入场地详情，由用户从详情页选择时段发起预约（复用原预约流程）。
  onCandidateTap(e) {
    const { venueId } = e.currentTarget.dataset
    wx.navigateTo({ url: `/pages/venue-detail/index?id=${venueId}` })
  },

  goManual() {
    wx.switchTab({ url: '/pages/venues/index' })
  },
})
