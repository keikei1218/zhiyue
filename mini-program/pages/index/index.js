// 智约学生端首页（阶段七重构 + 首页筛选修复）
// 品牌标识 + 搜索框 + 分类入口 + 真实场地卡片 + 找空间入口。
// 数据来自真实后端 API（getVenues / getVenueCategories），不写死、不编造。
//
// 本轮修复：首页分类/搜索不再跳转 tabBar 页面（wx.navigateTo 对 tabBar 页面无效），
// 而是在本页直接复用找空间页已验证的 getVenues 查询（同参结构：category/keyword），
// 真正更新「可预约空间」列表；点「找空间」再通过 globalData 把筛选条件带过去。
const { getVenues, getVenueCategories, getHealth } = require('../../api/index')
const { categoryText, categoryIcon } = require('../../utils/dict')

// 首页分类固定包含「全部」+ 受控分类枚举（与后端 VENUE_CATEGORIES 一致，不把中文当后端参数）。
const HOME_CATEGORY_TEMPLATE = [
  { code: '', label: '全部', icon: '' },
  { code: 'STUDY_ROOM', label: '自习空间', icon: '' },
  { code: 'GROUP_ROOM', label: '小组研讨室', icon: '' },
  { code: 'ACTIVITY_ROOM', label: '活动空间', icon: '' },
  { code: 'CLASSROOM', label: '普通教室', icon: '' },
  { code: 'OTHER', label: '其他场地', icon: '' },
]

Page({
  data: {
    health: null,
    categories: [],
    activeCategory: '',
    featuredVenues: [],
    keyword: '',
    loading: false,
    errorMsg: '',
    loaded: false,
    total: 0,
  },

  // 请求序号：快速连点分类/搜索时，旧请求的响应不得覆盖新请求的结果。
  _requestSeq: 0,

  onLoad() {
    this.checkHealth()
    this.fetchCategories()
    this.fetchList(true)
  },

  onShow() {
    // 从找空间/详情返回时刷新，保证数据最新；分类为空则先补齐。
    if (this.data.categories.length === 0) this.fetchCategories()
    this.fetchList(true)
  },

  onPullDownRefresh() {
    Promise.all([this.fetchCategories(), this.fetchList(true)]).then(() => wx.stopPullDownRefresh())
  },

  checkHealth() {
    getHealth()
      .then((data) => this.setData({ health: data }))
      .catch(() => this.setData({ health: null }))
  },

  // 分类入口：真实受控分类列表 + 前置「全部」。
  fetchCategories() {
    return getVenueCategories()
      .then((data) => {
        const all = [{ code: '', label: '全部', icon: '' }]
        const list = (data.items || []).map((c) => ({
          code: c.code,
          label: c.label || categoryText(c.code),
          icon: categoryIcon(c.code),
        }))
        this.setData({ categories: all.concat(list) })
      })
      .catch(() => {
        // 分类加载失败不阻断首页；提供静态兜底（受控枚举）。
        const fallback = HOME_CATEGORY_TEMPLATE.map((c) => ({
          ...c,
          icon: c.code ? categoryIcon(c.code) : '',
        }))
        this.setData({ categories: fallback })
      })
  },

  // 可预约空间列表：复用找空间页已验证的 getVenues 查询（category/keyword 同参）。
  // 初始/清除条件时 category、keyword 均为空 -> 返回全部已发布且公开的场地。
  fetchList(reset) {
    const seq = ++this._requestSeq
    this.setData({ loading: true, errorMsg: '' })

    return getVenues({
      category: this.data.activeCategory,
      keyword: (this.data.keyword || '').trim(),
      page: 1,
      pageSize: 100, // 首页一次性拉全量（受后端 le=100 上限），由前端按结果渲染
    })
      .then((data) => {
        // 过期响应丢弃，避免快速连点旧请求覆盖新结果。
        if (seq !== this._requestSeq) return
        const rows = (data.items || []).map((v) => ({
          id: v.id,
          name: v.display_name_label || v.display_name,
          categoryLabel: v.category_label || categoryText(v.category),
          icon: categoryIcon(v.category),
          building: v.building,
          floor: v.floor,
          roomLabel: v.room_label,
          location: v.location,
          capacity: v.capacity,
          capacityText: v.capacity === null || v.capacity === undefined ? '容量待定' : `可容纳 ${v.capacity} 人`,
          equipmentLabels: v.equipment_labels || [],
          imageUrl: v.image_url,
        }))
        this.setData({
          featuredVenues: rows,
          total: data.total || rows.length,
          loading: false,
          loaded: true,
        })
      })
      .catch((err) => {
        if (seq !== this._requestSeq) return
        this.setData({
          loading: false,
          errorMsg: (err && err.message) || '加载场地失败',
          loaded: true,
        })
        if (reset) this.setData({ featuredVenues: [], total: 0 })
      })
  },

  onKeywordInput(e) {
    this.setData({ keyword: e.detail.value })
  },

  // 重试：重新按当前筛选条件加载。
  onRetry() {
    this.fetchList(true)
  },

  // 搜索：在本页直接按关键词查询（不再跳转 tabBar 页面）。
  onSearch() {
    this.fetchList(true)
  },

  // 分类入口：在本页直接按分类查询（不再跳转 tabBar 页面）。
  // code 为空串表示「全部」，恢复所有公开场地。
  onCategoryTap(e) {
    const code = e.currentTarget.dataset.code || ''
    if (code === this.data.activeCategory) return
    this.setData({ activeCategory: code })
    this.fetchList(true)
  },

  // 场地卡片：进入详情。
  onVenueTap(e) {
    const id = e.currentTarget.dataset.id
    wx.navigateTo({ url: `/pages/venue-detail/index?id=${id}` })
  },

  // 找空间入口：切换 tabBar 页，并通过 globalData 一次性传递当前筛选条件。
  goFind() {
    const app = getApp()
    app.globalData.pendingVenueFilter = {
      category: this.data.activeCategory || '',
      keyword: (this.data.keyword || '').trim(),
    }
    wx.switchTab({ url: '/pages/venues/index' })
  },

  // AI 找位入口。
  goAiFind() {
    if (!wx.getStorageSync('zhiyue_token')) {
      wx.showToast({ title: '请先登录', icon: 'none' })
      setTimeout(() => wx.navigateTo({ url: '/pages/login/index' }), 600)
      return
    }
    wx.navigateTo({ url: '/pages/ai-find/index' })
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
