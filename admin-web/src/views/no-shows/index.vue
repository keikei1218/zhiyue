<template>
  <div class="page">
    <el-card shadow="never">
      <template #header>
        <div class="header-row">
          <span>爽约名单</span>
          <el-button :icon="Refresh" circle @click="loadData" :loading="loading" />
        </div>
      </template>

      <el-table
        v-loading="loading"
        :data="items"
        stripe
        border
        empty-text="暂无爽约记录"
      >
        <el-table-column prop="user_name" label="用户" width="100" />
        <el-table-column prop="student_no" label="学号" width="120" show-overflow-tooltip />
        <el-table-column prop="booking_no" label="预约编号" min-width="150" show-overflow-tooltip />
        <el-table-column prop="venue_name" label="场地" min-width="140" show-overflow-tooltip />
        <el-table-column prop="start_at" label="预约时间" min-width="160" />
        <el-table-column prop="settled_at" label="爽约结算时间" min-width="160" />
        <el-table-column label="实际扣分" width="90">
          <template #default="{ row }">
            <span class="deduct">{{ row.deducted_score }}</span>
          </template>
        </el-table-column>
        <el-table-column label="当前信用分" width="100">
          <template #default="{ row }">
            {{ row.current_score == null ? '—' : row.current_score }}
          </template>
        </el-table-column>
        <el-table-column label="停权" width="70">
          <template #default="{ row }">
            <el-tag v-if="row.suspension_applied" type="danger" size="small">已停权</el-tag>
            <span v-else>—</span>
          </template>
        </el-table-column>
        <el-table-column label="申诉状态" width="110">
          <template #default="{ row }">
            <el-tag v-if="row.appeal_status" :type="appealTagType(row.appeal_status)" size="small">
              {{ appealText(row.appeal_status) }}
            </el-tag>
            <span v-else class="muted">未申诉</span>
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
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { Refresh } from '@element-plus/icons-vue'
import { listNoShows } from '@/api'

const loading = ref(false)
const items = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)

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
    const data = await listNoShows({ page: page.value, page_size: pageSize.value })
    items.value = data.items || []
    total.value = data.total || 0
  } catch (err) {
    ElMessage.error(err.message || '加载爽约名单失败')
  } finally {
    loading.value = false
  }
}

function handleSizeChange() {
  page.value = 1
  loadData()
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
.deduct {
  color: #f56c6c;
  font-weight: 600;
}
.muted {
  color: #909399;
}
</style>
