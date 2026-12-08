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
