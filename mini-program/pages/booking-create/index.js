// 智约学生端：预约创建表单（S4-3-3）
// 约束：
// - 身份由后端从 Token 解析，前端不传 user_id；
// - 时间原样使用后端返回的北京时间字符串（YYYY-MM-DDTHH:mm:ss）；
//   时间点由「后端可预约区间」按 30 分钟网格展开，全程不 new Date()、不 toISOString()；
// - 前端只做基础提示，最终业务校验（时长/网格/容量/规则/冲突/配额）以后端为准；
// - 提交中禁止重复点击，成功后不再重复提交。
const { createBooking } = require('../../api/index')
const { handleUnauthorized } = require('../../utils/request')

const SLOT_MINUTES = 30
const MIN_DURATION = 30
const MAX_DURATION = 120

const ACTIVITY_OPTIONS = [
  { code: 'ACADEMIC_LECTURE', label: '学术讲座' },
  { code: 'COMPETITION', label: '竞赛活动' },
  { code: 'COLLEGE_OFFICIAL_EVENT', label: '学院正式活动' },
  { code: 'CLUB_LARGE_EVENT', label: '社团大型活动' },
]

// 与后端 core/special_rules.EQUIPMENT_TYPES 保持一致
const EQUIPMENT_OPTIONS = [
  { code: 'PROFESSIONAL_AUDIO', label: '专业音响', checked: false },
  { code: 'MULTIPLE_WIRELESS_MICROPHONES', label: '多套无线麦克风', checked: false },
  { code: 'SPECIAL_SEATING_LAYOUT', label: '特殊桌椅布置', checked: false },
  { code: 'EXTRA_EQUIPMENT', label: '额外设备借用', checked: false },
]

