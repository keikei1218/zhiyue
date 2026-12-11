<template>
  <div class="page">
    <el-card shadow="never">
      <template #header>
        <div class="header-row">
          <span>待审批预约</span>
          <el-button :icon="Refresh" circle @click="loadData" :loading="loading" />
        </div>
      </template>

      <el-table
        v-loading="loading"
        :data="items"
        stripe
        border
        empty-text="暂无待审批预约"
      >
        <el-table-column prop="booking_no" label="预约编号" min-width="150" show-overflow-tooltip />
        <el-table-column prop="venue_name" label="场地" min-width="140" show-overflow-tooltip />
        <el-table-column prop="user_name" label="预约人" width="100" />
        <el-table-column prop="start_at" label="开始时间" min-width="160" />
        <el-table-column prop="end_at" label="结束时间" min-width="160" />
        <el-table-column label="人数" width="80">
          <template #default="{ row }">
            {{ row.expected_participants == null ? '—' : row.expected_participants }}
          </template>
        </el-table-column>
        <el-table-column label="特殊条件" min-width="180">
          <template #default="{ row }">
            <el-tag
              v-for="r in matchedRuleNames(row)"
              :key="r"
              size="small"
              type="warning"
              style="margin-right: 4px"
            >
              {{ r }}
            </el-tag>
            <span v-if="!matchedRuleNames(row).length">—</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="180" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openDetail(row)">详情</el-button>
            <el-button link type="success" @click="doApprove(row, 'APPROVE')">通过</el-button>
            <el-button link type="danger" @click="doApprove(row, 'REJECT')">拒绝</el-button>
          </template>
        </el-table-column>
      </el-table>

      <div class="pagination">
        <el-pagination
          v-model:current-page="page"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[10, 20, 50]"
          layout="total, sizes, prev, pager, next"
          @current-change="loadData"
          @size-change="handleSizeChange"
        />
      </div>
    </el-card>

    <!-- 详情对话框 -->
    <el-dialog v-model="detailVisible" title="预约详情" width="640px">
      <el-descriptions :column="2" border size="small">
        <el-descriptions-item label="预约编号">{{ detail.booking_no }}</el-descriptions-item>
        <el-descriptions-item label="场地">{{ detail.venue_name }}</el-descriptions-item>
        <el-descriptions-item label="预约人">{{ detail.user_name }}</el-descriptions-item>
        <el-descriptions-item label="学号">{{ detail.student_no || '—' }}</el-descriptions-item>
        <el-descriptions-item label="开始时间">{{ detail.start_at }}</el-descriptions-item>
        <el-descriptions-item label="结束时间">{{ detail.end_at }}</el-descriptions-item>
        <el-descriptions-item label="人数">
          {{ detail.expected_participants == null ? '—' : detail.expected_participants }}
        </el-descriptions-item>
        <el-descriptions-item label="活动类型">
          {{ activityText(detail.activity_type) }}
        </el-descriptions-item>
        <el-descriptions-item label="校外人员">
          {{ detail.has_external_participants ? '是' : '否' }}
        </el-descriptions-item>
        <el-descriptions-item label="申请设备">
          {{ (detail.requested_equipment || []).join('、') || '—' }}
        </el-descriptions-item>
        <el-descriptions-item label="命中规则" :span="2">
          <el-tag
            v-for="(r, i) in matchedRuleNames(detail)"
            :key="i"
            size="small"
            type="warning"
            style="margin-right: 4px"
          >
            {{ r }}
          </el-tag>
          <span v-if="!matchedRuleNames(detail).length">—</span>
        </el-descriptions-item>
      </el-descriptions>
      <template #footer>
        <el-button @click="detailVisible = false">关闭</el-button>
        <el-button type="success" @click="doApprove(detail, 'APPROVE')">通过</el-button>
        <el-button type="danger" @click="doApprove(detail, 'REJECT')">拒绝</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Refresh } from '@element-plus/icons-vue'
import { listPendingBookings, approveBooking } from '@/api'

const loading = ref(false)
const items = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)

const detailVisible = ref(false)
const detail = ref({})

const RULE_NAMES = {
  PARTICIPANTS_THRESHOLD: '人数阈值',
  ACTIVITY_TYPE: '特定活动用途',
  EXTERNAL_PARTICIPANTS: '校外人员',
  SPECIAL_EQUIPMENT: '特殊设备/布置',
}

const ACTIVITY_LABELS = {
  ACADEMIC_LECTURE: '学术讲座',
  COMPETITION: '竞赛活动',
  COLLEGE_OFFICIAL_EVENT: '学院正式活动',
  CLUB_LARGE_EVENT: '社团大型活动',
}

function matchedRuleNames(row) {
  const rules = row.matched_rules
  if (!rules) return []
  const list = Array.isArray(rules) ? rules : Object.keys(rules)
  return list.map((r) => RULE_NAMES[r.rule_type || r] || r.rule_type || r)
}

function activityText(code) {
  if (!code) return '—'
  return ACTIVITY_LABELS[code] || code
}

async function loadData() {
  loading.value = true
  try {
    const data = await listPendingBookings({ page: page.value, page_size: pageSize.value })
    items.value = data.items || []
    total.value = data.total || 0
  } catch (err) {
    ElMessage.error(err.message || '加载待审批列表失败')
  } finally {
    loading.value = false
  }
}

function handleSizeChange() {
  page.value = 1
  loadData()
}

function openDetail(row) {
  detail.value = row
  detailVisible.value = true
}

async function doApprove(row, decision) {
  const actionText = decision === 'APPROVE' ? '通过' : '拒绝'
  let comment = ''
  try {
    const { value } = await ElMessageBox.prompt(
      `请输入${actionText}意见（可留空）`,
      `${actionText}确认：${row.booking_no}`,
      { confirmButtonText: actionText, cancelButtonText: '取消', inputPlaceholder: '审批意见（可选）' },
    )
    comment = value || ''
  } catch {
    return // 用户取消
  }
  try {
    await approveBooking(row.id, { decision, comment: comment || null })
    ElMessage.success(`${actionText}成功`)
    detailVisible.value = false
    loadData()
  } catch (err) {
    ElMessage.error(err.message || `${actionText}失败`)
  }
}

onMounted(loadData)
</script>

<style scoped>
.header-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 16px;
}
</style>
