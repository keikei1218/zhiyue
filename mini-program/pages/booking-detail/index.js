// 智约学生端：预约详情（S4-4 + S4-5 + S5-1 签到）
// 复用 utils/request.js 与 api/index.js；身份由后端从 Token 解析，前端不传 user_id。
// 只展示后端真实返回的字段，不伪造审批人 / 意见 / 信用分等信息；
// S4-5 新增：按状态展示「取消预约 / 提前结束」入口，二次确认 + 防重复提交；
// S5-1 新增：仅 PENDING_CHECKIN 展示「扫码签到（主）/ 数字签到（备）」双通道入口。
const { getMyBookingDetail, cancelBooking, finishBooking, checkinBooking, checkinByNumericCode } = require('../../api/index')
const { handleUnauthorized } = require('../../utils/request')

const STATUS_TEXT = {
  PENDING_APPROVAL: '待审批',
  PENDING_CHECKIN: '待签到',
  CHECKED_IN: '使用中',
  COMPLETED: '已完成',
  CANCELLED: '已取消',
  NO_SHOW: '爽约',
  REJECTED: '已拒绝',
}

const RULE_LABEL = {
  PARTICIPANTS_THRESHOLD: '人数阈值',
  ACTIVITY_TYPE: '活动类型',
  EXTERNAL_PARTICIPANTS: '校外人员',
  SPECIAL_EQUIPMENT: '特殊设备',
}

const ACTIVITY_LABEL = {
  ACADEMIC_LECTURE: '学术讲座',
  COMPETITION: '竞赛活动',
  COLLEGE_OFFICIAL_EVENT: '学院正式活动',
  CLUB_LARGE_EVENT: '社团大型活动',
}

const EQUIPMENT_LABEL = {
  PROFESSIONAL_AUDIO: '专业音响',
  MULTIPLE_WIRELESS_MICROPHONES: '多套无线麦克风',
  SPECIAL_SEATING_LAYOUT: '特殊桌椅布置',
  EXTRA_EQUIPMENT: '额外设备借用',
}

const sliceTime = (iso) => (iso ? `${iso.slice(0, 10)} ${iso.slice(11, 16)}` : '')

// 可取消状态：PENDING_APPROVAL / PENDING_CHECKIN。
const CANCELABLE_STATUS = ['PENDING_APPROVAL', 'PENDING_CHECKIN']
// 可提前结束状态：CHECKED_IN。
const FINISHABLE_STATUS = ['CHECKED_IN']
// 可签到状态：PENDING_CHECKIN。
const CHECKINABLE_STATUS = ['PENDING_CHECKIN']
// 可申诉状态：NO_SHOW（爽约）。
const APPEALABLE_STATUS = ['NO_SHOW']