const STATUS_TEXT = {
  PENDING_APPROVAL: '待审批',
  PENDING_CHECKIN: '待签到',
  CHECKED_IN: '已签到',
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

// 业务错误码 -> 用户可读提示（30017 保留未实现）
const ERROR_TEXT = {
  30001: '时间需对齐 30 分钟刻度',
  30002: '时长不足 30 分钟',
  30003: '单次预约最长 120 分钟',
  30004: '该时段已被预约，请返回重新选择时段',
  30005: '超出 72 小时可预约窗口',
  30006: '预约开始时间已过去',
  30007: '场地已停用或处于维护时段',
  30008: '不允许跨天预约',
  30009: '预约时段不在场地开放时间内',
  30010: '每位学生最多同时持有 2 个有效预约',
  30016: '参与人数超过场地容量',
  30018: '特殊预约信息填写不完整或取值不合法',
  10002: '提交内容格式不正确，请检查后重试',
}

const safeDecode = (value) => {
  if (!value) return ''
  try {
    return decodeURIComponent(value)
  } catch (e) {
    return value
  }
}

const pad2 = (n) => (n < 10 ? `0${n}` : String(n))
const toMinutes = (iso) => Number(iso.slice(11, 13)) * 60 + Number(iso.slice(14, 16))
const toIso = (dateStr, minutes) => `${dateStr}T${pad2(Math.floor(minutes / 60))}:${pad2(minutes % 60)}:00`
const hhmm = (minutes) => `${pad2(Math.floor(minutes / 60))}:${pad2(minutes % 60)}`

// 用后端返回的可预约区间按 30 分钟展开时间点（区间本身已对齐网格）。
const buildTimePoints = (startIso, endIso) => {
  const dateStr = startIso.slice(0, 10)
  const from = toMinutes(startIso)
  const to = toMinutes(endIso)
  const points = []
  for (let m = from; m <= to; m += SLOT_MINUTES) {
    points.push({ label: hhmm(m), value: toIso(dateStr, m), minutes: m })
  }
  return { points, dateStr }
}

Page({
  data: {
    venueId: 0,
    venueName: '',
    dateText: '',
    timePoints: [],
    startIndex: 0,
    endIndex: 0,
    startText: '',
    endText: '',
    durationText: '',
    rangeStartText: '',
    rangeEndText: '',
    capacityNum: 0,
    capacityText: '',
    ruleTypes: [],
    ruleLabel: '',
    needParticipants: false,
    needActivity: false,
    needExternal: false,
    needEquipment: false,
    participants: '',
    activityOptions: ACTIVITY_OPTIONS,
    activityIndex: -1,
    activityType: '',
    activityLabel: '',
    hasExternal: false,
    equipmentOptions: EQUIPMENT_OPTIONS,
    submitting: false,
    errorMsg: '',
    result: null,
  },

  onLoad(options) {
    const rangeStart = safeDecode(options.start_at)
    const rangeEnd = safeDecode(options.end_at)
    const ruleTypes = safeDecode(options.rules)
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean)
    const capacityRaw = safeDecode(options.capacity)
    const capacityNum = capacityRaw ? Number(capacityRaw) : 0

    const { points } = buildTimePoints(rangeStart, rangeEnd)
    // 默认取 60 分钟；区间不足 60 分钟则取整个区间。
    const defaultStart = 0
    let defaultEnd = points.findIndex((p) => p.minutes - points[0].minutes >= 60)
    if (defaultEnd < 0) defaultEnd = points.length - 1

    this.setData({
      venueId: Number(safeDecode(options.venue_id)) || 0,
      venueName: safeDecode(options.venue_name),
      dateText: rangeStart.slice(0, 10),
      timePoints: points,
      startIndex: defaultStart,
      endIndex: defaultEnd,
      rangeStartText: rangeStart.slice(11, 16),
      rangeEndText: rangeEnd.slice(11, 16),
      capacityNum: Number.isFinite(capacityNum) ? capacityNum : 0,
      capacityText: capacityRaw,
      ruleTypes,
      ruleLabel: ruleTypes.map((t) => RULE_LABEL[t] || t).join('、'),
      needParticipants: Boolean(capacityRaw) || ruleTypes.indexOf('PARTICIPANTS_THRESHOLD') >= 0,
      needActivity: ruleTypes.indexOf('ACTIVITY_TYPE') >= 0,
      needExternal: ruleTypes.indexOf('EXTERNAL_PARTICIPANTS') >= 0,
      needEquipment: ruleTypes.indexOf('SPECIAL_EQUIPMENT') >= 0,
    })
    this.refreshTimeText()
  },

  refreshTimeText() {
    const { timePoints, startIndex, endIndex } = this.data
    const start = timePoints[startIndex]
    const end = timePoints[endIndex]
    if (!start || !end) return
    this.setData({
      startText: start.label,
      endText: end.label,
      durationText: end.minutes > start.minutes ? `${end.minutes - start.minutes} 分钟` : '',
    })
  },

  onStartChange(e) {
    const startIndex = Number(e.detail.value)
    const { timePoints, endIndex } = this.data
    let nextEnd = endIndex
    const start = timePoints[startIndex]
    const end = timePoints[nextEnd]
    // 结束必须晚于开始，且不超过 120 分钟；不满足时自动修到最接近的合法值。
    if (!end || end.minutes <= start.minutes) {
      nextEnd = Math.min(startIndex + MAX_DURATION / SLOT_MINUTES, timePoints.length - 1)
    } else if (end.minutes - start.minutes > MAX_DURATION) {
      nextEnd = startIndex + MAX_DURATION / SLOT_MINUTES
    }
    this.setData({ startIndex, endIndex: nextEnd })
    this.refreshTimeText()
  },

  onEndChange(e) {
    this.setData({ endIndex: Number(e.detail.value) })
    this.refreshTimeText()
  },

  onParticipantsInput(e) {
    this.setData({ participants: e.detail.value })
  },

  onActivityChange(e) {
    const index = Number(e.detail.value)
    const option = ACTIVITY_OPTIONS[index]
    if (!option) return
    this.setData({ activityIndex: index, activityType: option.code, activityLabel: option.label })
  },

  onExternalChange(e) {
    this.setData({ hasExternal: !!e.detail.value })
  },

  onEquipmentChange(e) {
    const selected = e.detail.value || []
    this.setData({
      equipmentOptions: EQUIPMENT_OPTIONS.map((o) => ({ ...o, checked: selected.indexOf(o.code) >= 0 })),
    })
  },

  // 前端只做「必填 / 时长 / 取值范围」提示，业务规则仍由后端最终判定。
  validate() {
    const { needParticipants, participants, capacityNum, needActivity, activityType, timePoints, startIndex, endIndex } =
      this.data
    const start = timePoints[startIndex]
    const end = timePoints[endIndex]

    if (!start || !end) return '可预约时间点异常，请返回重新选择'
    if (end.minutes <= start.minutes) return '结束时间必须晚于开始时间'
    const duration = end.minutes - start.minutes
    if (duration < MIN_DURATION) return '时长不足 30 分钟'
    if (duration > MAX_DURATION) return '单次预约最长 120 分钟'

    const raw = (participants || '').trim()
    if (!raw) {
      if (needParticipants) return '该场地必须填写参与人数'
    } else {
      const num = Number(raw)
      if (!Number.isInteger(num) || num < 1) return '参与人数需为正整数'
      if (num > 10000) return '参与人数不能超过 10000'
      if (capacityNum && num > capacityNum) return `参与人数不能超过场地容量 ${capacityNum} 人`
    }

    if (needActivity && !activityType) return '请选择活动类型'
    return ''
  },

  buildPayload() {
    const { timePoints, startIndex, endIndex } = this.data
    const payload = {
      venue_id: this.data.venueId,
      start_at: timePoints[startIndex].value,
      end_at: timePoints[endIndex].value,
    }
    const raw = (this.data.participants || '').trim()
    if (raw) payload.expected_participants = Number(raw)

    if (this.data.needActivity) payload.activity_type = this.data.activityType
    // false 是有效输入：规则启用时必须显式提交布尔值。
    if (this.data.needExternal) payload.has_external_participants = !!this.data.hasExternal
    // 空数组是有效输入：规则启用时必须显式提交数组。
    if (this.data.needEquipment) {
      payload.requested_equipment = this.data.equipmentOptions.filter((o) => o.checked).map((o) => o.code)
    }
    return payload
  },

  onSubmit() {
    if (this.data.submitting || this.data.result) return

    const error = this.validate()
    if (error) {
      this.setData({ errorMsg: error })
      return
    }

    if (!wx.getStorageSync('zhiyue_token')) {
      wx.showToast({ title: '登录态已失效，请重新登录', icon: 'none' })
      handleUnauthorized()
      return
    }

    this.setData({ submitting: true, errorMsg: '' })
    createBooking(this.buildPayload())
      .then((data) => {
        const status = (data && data.status) || ''
        const matched = (data && data.matched_rules) || []
        this.setData({
          submitting: false,
          result: {
            booking_no: data.booking_no,
            statusText: STATUS_TEXT[status] || status,
            matchedLabel: matched.map((m) => RULE_LABEL[m.rule_type] || m.rule_type).join('、'),
          },
        })
        wx.showToast({ title: '预约创建成功', icon: 'success' })
      })
      .catch((err) => {
        if (err && err.httpStatus === 401) {
          handleUnauthorized()
          return
        }
        const code = err && err.code
        const msg = ERROR_TEXT[code] || (err && err.message) || '提交失败，请稍后重试'
        this.setData({ submitting: false, errorMsg: msg })
        wx.showToast({ title: msg, icon: 'none' })
      })
  },

  backToAvailability() {
    const pages = getCurrentPages()
    if (pages.length > 1) {
      wx.navigateBack({ delta: 1 })
    } else {
      wx.reLaunch({ url: '/pages/availability/index' })
    }
  },
})
