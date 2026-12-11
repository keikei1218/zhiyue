// 智约学生端：场地空档查询（S4-2-3）
// 复用 utils/request.js（统一信封、token 注入、401 处理）与 api/index.js 的封装。
// 前端只展示后端返回的 slots，不自行计算可预约时段；
// 时间一律按后端北京时间字符串原样切片展示，不使用 toISOString()、不做二次时区转换。
const { getAvailableVenues } = require('../../api/index')
const { handleUnauthorized } = require('../../utils/request')

// 选项语义：配置了「启用中的特殊设备审批条件」= 使用该类设备需审批，
// 绝不代表场地已经配备设备（文案必须保持这一口径）。
const EQUIPMENT_OPTIONS = [
  { code: 'PROFESSIONAL_AUDIO', label: '专业音响', checked: false },
  { code: 'MULTIPLE_WIRELESS_MICROPHONES', label: '多套无线麦克风', checked: false },
  { code: 'SPECIAL_SEATING_LAYOUT', label: '特殊桌椅布置', checked: false },
  { code: 'EXTRA_EQUIPMENT', label: '额外设备借用', checked: false },
]

// 按设备本地墙钟日历取 YYYY-MM-DD；不做 UTC 转换、不调用 toISOString()。
const formatLocalDate = (d) => {
  const pad = (n) => (n < 10 ? `0${n}` : String(n))
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}
const addDays = (d, n) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n)

// 后端字段 -> 展示字段：时间字符串只做切片，不 new Date()、不转换时区。
const normalizeItem = (item) => {
  const hint = item.rule_hint || {}
  return {
    ...item,
    // 阶段七：使用后端返回的可读名称（display_name 优先），不再展示内部编码。
    name: item.display_name || item.name,
    capacityText: item.capacity === null || item.capacity === undefined ? '未配置' : String(item.capacity),
    slotRows: (item.slots || []).map((s) => ({
      start: s.start_at.slice(11, 16),
      end: s.end_at.slice(11, 16),
      // 保留后端原始北京时间字符串，供预约页原样提交，不做 Date 转换。
      startAt: s.start_at,
      endAt: s.end_at,
    })),
    ruleLabel: (hint.rule_types || []).length ? '含特殊预约审批条件' : '',
  }
}

Page({
  data: {
    minDate: '',
    maxDate: '',
    date: '',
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
    queryWindow: null,
    focusVenueId: null, // 从详情页进入时置顶的场地 id
  },

  onLoad(options) {
    const today = new Date()
    this.setData({
      minDate: formatLocalDate(today),
      // 72 小时滚动窗口（含两端）：today+3 的 00:00 必定不晚于 now+72h。
      maxDate: formatLocalDate(addDays(today, 3)),
      date: formatLocalDate(addDays(today, 1)),
      focusVenueId: options && options.venue_id ? Number(options.venue_id) : null,
    })
    this.fetchList(true)
  },

  onPullDownRefresh() {
    Promise.resolve(this.fetchList(true)).then(() => wx.stopPullDownRefresh())
  },

  onDateChange(e) {
    this.setData({ date: e.detail.value })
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

  fetchList(reset) {
    if (this.data.loading) return Promise.resolve()
    const page = reset ? 1 : this.data.page + 1
    const equipment = this.data.equipmentOptions.filter((o) => o.checked).map((o) => o.code)
    this.setData({ loading: true, errorMsg: '' })

    return getAvailableVenues({
      date: this.data.date,
      capacityMin: this.data.capacityApplied,
      equipment,
      page,
      pageSize: this.data.pageSize,
    })
      .then((data) => {
        let rows = (reset ? [] : this.data.items).concat((data.items || []).map(normalizeItem))
        // 从详情页进入时，把目标场地排最前（仅前端排序，不改后端算法）。
        if (reset && this.data.focusVenueId) {
          const fid = this.data.focusVenueId
          rows = rows.slice().sort((a, b) => {
            const ai = a.venue_id === fid ? 0 : 1
            const bi = b.venue_id === fid ? 0 : 1
            return ai - bi
          })
        }
        const total = data.total || 0
        const patch = {
          items: rows,
          total,
          page,
          hasMore: rows.length < total,
          queryWindow: data.window || null,
          loading: false,
        }
        // 用后端返回的北京时间字符串校正日期可选范围（只取日期部分拼本地日历，
        // 不做 UTC 转换），避免设备时区不是 UTC+8 时与 72 小时窗口错位。
        const serverDate = ((data.window && data.window.now) || '').slice(0, 10)
        if (/^\d{4}-\d{2}-\d{2}$/.test(serverDate)) {
          const parts = serverDate.split('-').map(Number)
          const anchor = new Date(parts[0], parts[1] - 1, parts[2])
          patch.minDate = formatLocalDate(anchor)
          patch.maxDate = formatLocalDate(addDays(anchor, 3))
        }
        this.setData(patch)
      })
      .catch((err) => {
        if (err && err.httpStatus === 401) {
          handleUnauthorized()
          this.setData({ loading: false })
          return
        }
        let msg = (err && err.message) || '加载失败，请稍后重试'
        if (err && err.code === 30005) {
          msg = '查询日期超出 72 小时可预约范围，请重新选择日期'
        }
        this.setData({ loading: false, errorMsg: msg })
        if (reset) this.setData({ items: [], total: 0, hasMore: false })
      })
  },

  loadMore() {
    if (!this.data.hasMore || this.data.loading) return
    this.fetchList(false)
  },

  retry() {
    this.fetchList(true)
  },

  // S4-3-3：从空档时段进入预约表单。
  // 只传场地 / 时段 / 容量 / 启用规则类型，不传 user_id（身份由后端从 Token 取）。
  onBookSlot(e) {
    const venueIndex = Number(e.currentTarget.dataset.venue)
    const slotIndex = Number(e.currentTarget.dataset.slot)
    const venue = this.data.items[venueIndex]
    if (!venue) return
    const slot = venue.slotRows[slotIndex]
    if (!slot) return

    if (!wx.getStorageSync('zhiyue_token')) {
      wx.showToast({ title: '请先登录后再预约', icon: 'none' })
      setTimeout(() => {
        wx.navigateTo({ url: '/pages/login/index' })
      }, 600)
      return
    }

    const ruleTypes = ((venue.rule_hint || {}).rule_types || []).join(',')
    const capacity = venue.capacity === null || venue.capacity === undefined ? '' : String(venue.capacity)
    const query = [
      `venue_id=${venue.venue_id}`,
      `venue_name=${encodeURIComponent(venue.name)}`,
      `start_at=${encodeURIComponent(slot.startAt)}`,
      `end_at=${encodeURIComponent(slot.endAt)}`,
      `capacity=${capacity}`,
      `rules=${encodeURIComponent(ruleTypes)}`,
    ].join('&')
    wx.navigateTo({ url: `/pages/booking-create/index?${query}` })
  },
})