Page({
  data: {
    id: 0,
    loading: true,
    errorMsg: '',
    booking: null,
    submitting: false,
    showNumericInput: false, // 数字码输入框显隐
    numericCode: '',         // 数字码内容
  },

  onLoad(options) {
    const id = Number(options.id) || 0
    this.setData({ id })
    this.fetchDetail()
  },

  fetchDetail() {
    this.setData({ loading: true, errorMsg: '' })
    getMyBookingDetail(this.data.id)
      .then((data) => {
        this.setData({ loading: false, booking: this.normalize(data) })
      })
      .catch((err) => {
        if (err && err.httpStatus === 401) {
          handleUnauthorized()
          this.setData({ loading: false })
          return
        }
        let msg = (err && err.message) || '加载失败，请稍后重试'
        if (err && err.httpStatus === 404) {
          msg = '预约不存在或无权查看'
        }
        this.setData({ loading: false, errorMsg: msg })
      })
  },

  normalize(data) {
    const matched = (data.matched_rules && data.matched_rules.matched) || []
    const rows = matched.map((m) => ({
      ruleLabel: RULE_LABEL[m.rule_type] || m.rule_type,
      reason: m.reason || '',
    }))
    const activityType = data.activity_type
    const equipment = (data.requested_equipment || []).map((code) => EQUIPMENT_LABEL[code] || code)

    const canCancel = CANCELABLE_STATUS.indexOf(data.status) >= 0
    const canFinish = FINISHABLE_STATUS.indexOf(data.status) >= 0
    const canCheckin = CHECKINABLE_STATUS.indexOf(data.status) >= 0
    const canAppeal = APPEALABLE_STATUS.indexOf(data.status) >= 0

    return {
      ...data,
      statusText: STATUS_TEXT[data.status] || data.status,
      dateText: (data.start_at || '').slice(0, 10),
      startText: (data.start_at || '').slice(11, 16),
      endText: (data.end_at || '').slice(11, 16),
      participantsText:
        data.expected_participants === null || data.expected_participants === undefined
          ? '未填写'
          : `${data.expected_participants} 人`,
      activityText: activityType ? ACTIVITY_LABEL[activityType] || activityType : '未填写',
      externalText:
        data.has_external_participants === null || data.has_external_participants === undefined
          ? '未填写'
          : data.has_external_participants
            ? '是'
            : '否',
      equipmentText: equipment.length ? equipment.join('、') : '无',
      ruleRows: rows,
      hasRules: rows.length > 0,
      createdText: sliceTime(data.created_at),
      checkInText: data.check_in_at ? sliceTime(data.check_in_at) : '',
      actualEndText: data.actual_end_at ? sliceTime(data.actual_end_at) : '',
      approvedText: data.approved_at ? sliceTime(data.approved_at) : '',
      canCancel,
      canFinish,
      canCheckin,
      canAppeal,
      // 展示后端返回的实际积分变动（不自行计算最终信用分）。
      creditDelta: data.credit_deduction !== null && data.credit_deduction !== undefined
        ? data.credit_deduction
        : null,
    }
  },

  // 取消预约：二次确认。
  onCancelTap() {
    if (this.data.submitting) return
    const booking = this.data.booking
    if (!booking || !booking.canCancel) return
    wx.showModal({
      title: '取消预约',
      content: '确定取消该预约吗？若距开始不足 30 分钟将扣除 5 积分。',
      confirmText: '确定取消',
      confirmColor: '#f56c6c',
      success: (res) => {
        if (res.confirm) this.doCancel()
      },
    })
  },

  doCancel() {
    this.setData({ submitting: true })
    cancelBooking(this.data.id)
      .then((data) => {
        const deduction = data.credit_deduction
        const tip = deduction < 0 ? `预约已取消，扣除 ${deduction} 积分` : '预约已取消'
        wx.showToast({ title: tip, icon: 'none' })
        // 刷新详情（状态已变为 CANCELLED，按钮消失）。
        this.setData({ submitting: false })
        this.fetchDetail()
      })
      .catch((err) => {
        this.setData({ submitting: false })
        if (err && err.httpStatus === 401) {
          handleUnauthorized()
          return
        }
        wx.showToast({ title: (err && err.message) || '取消失败', icon: 'none' })
      })
  },

  // 提前结束：二次确认。
  onFinishTap() {
    if (this.data.submitting) return
    const booking = this.data.booking
    if (!booking || !booking.canFinish) return
    wx.showModal({
      title: '提前结束',
      content: '确定提前结束该预约吗？提前结束后无法恢复，剩余时段将释放。',
      confirmText: '确定结束',
      confirmColor: '#2e7d32',
      success: (res) => {
        if (res.confirm) this.doFinish()
      },
    })
  },

  doFinish() {
    this.setData({ submitting: true })
    finishBooking(this.data.id)
      .then((data) => {
        const added = data.credit_added
        wx.showToast({ title: `预约已完成，奖励 ${added} 积分`, icon: 'none' })
        this.setData({ submitting: false })
        this.fetchDetail()
      })
      .catch((err) => {
        this.setData({ submitting: false })
        if (err && err.httpStatus === 401) {
          handleUnauthorized()
          return
        }
        wx.showToast({ title: (err && err.message) || '操作失败', icon: 'none' })
      })
  },

  // ===== S5-1 签到（双通道：扫码为主，数字码为备） =====

  // 扫码签到入口（主）：wx.scanCode 优先调起真机摄像头扫真实二维码。
  onCheckinTap() {
    if (this.data.submitting) return
    const booking = this.data.booking
    if (!booking || !booking.canCheckin) return

    wx.scanCode({
      onlyFromCamera: true,          // 优先真机摄像头，不跳相册选图
      scanType: ['qrCode'],
      success: (res) => {
        // 二维码内容约定为纯 token 或 JSON {token: "..."}。
        const token = this.parseQrToken(res.result)
        if (!token) {
          wx.showToast({ title: '二维码无效，请重试', icon: 'none' })
          return
        }
        this.doQrCheckin(token)
      },
      fail: (err) => {
        const errMsg = (err && err.errMsg) || ''
        if (errMsg.indexOf('cancel') >= 0) {
          // 用户主动取消扫码：轻提示，允许改用数字签到。
          wx.showToast({ title: '已取消扫码，可改用数字签到', icon: 'none' })
          return
        }
        if (errMsg.indexOf('auth') >= 0 || errMsg.indexOf('permission') >= 0) {
          // 摄像头权限被拒。
          wx.showModal({
            title: '无法使用摄像头',
            content: '摄像头权限被拒绝，可改用数字签到完成本次签到。',
            confirmText: '数字签到',
            cancelText: '取消',
            success: (res) => {
              if (res.confirm) this.onToggleNumeric()
            },
          })
          return
        }
        // 其他扫码失败（如设备无摄像头）。
        wx.showToast({ title: '扫码失败，可改用数字签到', icon: 'none' })
      },
    })
  },

  // 解析二维码内容：支持纯 token 或 JSON 包装。
  parseQrToken(raw) {
    if (!raw) return ''
    const s = String(raw).trim()
    if (!s) return ''
    // 尝试 JSON 解析
    if (s[0] === '{') {
      try {
        const obj = JSON.parse(s)
        return (obj && obj.token) || ''
      } catch (e) {
        return ''
      }
    }
    return s
  },

  // 显示/隐藏数字码输入框（备用签到方式）。
  onToggleNumeric() {
    this.setData({ showNumericInput: !this.data.showNumericInput, numericCode: '' })
  },

  onNumericCodeInput(e) {
    this.setData({ numericCode: e.detail.value })
  },

  // 提交数字签到（真实调用后端数字签到接口，不在前端判断正确性）。
  onNumericCodeSubmit() {
    if (this.data.submitting) return
    const booking = this.data.booking
    const code = (this.data.numericCode || '').trim()
    if (!code) {
      wx.showToast({ title: '请输入数字码', icon: 'none' })
      return
    }
    this.doNumericCheckin(code)
  },

  // 二维码签到：复用统一 checkin API。
  doQrCheckin(token) {
    const booking = this.data.booking
    this.setData({ submitting: true })
    checkinBooking(this.data.id, { venue_id: booking.venue_id, qr_token: token })
      .then((data) => {
        wx.showToast({ title: '签到成功', icon: 'success' })
        this.setData({ submitting: false, showNumericInput: false, numericCode: '' })
        this.fetchDetail()
      })
      .catch((err) => {
        this.setData({ submitting: false })
        if (err && err.httpStatus === 401) {
          handleUnauthorized()
          return
        }
        const msg = (err && err.message) || '签到失败'
        wx.showToast({ title: msg, icon: 'none' })
      })
  },

  // 数字签到：真实调用后端数字签到接口（与二维码复用同一套后端签到服务）。
  doNumericCheckin(code) {
    const booking = this.data.booking
    this.setData({ submitting: true })
    checkinByNumericCode(this.data.id, { venue_id: booking.venue_id, code })
      .then((data) => {
        wx.showToast({ title: '签到成功', icon: 'success' })
        this.setData({ submitting: false, showNumericInput: false, numericCode: '' })
        this.fetchDetail()
      })
      .catch((err) => {
        this.setData({ submitting: false })
        if (err && err.httpStatus === 401) {
          handleUnauthorized()
          return
        }
        const msg = (err && err.message) || '签到失败'
        wx.showToast({ title: msg, icon: 'none' })
      })
  },

  // S6-3：爽约申诉入口，跳转申诉页并携带 bookingId。
  onAppealTap() {
    if (this.data.submitting) return
    const booking = this.data.booking
    if (!booking || !booking.canAppeal) return
    wx.navigateTo({ url: `/pages/appeals/index?bookingId=${this.data.id}` })
  },

  retry() {
    this.fetchDetail()
  },
})
