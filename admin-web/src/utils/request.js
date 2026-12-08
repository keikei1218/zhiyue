// 智约管理后台 Axios 请求封装
// 统一适配后端响应信封 {code, message, data}
// 后端约定：code === 0 表示成功，其余为错误；HTTP 状态码与业务 code 并行。
import axios from 'axios'

const instance = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '',
  timeout: 10000,
})

// 401 处理：清除本地登录态并跳转登录页（避免循环依赖，不直接 import router）。
function handleUnauthorized() {
  localStorage.removeItem('zhiyue_token')
  localStorage.removeItem('zhiyue_user')
  // 避免重复跳转。
  if (window.location.pathname !== '/login') {
    window.location.href = '/login'
  }
}

// 请求拦截：注入 token（登录态持久化后，token 由 user store 写入 localStorage）
instance.interceptors.request.use((config) => {
  const token = localStorage.getItem('zhiyue_token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// 响应拦截：解包统一信封，业务错误统一抛出；401 统一清理登录态。
instance.interceptors.response.use(
  (response) => {
    const body = response.data
    // 兼容后端统一信封；若响应非信封结构则原样返回
    if (body && typeof body === 'object' && 'code' in body) {
      if (body.code === 0) {
        return body.data
      }
      const err = new Error(body.message || '请求失败')
      err.code = body.code
      err.httpStatus = response.status
      throw err
    }
    return body
  },
  (error) => {
    // HTTP 层错误（401/403/422/500 等），后端同时返回统一信封
    const resp = error.response
    if (resp && resp.status === 401) {
      // 认证失效（token 缺失/无效/过期/账号停用）：清除登录态并跳转登录页。
      handleUnauthorized()
    }
    if (resp && resp.data && typeof resp.data === 'object' && 'code' in resp.data) {
      const err = new Error(resp.data.message || '请求失败')
      err.code = resp.data.code
      err.httpStatus = resp.status
      err.data = resp.data.data
      return Promise.reject(err)
    }
    return Promise.reject(error)
  },
)

export default instance
