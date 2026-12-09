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

module.exports = {
  login,
  getCurrentUser,
  getHealth,
  getAvailableVenues,
}
