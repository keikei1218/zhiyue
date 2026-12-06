// 智约学生端 API 封装
import { get, post } from '../utils/request'

// 登录（占位，暂不接入真实认证）
export const login = (data) => post('/api/auth/login', data)

// 当前用户信息
export const getCurrentUser = () => get('/api/users/me')

// 健康检查（联调用）
export const getHealth = () => get('/api/health')
