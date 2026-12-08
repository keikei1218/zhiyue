// 智约学生端 wx.request 请求封装
// 统一适配后端响应信封 {code, message, data}
function request(options) {
  const app = getApp()
  const baseUrl = app.globalData.apiBaseUrl || ''

  return new Promise((resolve, reject) => {
    wx.request({
      url: baseUrl + options.url,
      method: options.method || 'GET',
      data: options.data || {},
      header: {
        'Content-Type': 'application/json',
        // 预留 token 注入，暂不接入真实认证
        ...(options.header || {}),
      },
      success(res) {
        const body = res.data
        // 兼容后端统一信封
        if (body && typeof body === 'object' && 'code' in body) {
          if (body.code === 0) {
            resolve(body.data)
          } else {
            const err = new Error(body.message || '请求失败')
            err.code = body.code
            err.httpStatus = res.statusCode
            reject(err)
          }
        } else {
          resolve(body)
        }
      },
      fail(err) {
        reject(err)
      },
    })
  })
}

export const get = (url, data) => request({ url, method: 'GET', data })
export const post = (url, data) => request({ url, method: 'POST', data })

export default request
