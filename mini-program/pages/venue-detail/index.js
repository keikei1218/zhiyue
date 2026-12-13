// 智约学生端：场地详情（阶段七）
// 完整展示场地可读信息（名称/分类/位置/容量/设备/简介/开放时间），
// 数据来自 GET /api/venues/{id}，全部中文映射，不展示内部技术字段。
// 「查看可预约时段」携带 venue_id 进入既有空档查询，复用原算法。
const { getVenueDetail } = require('../../api/index')
const { categoryText, categoryIcon, equipmentText } = require('../../utils/dict')

// 星期 -> 中文。
const WEEKDAY_TEXT = ['周一', '周二', '周三', '周四', '周五', '周六', '周日']

Page({
  data: {
    id: 0,
    loading: true,
    errorMsg: '',
    venue: null,
    imageFailed: false,
  },

  onLoad(options) {
    const id = Number(options.id) || 0
    this.setData({ id })
    this.fetchDetail()
  },

  fetchDetail() {
    this.setData({ loading: true, errorMsg: '', imageFailed: false })
    getVenueDetail(this.data.id)
      .then((data) => {
        this.setData({ loading: false, venue: this.normalize(data) })
      })
      .catch((err) => {
        let msg = (err && err.message) || '加载失败，请稍后重试'
        if (err && err.httpStatus === 404) msg = '场地不存在或未公开'
        this.setData({ loading: false, errorMsg: msg })
      })
  },

  // 场地真实图片加载失败 → 详情页头部回退到类别图标（独立状态，不影响其他页面）。
  onImageError() {
    if (this.data.imageFailed) return
    this.setData({ imageFailed: true })
  },

  normalize(data) {
    // 可读名称：display_name 优先，回退 name。
    const name = data.display_name_label || data.display_name || data.name
    const equipmentLabels = data.equipment_labels || (data.equipment || []).map(equipmentText)
    const weeklyHours = (data.weekly_hours || []).map((h) => {
      const day = h.weekday === null || h.weekday === undefined ? '每天' : WEEKDAY_TEXT[h.weekday] || h.weekday
      return { day, time: `${h.open_time} - ${h.close_time}` }
    })

    return {
      id: data.id,
      name,
      categoryLabel: data.category_label || categoryText(data.category),
      icon: categoryIcon(data.category),
      building: data.building,
      floor: data.floor,
      roomLabel: data.room_label,
      location: data.location,
      capacity: data.capacity,
      capacityText:
        data.capacity === null || data.capacity === undefined ? '容量待定' : `可容纳 ${data.capacity} 人`,
      equipmentLabels,
      description: data.description || '暂无简介',
      imageUrl: data.image_url,
      collegeName: data.college_name,
      weeklyHours,
    }
  },

  // 进入空档查询（复用原算法，携带 venue_id 供置顶）。
  goAvailability() {
    wx.navigateTo({ url: `/pages/availability/index?venue_id=${this.data.id}` })
  },

  onBack() {
    wx.navigateBack({ delta: 1 })
  },

  retry() {
    this.fetchDetail()
  },
})
