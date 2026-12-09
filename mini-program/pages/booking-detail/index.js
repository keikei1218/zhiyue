// 智约学生端：预约详情（S4-4）
// 复用 utils/request.js 与 api/index.js；身份由后端从 Token 解析，前端不传 user_id。
// 只展示后端真实返回的字段，不伪造审批人 / 意见 / 信用分等信息；
// S4-4 不提供取消 / 提前结束 / 签到 / 审批等任何可执行动作按钮。
const { getMyBookingDetail } = require('../../api/index')
const { handleUnauthorized } = require('../../utils/request')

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

Page({
  data: {
    id: 0,
    loading: true,
    errorMsg: '',
    booking: null,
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
    }
  },

  retry() {
    this.fetchDetail()
  },
})
