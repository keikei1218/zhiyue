// 智约学生端首页（阶段七重构）
// 品牌标识 + 欢迎语 + 搜索框 + 分类入口 + 真实场地卡片 + 找空间入口。
// 数据来自真实后端 API（getVenues / getVenueCategories），不写死、不编造。
const { getVenues, getVenueCategories, getHealth } = require('../../api/index')
const { categoryText, categoryIcon } = require('../../utils/dict')

Page({
  data: {
    health: null,
    categories: [],
    featuredVenues: [],
    keyword: '',
    loading: false,
    errorMsg: '',
  },

  onLoad() {
    this.checkHealth()
    this.fetchCategories()
    this.fetchFeatured()
  },

  onShow() {
    // 从找空间/详情返回时刷新推荐，保证数据最新。
    if (this.data.categories.length === 0) this.fetchCategories()
    this.fetchFeatured()
  },

  onPullDownRefresh() {
    Promise.all([this.fetchCategories(), this.fetchFeatured()]).then(() => wx.stopPullDownRefresh())
  },

  checkHealth() {
    getHealth()
      .then((data) => this.setData({ health: data }))
      .catch(() => this.setData({ health: null }))
  },

  // 分类入口：真实受控分类列表。
  fetchCategories() {
    return getVenueCategories()
      .then((data) => {
        const items = (data.items || []).map((c) => ({
          code: c.code,
          label: c.label || categoryText(c.code),
          icon: categoryIcon(c.code),
        }))
        this.setData({ categories: items })
      })
      .catch(() => {
        // 分类加载失败不阻断首页；提供静态兜底（受控枚举）。
        const fallback = [
          { code: 'STUDY_ROOM', label: '自习空间', icon: categoryIcon('STUDY_ROOM') },
          { code: 'GROUP_ROOM', label: '小组研讨室', icon: categoryIcon('GROUP_ROOM') },
          { code: 'ACTIVITY_ROOM', label: '活动空间', icon: categoryIcon('ACTIVITY_ROOM') },
          { code: 'CLASSROOM', label: '普通教室', icon: categoryIcon('CLASSROOM') },
          { code: 'OTHER', label: '其他场地', icon: categoryIcon('OTHER') },
        ]
        this.setData({ categories: fallback })
      })
  },

  // 推荐场地：真实 API 返回的已发布场地（取前 6 个）。
  fetchFeatured() {
    if (this.data.loading) return Promise.resolve()
    this.setData({ loading: true, errorMsg: '' })
    return getVenues({ page: 1, pageSize: 6 })
      .then((data) => {
        const rows = (data.items || []).map((v) => ({
          id: v.id,
          name: v.display_name_label || v.display_name,
          categoryLabel: v.category_label || categoryText(v.category),
          icon: categoryIcon(v.category),
          building: v.building,
          floor: v.floor,
          roomLabel: v.room_label,
          capacity: v.capacity,
          capacityText: v.capacity === null || v.capacity === undefined ? '容量待定' : `可容纳 ${v.capacity} 人`,
          equipmentLabels: v.equipment_labels || [],
          imageUrl: v.image_url,
        }))
        this.setData({ featuredVenues: rows, loading: false })
      })
      .catch((err) => {
        this.setData({ loading: false, errorMsg: (err && err.message) || '加载场地失败' })
      })
  },

  onKeywordInput(e) {
    this.setData({ keyword: e.detail.value })
  },

  // 搜索：跳转找空间页并携带关键词。
  onSearch() {
    const kw = (this.data.keyword || '').trim()
    wx.navigateTo({ url: `/pages/venues/index?keyword=${encodeURIComponent(kw)}` })
  },

  // 分类入口：跳转找空间页并携带分类。
  onCategoryTap(e) {
    const code = e.currentTarget.dataset.code
    wx.navigateTo({ url: `/pages/venues/index?category=${encodeURIComponent(code)}` })
  },

  // 场地卡片：进入详情。
  onVenueTap(e) {
    const id = e.currentTarget.dataset.id
    wx.navigateTo({ url: `/pages/venue-detail/index?id=${id}` })
  },

  // 找空间入口。
  goFind() {
    wx.navigateTo({ url: '/pages/venues/index' })
  },

  // 我的信用。
  goCredit() {
    if (!wx.getStorageSync('zhiyue_token')) {
      wx.showToast({ title: '请先登录', icon: 'none' })
      setTimeout(() => wx.navigateTo({ url: '/pages/login/index' }), 600)
      return
    }
    wx.navigateTo({ url: '/pages/credit/index' })
  },

  // 我的申诉。
  goAppeals() {
    if (!wx.getStorageSync('zhiyue_token')) {
      wx.showToast({ title: '请先登录', icon: 'none' })
      setTimeout(() => wx.navigateTo({ url: '/pages/login/index' }), 600)
      return
    }
    wx.navigateTo({ url: '/pages/appeals/index' })
  },
})
