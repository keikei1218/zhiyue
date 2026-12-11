// 智约学生端统一展示映射（阶段七）
// 集中管理「后端 code -> 中文」的翻译，避免每个页面各写一套不一致的映射。
// 所有映射均提供安全兜底（未知值返回兜底文案，不直接泄露技术枚举）。

// 场地分类 -> 中文
const CATEGORY_TEXT = {
  STUDY_ROOM: '自习空间',
  GROUP_ROOM: '小组研讨室',
  ACTIVITY_ROOM: '活动空间',
  CLASSROOM: '普通教室',
  OTHER: '其他场地',
}

// 场地设备 -> 中文
const EQUIPMENT_TEXT = {
  WHITEBOARD: '白板',
  PROJECTOR: '投影仪',
  AIR_CONDITIONER: '空调',
  WIFI: '无线网络',
  POWER_OUTLET: '电源插座',
  COMPUTER: '电脑终端',
}

// 预约状态 -> 中文（七种正式状态，与后端一致）
const STATUS_TEXT = {
  PENDING_APPROVAL: '待审批',
  PENDING_CHECKIN: '待签到',
  CHECKED_IN: '使用中',
  COMPLETED: '已完成',
  CANCELLED: '已取消',
  NO_SHOW: '爽约',
  REJECTED: '已拒绝',
}

// 信用流水事件类型 -> 中文（阶段六 CreditRecord.type 枚举，与后端一致）
const CREDIT_EVENT_TEXT = {
  COMPLETION: '正常完成预约',
  EARLY_END: '提前结束预约',
  EARLY_CANCEL: '临近开始取消',
  NO_SHOW: '未按时签到',
  APPEAL_REFUND: '申诉通过返还积分',
}

// 分类中文（带兜底）
function categoryText(code) {
  return CATEGORY_TEXT[code] || '其他场地'
}

// 设备中文（带兜底）
function equipmentText(code) {
  return EQUIPMENT_TEXT[code] || '其他设备'
}

// 预约状态中文（带兜底）
function statusText(code) {
  return STATUS_TEXT[code] || '状态未知'
}

// 信用流水事件中文（带兜底）
function creditEventText(code) {
  return CREDIT_EVENT_TEXT[code] || '积分变动'
}

// 场地卡片图标（按分类返回统一 emoji/图标，无真实图片时作占位）
function categoryIcon(code) {
  const map = {
    STUDY_ROOM: '📖',
    GROUP_ROOM: '💬',
    ACTIVITY_ROOM: '🎪',
    CLASSROOM: '🏫',
    OTHER: '🏢',
  }
  return map[code] || '🏢'
}

module.exports = {
  CATEGORY_TEXT,
  EQUIPMENT_TEXT,
  STATUS_TEXT,
  CREDIT_EVENT_TEXT,
  categoryText,
  equipmentText,
  statusText,
  creditEventText,
  categoryIcon,
}
