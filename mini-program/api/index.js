// 智约学生端 API 封装
const { get, post } = require('../utils/request')

// 登录
const login = (data) => post('/api/auth/login', data)

// 当前用户信息
const getCurrentUser = () => get('/api/users/me')

// 健康检查（联调用）
const getHealth = () => get('/api/health')

// S4-2-2 空档查询（公开只读，无需登录）。
// equipment 为可重复参数：wx.request 不会把数组展开成后端期望的重复 query，
// 因此这里手工拼 query string，保证多值筛选与后端 FastAPI list[str] 对齐。
const buildAvailableQuery = (params) => {
  const parts = []
  const append = (key, value) => {
    if (value === undefined || value === null || value === '') return
    parts.push(`${encodeURIComponent(key)}=${encodeURIComponent(value)}`)
  }
  append('date', params.date)
  append('capacity_min', params.capacityMin)
  append('page', params.page)
  append('page_size', params.pageSize)
  ;(params.equipment || []).forEach((code) => append('equipment', code))
  return parts.join('&')
}

// params: { date, capacityMin, equipment: string[], page, pageSize }
// 第一版不传 start_time / end_time。
const getAvailableVenues = (params) => get(`/api/venues/available?${buildAvailableQuery(params || {})}`)

// S7 学生端场地公开列表（只返回已发布且启用场地）。
// params: { category, keyword, capacityMin, equipment: string[], page, pageSize }
const getVenues = (params) => {
  const parts = []
  const append = (key, value) => {
    if (value === undefined || value === null || value === '') return
    parts.push(`${encodeURIComponent(key)}=${encodeURIComponent(value)}`)
  }
  append('category', (params || {}).category)
  append('keyword', (params || {}).keyword)
  append('capacity_min', (params || {}).capacityMin)
  append('page', (params || {}).page)
  append('page_size', (params || {}).pageSize)
  ;((params || {}).equipment || []).forEach((code) => append('equipment', code))
  return get(`/api/venues?${parts.join('&')}`)
}

// S7 场地受控分类列表：{ items: [{ code, label }] }
const getVenueCategories = () => get('/api/venues/categories')

// S7 学生端场地详情（含 weekly_hours；返回展示字段与中文映射）。
const getVenueDetail = (venueId) => get(`/api/venues/${venueId}`)

// S4-3-3 预约创建：身份由后端从 Token 解析，前端不传 user_id。
// data: { venue_id, start_at, end_at, expected_participants?, activity_type?,
//         has_external_participants?, requested_equipment? }
// 时间格式固定 YYYY-MM-DDTHH:mm:ss（北京时间），禁止 toISOString()。
const createBooking = (data) => post('/api/bookings', data)

// S4-4 本人预约列表：身份由后端从 Token 解析，前端不传 user_id。
// params: { status?, page, pageSize }；status 为七种正式状态之一，可选。
const getMyBookings = (params) => {
  const parts = []
  const append = (key, value) => {
    if (value === undefined || value === null || value === '') return
    parts.push(`${encodeURIComponent(key)}=${encodeURIComponent(value)}`)
  }
  append('status', (params || {}).status)
  append('page', (params || {}).page)
  append('page_size', (params || {}).pageSize)
  return get(`/api/bookings?${parts.join('&')}`)
}

// S4-4 本人预约详情：身份由后端从 Token 解析，前端不传 user_id。
const getMyBookingDetail = (bookingId) => get(`/api/bookings/${bookingId}`)

// S4-5 取消本人预约：仅 PENDING_APPROVAL / PENDING_CHECKIN 且未开始可取消。
// 返回 { id, status, credit_deduction }；扣分由后端按 C-08 判定，前端不自行计算。
const cancelBooking = (bookingId) => post(`/api/bookings/${bookingId}/cancel`)

// S4-5 提前结束本人预约：仅 CHECKED_IN 可提前结束。
// 返回 { id, status, actual_end_at, credit_added }；实际结束时间由后端确定。
const finishBooking = (bookingId) => post(`/api/bookings/${bookingId}/finish`)

// S5-1 扫码签到本人预约：仅 PENDING_CHECKIN 可签到。
// data: { venue_id, qr_token }；身份由后端从 Token 解析，前端不传 user_id。
// 返回 { id, status, check_in_at }；签到时间由后端确定。
const checkinBooking = (bookingId, data) => post(`/api/bookings/${bookingId}/checkin`, data)

// 数字码签到本人预约（签到双通道：数字码备用入口）：仅 PENDING_CHECKIN 可签到。
// data: { venue_id, code }；身份由后端从 Token 解析，前端不传 user_id。
// 返回 { id, status, check_in_at }；数字码由后端校验（场地/有效期/错误次数/重复使用）。
const checkinByNumericCode = (bookingId, data) => post(`/api/bookings/${bookingId}/checkin/numeric`, data)

// S6-4 我的信用概览：{ credit_score, suspended, suspended_until, no_show_count }
const getCreditSummary = () => get('/api/users/me/credit')

// S6-4 我的积分流水：params { page, pageSize } -> { items, total, page, page_size }
const getCreditRecords = (params) => {
  const parts = []
  const append = (key, value) => {
    if (value === undefined || value === null || value === '') return
    parts.push(`${encodeURIComponent(key)}=${encodeURIComponent(value)}`)
  }
  append('page', (params || {}).page)
  append('page_size', (params || {}).pageSize)
  return get(`/api/users/me/credit-records?${parts.join('&')}`)
}

// S6-3 学生提交申诉：bookingId 在路径，data { reason }
const submitAppeal = (bookingId, data) => post(`/api/bookings/${bookingId}/appeal`, data)

// S6-3 学生本人申诉列表：params { page, pageSize }
const getMyAppeals = (params) => {
  const parts = []
  const append = (key, value) => {
    if (value === undefined || value === null || value === '') return
    parts.push(`${encodeURIComponent(key)}=${encodeURIComponent(value)}`)
  }
  append('page', (params || {}).page)
  append('page_size', (params || {}).pageSize)
  return get(`/api/appeals/my?${parts.join('&')}`)
}

// 7-D AI 自然语言找位：data { query }
const aiFindVenues = (query) => post('/api/ai/find', { query })

module.exports = {
  login,
  getCurrentUser,
  getHealth,
  getAvailableVenues,
  getVenues,
  getVenueCategories,
  getVenueDetail,
  createBooking,
  getMyBookings,
  getMyBookingDetail,
  cancelBooking,
  finishBooking,
  checkinBooking,
  checkinByNumericCode,
  getCreditSummary,
  getCreditRecords,
  submitAppeal,
  getMyAppeals,
  aiFindVenues,
}
