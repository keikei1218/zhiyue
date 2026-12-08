// 智约学生端 wx.request 请求封装
// 统一适配后端响应信封 {code, message, data}
function request(options) {
  const app = getApp()
  const baseUrl = app.globalData.apiBaseUrl || ''

  return new Promise((resolve, reject) => {
    // 注入 token（登录态持久化到 storage）
    const token = wx.getStorageSync('zhiyue_token')
    const header = {
      'Content-Type': 'application/json',
      ...(options.header || {}),
    }
    if (token) {
      header.Authorization = `Bearer ${token}`
    }

    wx.request({
      url: baseUrl + options.url,
      method: options.method || 'GET',
      data: options.data || {},
      header,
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

// 处理 401：清除登录态并跳转登录页（由调用方在捕获到 401 时调用）。
function handleUnauthorized() {
  wx.removeStorageSync('zhiyue_token')
  wx.removeStorageSync('zhiyue_user')
  const pages = getCurrentPages()
  const current = pages.length ? pages[pages.length - 1].route : ''
  if (current !== 'pages/login/index') {
    wx.reLaunch({ url: '/pages/login/index' })
  }
}

module.exports = {
  request,
  handleUnauthorized,
  get: (url, data) => request({ url, method: 'GET', data }),
  post: (url, data) => request({ url, method: 'POST', data }),
}
