// 智约管理后台 Axios 请求封装
// 统一适配后端响应信封 {code, message, data}
// 后端约定：code === 0 表示成功，其余为错误；HTTP 状态码与业务 code 并行。
import axios from 'axios'

const instance = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '',
  timeout: 10000,
})

// 请求拦截：预留 token 注入（暂不接入真实登录认证，第二阶段 M1 再启用）
instance.interceptors.request.use((config) => {
  const token = localStorage.getItem('zhiyue_token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// 响应拦截：解包统一信封，业务错误统一抛出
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
