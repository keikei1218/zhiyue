// 智约学生端首页 — ZHiyue Doodle Campus 奶油手绘校园风
// 品牌区 + 双猪欢迎插画 + 搜索 + AI找位横幅 + 分类 + 真实场地卡片
// 数据来自真实后端 API（getVenues / getVenueCategories），不写死、不编造。
//
// 品牌素材使用 assets/ 目录下的真实 PNG（用户提供），不再使用自创 SVG。
// 业务逻辑完全保留：分类/搜索仍在本页真实调用 getVenues。
const { getVenues, getVenueCategories, getHealth } = require('../../api/index')
const { categoryText } = require('../../utils/dict')
const { icon } = require('../../utils/icons')

// 名称缺少面向学生的 display_name 时，不把内部测试编码当场地名展示。
const INTERNAL_TEST_NAME = /^(?:S\d+T?_|PTEST_|TEST_|AUTO_|E2E_)/i

// —— 品牌素材路径（用户提供真实 PNG）——
const ASSET = {
  logo: '/assets/mascot/logo.png',
  readingDuo: '/assets/mascot/reading_duo.png',
  aiSearch: '/assets/mascot/ai_search.png',
}

// 分类图标 PNG 路径映射（保留彩色圆角底的原始素材）
const CATEGORY_ICON = {
  STUDY_ROOM: '/assets/category/study.png',
  GROUP_ROOM: '/assets/category/meeting.png',
  ACTIVITY_ROOM: '/assets/category/activity.png',
  CLASSROOM: '/assets/category/classroom.png',
  OTHER: '/assets/category/other.png',
}

// 场地卡片图标 PNG 路径映射（按场地类型匹配）
const VENUE_ICON = {
  STUDY_ROOM: '/assets/icons/book.png',
  GROUP_ROOM: '/assets/icons/people.png',
  ACTIVITY_ROOM: '/assets/category/activity.png',
  CLASSROOM: '/assets/icons/classroom_furniture.png',
  OTHER: '/assets/category/other.png',
}

// 首页分类固定包含「全部」+ 受控分类枚举（与后端 VENUE_CATEGORIES 一致）。
const HOME_CATEGORY_TEMPLATE = [
  { code: '', label: '全部', icon: '', bg: '#FAD9D9' },
  { code: 'STUDY_ROOM', label: '自习空间', icon: CATEGORY_ICON.STUDY_ROOM, bg: '#E4F0F8' },
  { code: 'GROUP_ROOM', label: '小组研讨室', icon: CATEGORY_ICON.GROUP_ROOM, bg: '#FAD9D9' },
  { code: 'ACTIVITY_ROOM', label: '活动空间', icon: CATEGORY_ICON.ACTIVITY_ROOM, bg: '#E4F0F8' },
  { code: 'CLASSROOM', label: '普通教室', icon: CATEGORY_ICON.CLASSROOM, bg: '#F7E2C2' },
  { code: 'OTHER', label: '其他场地', icon: CATEGORY_ICON.OTHER, bg: '#FAD9D9' },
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
    // —— 品牌素材（真实 PNG）——
    brandLogo: ASSET.logo,
    heroIllustration: ASSET.readingDuo,
    aiSearchImg: ASSET.aiSearch,
    loadingImg: ASSET.logo,
    // —— 功能图标（保留 SVG data URI，无对应 PNG 素材）——
    iconBell: icon('bell', '#653D30'),
    iconSearch: icon('search', '#653D30'),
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
          icon: CATEGORY_ICON[c.code] || '',
          bg: bgMap[c.code] || '#FAD9D9',
        }))
        this.setData({ categories: all.concat(list) })
      })
      .catch(() => {
        const fallback = HOME_CATEGORY_TEMPLATE.map((c) => ({ ...c }))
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
        const rows = (data.items || [])
          .filter((v) => {
            const displayName = (v.display_name_label || v.display_name || '').trim()
            const internalName = (v.name || '').trim()
            return displayName ? !INTERNAL_TEST_NAME.test(displayName) : !INTERNAL_TEST_NAME.test(internalName)
          })
          .map((v) => ({
            id: v.id,
            name: (v.display_name_label || v.display_name || '').trim(),
            categoryLabel: v.category_label || categoryText(v.category),
            icon: VENUE_ICON[v.category] || CATEGORY_ICON[v.category] || '',
            building: v.building,
            floor: v.floor,
            roomLabel: v.room_label,
            location: v.location,
            capacity: v.capacity,
            capacityText: v.capacity === null || v.capacity === undefined ? '容量待定' : `可容纳 ${v.capacity} 人`,
            equipmentLabels: v.equipment_labels || [],
            imageUrl: v.image_url,
            imgFailed: false,
          }))
        this.setData({
          featuredVenues: rows,
          total: rows.length,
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

  // 场地真实图片加载失败 → 该卡片回退到类别图标（仅当前卡片，不影响其他卡片）。
  onVenueImageError(e) {
    const id = e.currentTarget.dataset.id
    const list = this.data.featuredVenues.map((v) =>
      String(v.id) === String(id) && !v.imgFailed ? { ...v, imgFailed: true } : v
    )
    this.setData({ featuredVenues: list })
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
