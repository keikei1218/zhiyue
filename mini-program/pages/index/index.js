// 智约学生端首页 — ZHiyue Doodle Campus 奶油手绘校园风
// 品牌区 + 双猪欢迎插画 + 搜索 + AI找位横幅 + 分类 + 真实场地卡片
// 数据来自真实后端 API（getVenues / getVenueCategories），不写死、不编造。
//
// 本轮视觉升级：奶油白背景 + 酒红/浅蓝撞色 + 双猪 IP + 手绘装饰
// 业务逻辑完全保留：分类/搜索仍在本页真实调用 getVenues。
const { getVenues, getVenueCategories, getHealth } = require('../../api/index')
const { categoryText, categoryIcon } = require('../../utils/dict')
const { mascot, decoration } = require('../../utils/mascot')
const { icon } = require('../../utils/icons')

// 首页分类固定包含「全部」+ 受控分类枚举（与后端 VENUE_CATEGORIES 一致）。
const HOME_CATEGORY_TEMPLATE = [
  { code: '', label: '全部', icon: '', bg: '#FAD9D9' },
  { code: 'STUDY_ROOM', label: '自习空间', icon: '', bg: '#E4F0F8' },
  { code: 'GROUP_ROOM', label: '小组研讨室', icon: '', bg: '#FAD9D9' },
  { code: 'ACTIVITY_ROOM', label: '活动空间', icon: '', bg: '#E4F0F8' },
  { code: 'CLASSROOM', label: '普通教室', icon: '', bg: '#F7E2C2' },
  { code: 'OTHER', label: '其他场地', icon: '', bg: '#FAD9D9' },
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
    // —— 品牌素材 ——
    mascotWelcome: mascot('pigWelcome'),
    mascotMagnifier: mascot('pigMagnifier'),
    mascotAvatar: mascot('pigAvatar'),
    decSparkle: decoration('sparkle'),
    decWave: decoration('wave'),
    decBrush: decoration('brushStroke'),
    iconBell: icon('bell', '#653D30'),
    iconSearch: icon('search', '#653D30'),
    iconChevron: icon('chevronRight', '#653D30'),
    iconHome: icon('home', '#B8303A'),
    iconFind: icon('search', '#B8A595'),
    iconProfile: mascot('pigAvatar'),
  },

  _requestSeq: 0,

  onLoad() {
    this.checkHealth()
    this.fetchCategories()
    this.fetchList(true)
  },

  onShow() {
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

  fetchCategories() {
    return getVenueCategories()
      .then((data) => {
        const bgMap = {
          STUDY_ROOM: '#E4F0F8',
          GROUP_ROOM: '#FAD9D9',
          ACTIVITY_ROOM: '#E4F0F8',
          CLASSROOM: '#F7E2C2',
          OTHER: '#FAD9D9',
        }
        const all = [{ code: '', label: '全部', icon: '', bg: '#FAD9D9' }]
        const list = (data.items || []).map((c) => ({
          code: c.code,
          label: c.label || categoryText(c.code),
          icon: categoryIcon(c.code),
          bg: bgMap[c.code] || '#FAD9D9',
        }))
        this.setData({ categories: all.concat(list) })
      })
      .catch(() => {
        const fallback = HOME_CATEGORY_TEMPLATE.map((c) => ({
          ...c,
          icon: c.code ? categoryIcon(c.code) : '',
        }))
        this.setData({ categories: fallback })
      })
  },

  fetchList(reset) {
    const seq = ++this._requestSeq
    this.setData({ loading: true, errorMsg: '' })

    return getVenues({
      category: this.data.activeCategory,
      keyword: (this.data.keyword || '').trim(),
      page: 1,
      pageSize: 100,
    })
      .then((data) => {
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

  onRetry() {
    this.fetchList(true)
  },

  onSearch() {
    this.fetchList(true)
  },

  onCategoryTap(e) {
    const code = e.currentTarget.dataset.code || ''
    if (code === this.data.activeCategory) return
    this.setData({ activeCategory: code })
    this.fetchList(true)
  },

  onVenueTap(e) {
    const id = e.currentTarget.dataset.id
    wx.navigateTo({ url: `/pages/venue-detail/index?id=${id}` })
  },

  goFind() {
    const app = getApp()
    app.globalData.pendingVenueFilter = {
      category: this.data.activeCategory || '',
      keyword: (this.data.keyword || '').trim(),
    }
    wx.switchTab({ url: '/pages/venues/index' })
  },

  goAiFind() {
    if (!wx.getStorageSync('zhiyue_token')) {
      wx.showToast({ title: '请先登录', icon: 'none' })
      setTimeout(() => wx.navigateTo({ url: '/pages/login/index' }), 600)
      return
    }
    wx.navigateTo({ url: '/pages/ai-find/index' })
  },

  goCredit() {
    if (!wx.getStorageSync('zhiyue_token')) {
      wx.showToast({ title: '请先登录', icon: 'none' })
      setTimeout(() => wx.navigateTo({ url: '/pages/login/index' }), 600)
      return
    }
    wx.navigateTo({ url: '/pages/credit/index' })
  },

  goAppeals() {
    if (!wx.getStorageSync('zhiyue_token')) {
      wx.showToast({ title: '请先登录', icon: 'none' })
      setTimeout(() => wx.navigateTo({ url: '/pages/login/index' }), 600)
      return
    }
    wx.navigateTo({ url: '/pages/appeals/index' })
  },

  // 通知（占位，后续接消息中心）
  onBellTap() {
    wx.showToast({ title: '暂无新消息', icon: 'none' })
  },
})
