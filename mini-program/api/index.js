// 智约学生端 API 封装
const { get, post } = require('../utils/request')

// 登录
const login = (data) => post('/api/auth/login', data)

// 当前用户信息
const getCurrentUser = () => get('/api/users/me')

// 健康检查（联调用）
const getHealth = () => get('/api/health')

module.exports = {
  login,
  getCurrentUser,
  getHealth,
}
