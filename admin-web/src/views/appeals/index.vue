<template>
  <div class="page">
    <el-card shadow="never">
      <template #header>
        <div class="header-row">
          <el-radio-group v-model="statusFilter" @change="handleStatusChange">
            <el-radio-button label="">全部</el-radio-button>
            <el-radio-button label="PENDING">待审核</el-radio-button>
            <el-radio-button label="APPROVED">已通过</el-radio-button>
            <el-radio-button label="REJECTED">已驳回</el-radio-button>
          </el-radio-group>
          <el-button :icon="Refresh" circle @click="loadData" :loading="loading" />
        </div>
      </template>

      <el-table
        v-loading="loading"
        :data="items"
        stripe
        border
        empty-text="暂无申诉记录"
      >
        <el-table-column prop="booking_no" label="预约编号" min-width="150" show-overflow-tooltip />
        <el-table-column prop="reason" label="申诉原因" min-width="200" show-overflow-tooltip />
        <el-table-column prop="no_show_deducted" label="爽约扣分" width="90" />
        <el-table-column prop="refunded_score" label="已返还分" width="90" />
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="appealTagType(row.status)" size="small">
              {{ appealText(row.status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="created_at" label="提交时间" min-width="160" />
        <el-table-column label="操作" width="160" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openDetail(row)">详情</el-button>
            <template v-if="row.status === 'PENDING'">
              <el-button link type="success" @click="doReview(row, 'APPROVE')">通过</el-button>
              <el-button link type="danger" @click="doReview(row, 'REJECT')">驳回</el-button>
            </template>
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
    <el-dialog v-model="detailVisible" title="申诉详情" width="640px">
      <el-descriptions :column="2" border size="small">
        <el-descriptions-item label="申诉 ID">{{ detail.id }}</el-descriptions-item>
        <el-descriptions-item label="预约编号">{{ detail.booking_no }}</el-descriptions-item>
        <el-descriptions-item label="爽约扣分">{{ detail.no_show_deducted }}</el-descriptions-item>
        <el-descriptions-item label="爽约时间">{{ detail.no_show_at || '—' }}</el-descriptions-item>
        <el-descriptions-item label="申诉状态">
          <el-tag :type="appealTagType(detail.status)" size="small">{{ appealText(detail.status) }}</el-tag>
        </el-descriptions-item>
        <el-descriptions-item label="已返还分">{{ detail.refunded_score }}</el-descriptions-item>
        <el-descriptions-item label="申诉原因" :span="2">{{ detail.reason }}</el-descriptions-item>
        <el-descriptions-item label="审核意见" :span="2">
          {{ detail.review_comment || '—' }}
        </el-descriptions-item>
        <el-descriptions-item label="审核时间">{{ detail.reviewed_at || '—' }}</el-descriptions-item>
        <el-descriptions-item label="提交时间">{{ detail.created_at || '—' }}</el-descriptions-item>
      </el-descriptions>
      <template #footer>
        <el-button @click="detailVisible = false">关闭</el-button>
        <template v-if="detail.status === 'PENDING'">
          <el-button type="success" @click="doReview(detail, 'APPROVE')">通过</el-button>
          <el-button type="danger" @click="doReview(detail, 'REJECT')">驳回</el-button>
        </template>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Refresh } from '@element-plus/icons-vue'
import { listAppeals, reviewAppeal } from '@/api'

const loading = ref(false)
const items = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const statusFilter = ref('')

const detailVisible = ref(false)
const detail = ref({})

const APPEAL_TEXT = { PENDING: '待审核', APPROVED: '已通过', REJECTED: '已驳回' }

function appealText(status) {
  return APPEAL_TEXT[status] || status
}

function appealTagType(status) {
  return status === 'APPROVED' ? 'success' : status === 'REJECTED' ? 'info' : 'warning'
}

async function loadData() {
  loading.value = true
  try {
    const params = { page: page.value, page_size: pageSize.value }
    if (statusFilter.value) params.status = statusFilter.value
    const data = await listAppeals(params)
    items.value = data.items || []
    total.value = data.total || 0
  } catch (err) {
    ElMessage.error(err.message || '加载申诉列表失败')
  } finally {
    loading.value = false
  }
}

function handleStatusChange() {
  page.value = 1
  loadData()
}

function handleSizeChange() {
  page.value = 1
  loadData()
}

function openDetail(row) {
  detail.value = row
  detailVisible.value = true
}

async function doReview(row, decision) {
  const actionText = decision === 'APPROVE' ? '通过' : '驳回'
  try {
    const { value } = await ElMessageBox.prompt(
      `请输入审核意见（可留空）`,
      `${actionText}确认：申诉 ${row.id}`,
      { confirmButtonText: actionText, cancelButtonText: '取消', inputPlaceholder: '审核意见（可选）' },
    )
    await reviewAppeal(row.id, { decision, comment: value || null })
    ElMessage.success(`${actionText}成功`)
    detailVisible.value = false
    loadData()
  } catch (err) {
    if (err === 'cancel' || err === 'close') return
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
