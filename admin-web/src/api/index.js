// 智约管理后台 API 封装：统一从 request 实例发起请求
import request from '../utils/request'

// 登录接口（占位，暂不接入真实认证；M1 阶段实现）
export function login(data) {
  return request.post('/api/auth/login', data)
}

// 当前用户信息
export function getCurrentUser() {
  return request.get('/api/users/me')
}

// 健康检查（联调用）
export function getHealth() {
  return request.get('/api/health')
}

// ============ 用户管理（API_CONTRACT_V1 9.2） ============
export function listUsers(params) { return request.get('/api/admin/users', { params }) }
export function getAdminUser(id) { return request.get(`/api/admin/users/${id}`) }
export function updateUserRole(id, data) { return request.patch(`/api/admin/users/${id}/role`, data) }
export function suspendUser(id, data) { return request.post(`/api/admin/users/${id}/suspend`, data) }

// ============ 利用率统计与审计日志（API_CONTRACT_V1 10） ============
export function getUtilizationStats(params) { return request.get('/api/admin/stats/utilization', { params }) }
export function listAuditLogs(params) { return request.get('/api/admin/audit-logs', { params }) }

// ============ 场地管理（S3-2） ============

// 公开场地详情（含 weekly_hours，全角色可读；S3-6 详情聚合数据源）
export function getVenue(id) {
  return request.get(`/api/venues/${id}`)
}

// 管理端场地列表（分页 + 关键词 + 状态筛选，items 含 weekly_hours）
export function listVenues(params) {
  return request.get('/api/admin/venues', { params })
}

// 新增场地
export function createVenue(data) {
  return request.post('/api/admin/venues', data)
}

// 编辑场地
export function updateVenue(id, data) {
  return request.put(`/api/admin/venues/${id}`, data)
}

// 启用/停用场地
export function changeVenueStatus(id, status) {
  return request.patch(`/api/admin/venues/${id}/status`, { status })
}

// ============ 开放时间管理（S3-3） ============

// 查询场地开放时间
export function getVenueHours(id) {
  return request.get(`/api/admin/venues/${id}/hours`)
}

// 整体替换场地开放时间
export function replaceVenueHours(id, hours) {
  return request.put(`/api/admin/venues/${id}/hours`, { hours })
}

// ============ 维护窗口管理（S3-4） ============

// 查询场地维护窗口记录
export function listVenueMaintenance(id) {
  return request.get(`/api/admin/venues/${id}/maintenance`)
}

// 创建维护窗口（返回维护窗口 + affected_bookings）
export function createVenueMaintenance(id, data) {
  return request.post(`/api/admin/venues/${id}/maintenance`, data)
}

// ============ 特殊预约条件（S3-5） ============

// 查询场地特殊预约条件
export function getVenueSpecialRules(id) {
  return request.get(`/api/admin/venues/${id}/special-rules`)
}

// 整体替换场地特殊预约条件
export function replaceVenueSpecialRules(id, rules) {
  return request.put(`/api/admin/venues/${id}/special-rules`, { rules })
}

// ============ 场地发布/下架（阶段七 7-C） ============

// 发布/下架场地（publication_status: PUBLISHED / DRAFT / DISABLED）
export function changeVenuePublication(id, publicationStatus) {
  return request.patch(`/api/admin/venues/${id}/publication`, { publication_status: publicationStatus })
}

// ============ 预约审批（S4-6 / 7-C） ============

// 待审批预约列表
export function listPendingBookings(params) {
  return request.get('/api/admin/bookings/pending', { params })
}

// 审批预约（decision: APPROVE / REJECT）
export function approveBooking(id, data) {
  return request.post(`/api/admin/bookings/${id}/approve`, data)
}

// ============ 爽约名单（阶段七 7-C） ============

// 爽约名单（只读，分页）
export function listNoShows(params) {
  return request.get('/api/admin/no-shows', { params })
}

// ============ 申诉审核（S6 / 7-C） ============

// 管理员申诉列表（可按状态筛选）
export function listAppeals(params) {
  return request.get('/api/admin/appeals', { params })
}

// 管理员待审核申诉列表
export function listPendingAppeals(params) {
  return request.get('/api/admin/appeals/pending', { params })
}

// 管理员申诉详情
export function getAppeal(id) {
  return request.get(`/api/admin/appeals/${id}`)
}

// 审核申诉（decision: APPROVE / REJECT）
export function reviewAppeal(id, data) {
  return request.post(`/api/admin/appeals/${id}/review`, data)
}

// ============ 文件上传（阶段七 7-E） ============

// 上传图片（返回 object_key / url / file_type / file_size）
export function uploadImage(formData) {
  return request.post('/api/uploads/images', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
}
