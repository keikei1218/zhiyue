// 智约学生端：找空间（场地列表，阶段七）
// 分类筛选 + 关键词搜索 + 容量筛选 + 真实场地卡片，数据来自 GET /api/venues。
// 只展示已发布且启用的场地，所有分类/设备使用中文映射，不泄露技术枚举。
const { getVenues, getVenueCategories } = require('../../api/index')
const { categoryText, categoryIcon, equipmentText } = require('../../utils/dict')

// 场地「已配备设备」筛选（与后端 venue_catalog 受控枚举一致，非特殊审批设备）。
const EQUIPMENT_OPTIONS = [
  { code: 'PROJECTOR', label: '投影仪', checked: false },
  { code: 'WHITEBOARD', label: '白板', checked: false },
  { code: 'WIFI', label: '无线网络', checked: false },
  { code: 'AIR_CONDITIONER', label: '空调', checked: false },
  { code: 'COMPUTER', label: '电脑终端', checked: false },
  { code: 'POWER_OUTLET', label: '电源插座', checked: false },
]

Page({
  data: {
    categories: [],
    activeCategory: '',
    keyword: '',
    capacityInput: '',
    capacityApplied: '',
    equipmentOptions: EQUIPMENT_OPTIONS,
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
    // 从首页进入时携带 category / keyword。
    if (options && options.category) this.setData({ activeCategory: options.category })
    if (options && options.keyword) this.setData({ keyword: options.keyword })
    this.fetchCategories()
    this.fetchList(true)
  },

  onPullDownRefresh() {
    Promise.resolve(this.fetchList(true)).then(() => wx.stopPullDownRefresh())
  },

  onReachBottom() {
    this.loadMore()
  },

  // 分类筛选（真实受控分类 + 「全部」）。
  fetchCategories() {
    return getVenueCategories()
      .then((data) => {
        const all = [{ code: '', label: '全部' }]
        const list = (data.items || []).map((c) => ({
          code: c.code,
          label: c.label || categoryText(c.code),
        }))
        this.setData({ categories: all.concat(list) })
      })
      .catch(() => {
        const all = [{ code: '', label: '全部' }]
        const fallback = [
          { code: 'STUDY_ROOM', label: '自习空间' },
          { code: 'GROUP_ROOM', label: '小组研讨室' },
          { code: 'ACTIVITY_ROOM', label: '活动空间' },
          { code: 'CLASSROOM', label: '普通教室' },
          { code: 'OTHER', label: '其他场地' },
        ]
        this.setData({ categories: all.concat(fallback) })
      })
  },

  onCategoryTap(e) {
    const code = e.currentTarget.dataset.code
    if (code === this.data.activeCategory) return
    this.setData({ activeCategory: code })
    this.fetchList(true)
  },

  onKeywordInput(e) {
    this.setData({ keyword: e.detail.value })
  },

  onSearch() {
    this.fetchList(true)
  },

  onCapacityInput(e) {
    this.setData({ capacityInput: e.detail.value })
  },

  onCapacityConfirm() {
    this.setData({ capacityApplied: this.data.capacityInput })
    this.fetchList(true)
  },

  toggleEquipment(e) {
    const index = Number(e.currentTarget.dataset.index)
    const options = this.data.equipmentOptions.map((o, i) =>
      i === index ? { ...o, checked: !o.checked } : o
    )
    this.setData({ equipmentOptions: options })
    this.fetchList(true)
  },

  clearFilters() {
    this.setData({
      activeCategory: '',
      keyword: '',
      capacityInput: '',
      capacityApplied: '',
      equipmentOptions: EQUIPMENT_OPTIONS.map((o) => ({ ...o, checked: false })),
    })
    this.fetchList(true)
  },

  fetchList(reset) {
    if (this.data.loading) return Promise.resolve()
    const page = reset ? 1 : this.data.page + 1
    const equipment = this.data.equipmentOptions.filter((o) => o.checked).map((o) => o.code)
    this.setData({ loading: true, errorMsg: '' })

    return getVenues({
      category: this.data.activeCategory,
      keyword: this.data.keyword,
      capacityMin: this.data.capacityApplied,
      equipment,
      page,
      pageSize: this.data.pageSize,
    })
      .then((data) => {
        const rows = (reset ? [] : this.data.items).concat(
          (data.items || []).map((v) => ({
            id: v.id,
            name: v.display_name_label || v.display_name,
            categoryLabel: v.category_label || categoryText(v.category),
            icon: categoryIcon(v.category),
            building: v.building,
            floor: v.floor,
            roomLabel: v.room_label,
            location: v.location,
            capacity: v.capacity,
            capacityText:
              v.capacity === null || v.capacity === undefined ? '容量待定' : `可容纳 ${v.capacity} 人`,
            equipmentLabels: v.equipment_labels || [],
            imageUrl: v.image_url,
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
        this.setData({
          loading: false,
          errorMsg: (err && err.message) || '加载失败，请稍后重试',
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

  // 进入场地详情。
  onVenueTap(e) {
    const id = e.currentTarget.dataset.id
    wx.navigateTo({ url: `/pages/venue-detail/index?id=${id}` })
  },
})
