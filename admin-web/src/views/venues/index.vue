<template>
  <div class="venue-page">
    <!-- 顶部工具栏：搜索 + 状态筛选 + 新增 -->
    <div class="toolbar">
      <div class="toolbar-left">
        <el-input
          v-model="keyword"
          placeholder="按场地名称搜索"
          clearable
          style="width: 240px"
          @keyup.enter="handleSearch"
          @clear="handleSearch"
        >
          <template #prefix>
            <el-icon><Search /></el-icon>
          </template>
        </el-input>
        <el-select
          v-model="statusFilter"
          placeholder="状态筛选"
          clearable
          style="width: 140px"
          @change="handleSearch"
        >
          <el-option label="启用" value="ENABLED" />
          <el-option label="停用" value="DISABLED" />
        </el-select>
        <el-select
          v-model="categoryFilter"
          placeholder="分类筛选"
          clearable
          style="width: 140px"
          @change="handleSearch"
        >
          <el-option
            v-for="c in CATEGORY_OPTIONS"
            :key="c.value"
            :label="c.label"
            :value="c.value"
          />
        </el-select>
        <el-select
          v-model="publicationFilter"
          placeholder="发布状态"
          clearable
          style="width: 140px"
          @change="handleSearch"
        >
          <el-option label="草稿" value="DRAFT" />
          <el-option label="已发布" value="PUBLISHED" />
          <el-option label="已下架" value="DISABLED" />
        </el-select>
        <el-button type="primary" @click="handleSearch">查询</el-button>
      </div>
      <div class="toolbar-right">
        <el-button v-if="canCreate" type="primary" :icon="Plus" @click="openCreate">
          新增场地
        </el-button>
      </div>
    </div>

    <!-- 场地列表 -->
    <el-table
      v-loading="loading"
      :data="items"
      stripe
      border
      style="width: 100%"
      empty-text="暂无场地数据"
    >
      <el-table-column prop="id" label="ID" width="70" />
      <el-table-column prop="name" label="场地名称" min-width="140" show-overflow-tooltip />
      <el-table-column label="分类" width="110">
        <template #default="{ row }">
          {{ categoryText(row.category) }}
        </template>
      </el-table-column>
      <el-table-column prop="college_name" label="所属学院" min-width="120" show-overflow-tooltip />
      <el-table-column prop="location" label="位置" min-width="140" show-overflow-tooltip />
      <el-table-column prop="capacity" label="容量" width="80">
        <template #default="{ row }">
          {{ row.capacity == null ? '—' : row.capacity }}
        </template>
      </el-table-column>
      <el-table-column label="发布状态" width="100">
        <template #default="{ row }">
          <el-tag :type="publicationTagType(row.publication_status)" size="small">
            {{ publicationText(row.publication_status) }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="开放时间" min-width="200" show-overflow-tooltip>
        <template #default="{ row }">
          <span v-if="hasHoursText(row.weekly_hours)">{{ formatHoursSummary(row.weekly_hours) }}</span>
          <span v-else class="hours-none">未设置</span>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="90">
        <template #default="{ row }">
          <el-tag :type="row.status === 'ENABLED' ? 'success' : 'info'">
            {{ row.status === 'ENABLED' ? '启用' : '停用' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="520" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" @click="openDetail(row)">详情</el-button>
          <el-button v-if="canEdit" link type="primary" @click="openEdit(row)">编辑</el-button>
          <el-button v-if="canEdit" link type="warning" @click="openHours(row)">开放时间</el-button>
          <el-button v-if="canEdit" link type="warning" @click="openMaintenance(row)">维护窗口</el-button>
          <el-button v-if="canConfigSpecialRules" link type="info" @click="openSpecialRules(row)">
            特殊条件
          </el-button>
          <el-button
            v-if="canChangeStatus"
            link
            :type="row.status === 'ENABLED' ? 'danger' : 'success'"
            @click="toggleStatus(row)"
          >
            {{ row.status === 'ENABLED' ? '停用' : '启用' }}
          </el-button>
          <el-button
            v-if="canChangePublication"
            link
            :type="row.publication_status === 'PUBLISHED' ? 'danger' : 'success'"
            @click="togglePublication(row)"
          >
            {{ row.publication_status === 'PUBLISHED' ? '下架' : '发布' }}
          </el-button>
        </template>
      </el-table-column>
    </el-table>

    <!-- 分页 -->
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

    <!-- 详情对话框（真实数据聚合：场地 + 开放时间 + 维护窗口 + 特殊条件） -->
    <el-dialog v-model="detailVisible" title="场地详情" width="760px" @closed="resetDetail">
      <div v-loading="detailLoading">
        <!-- 加载失败：明确错误 + 重试入口 -->
        <el-alert
          v-if="detailError"
          type="error"
          :closable="false"
          show-icon
          :title="detailError"
          style="margin-bottom: 16px"
        >
          <template #default>
            <el-button link type="primary" @click="loadDetail(detailId)">重新加载</el-button>
          </template>
        </el-alert>

        <template v-if="!detailError">
          <!-- 基础信息 -->
          <el-descriptions :column="2" border size="small" style="margin-bottom: 16px">
            <el-descriptions-item label="ID">{{ detail.id }}</el-descriptions-item>
            <el-descriptions-item label="名称">{{ detail.name }}</el-descriptions-item>
            <el-descriptions-item label="可读名称">{{ detail.display_name || '—' }}</el-descriptions-item>
            <el-descriptions-item label="所属学院">{{ detail.college_name || '—' }}</el-descriptions-item>
            <el-descriptions-item label="分类">{{ categoryText(detail.category) }}</el-descriptions-item>
            <el-descriptions-item label="状态">
              <el-tag :type="detail.status === 'ENABLED' ? 'success' : 'info'">
                {{ detail.status === 'ENABLED' ? '启用' : '停用' }}
              </el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="发布状态">
              <el-tag :type="publicationTagType(detail.publication_status)" size="small">
                {{ publicationText(detail.publication_status) }}
              </el-tag>
            </el-descriptions-item>
            <el-descriptions-item label="建筑/区域">{{ detail.building || '—' }}</el-descriptions-item>
            <el-descriptions-item label="楼层">{{ detail.floor || '—' }}</el-descriptions-item>
            <el-descriptions-item label="房间号">{{ detail.room_label || '—' }}</el-descriptions-item>
            <el-descriptions-item label="位置">{{ detail.location || '—' }}</el-descriptions-item>
            <el-descriptions-item label="容量">{{ detail.capacity == null ? '—' : detail.capacity }}</el-descriptions-item>
            <el-descriptions-item label="已配设备">
              <span v-if="(detail.equipment || []).length">
                {{ (detail.equipment || []).map((e) => equipmentText(e)).join('、') }}
              </span>
              <span v-else>—</span>
            </el-descriptions-item>
            <el-descriptions-item label="描述" :span="2">{{ detail.description || '—' }}</el-descriptions-item>
            <el-descriptions-item label="创建时间">{{ detail.created_at || '—' }}</el-descriptions-item>
            <el-descriptions-item label="更新时间">{{ detail.updated_at || '—' }}</el-descriptions-item>
          </el-descriptions>

          <!-- 周期开放时间 -->
          <el-divider content-position="left">周期开放时间</el-divider>
          <div v-if="hoursError" class="detail-block-hint">
            {{ hoursError }}
          </div>
          <el-table
            v-else-if="detailHours.length"
            :data="detailHours"
            border
            size="small"
            max-height="200"
          >
            <el-table-column label="星期" width="90">
              <template #default="{ row }">
                {{ row.weekday == null ? '每天' : WEEKDAYS[row.weekday] }}
              </template>
            </el-table-column>
            <el-table-column label="开放时间" min-width="140">
              <template #default="{ row }">{{ row.open_time }} ~ {{ row.close_time }}</template>
            </el-table-column>
          </el-table>
          <el-empty v-else description="未设置开放时间" :image-size="50" />

          <!-- 维护窗口 -->
          <el-divider content-position="left">维护窗口</el-divider>
          <div v-if="maintenanceError" class="detail-block-hint">
            {{ maintenanceError }}
          </div>
          <el-table
            v-else-if="detailMaintenance.length"
            :data="detailMaintenance"
            border
            size="small"
            max-height="200"
          >
            <el-table-column prop="start_at" label="开始时间" min-width="160" />
            <el-table-column prop="end_at" label="结束时间" min-width="160" />
            <el-table-column prop="reason" label="原因" min-width="140" show-overflow-tooltip />
          </el-table>
          <el-empty v-else description="暂无维护窗口" :image-size="50" />

          <!-- 特殊预约条件 -->
          <el-divider content-position="left">特殊预约条件</el-divider>
          <div v-if="specialRulesError" class="detail-block-hint">
            {{ specialRulesError }}
          </div>
          <div v-else-if="detailSpecialRules.length" class="detail-rules">
            <el-tag
              v-for="r in detailSpecialRules"
              :key="r.rule_type"
              size="small"
              class="detail-rule-tag"
            >
              {{ formatRuleName(r) }}：{{ formatRuleValue(r) }}
            </el-tag>
          </div>
          <el-empty v-else description="未配置特殊预约条件" :image-size="50" />
        </template>
      </div>
      <template #footer>
        <el-button @click="detailVisible = false">关闭</el-button>
      </template>
    </el-dialog>

    <!-- 开放时间设置对话框 -->
    <el-dialog
      v-model="hoursVisible"
      :title="`开放时间设置 - ${hoursVenueName}`"
      width="680px"
      @closed="resetHours"
    >
      <div v-loading="hoursLoading">
        <!-- 配置模式切换 -->
        <el-radio-group v-model="hoursMode" @change="onModeChange" :disabled="hoursSaving">
          <el-radio-button label="week">按星期设置</el-radio-button>
          <el-radio-button label="daily">每天通用</el-radio-button>
        </el-radio-group>
        <el-tag type="info" size="small" style="margin-left: 12px">
          {{ hoursMode === 'week' ? '同一星期可设多个时段' : '所有星期使用同一开放时间' }}
        </el-tag>

        <!-- 按星期模式：周一至周日各可多时段 -->
        <div v-if="hoursMode === 'week'" class="hours-week">
          <div v-for="(day, idx) in WEEKDAYS" :key="idx" class="hours-day-row">
            <div class="hours-day-label">{{ day }}</div>
            <div class="hours-day-slots">
              <div v-for="(slot, si) in weekSlots[idx]" :key="si" class="hours-slot">
                <el-time-select
                  v-model="slot.open_time"
                  start="00:00"
                  step="00:30"
                  end="23:30"
                  placeholder="开始"
                  :disabled="hoursSaving"
                />
                <span class="hours-tilde">~</span>
                <el-time-select
                  v-model="slot.close_time"
                  start="00:00"
                  step="00:30"
                  end="23:30"
                  placeholder="结束"
                  :disabled="hoursSaving"
                />
                <el-button
                  link
                  type="danger"
                  :icon="Delete"
                  :disabled="hoursSaving"
                  @click="removeWeekSlot(idx, si)"
                />
              </div>
              <el-button link type="primary" :icon="Plus" :disabled="hoursSaving" @click="addWeekSlot(idx)">
                添加时段
              </el-button>
            </div>
          </div>
        </div>

        <!-- 每天通用模式 -->
        <div v-else class="hours-daily">
          <div class="hours-day-row">
            <div class="hours-day-label">每天</div>
            <div class="hours-day-slots">
              <div v-for="(slot, si) in dailySlots" :key="si" class="hours-slot">
                <el-time-select
                  v-model="slot.open_time"
                  start="00:00"
                  step="00:30"
                  end="23:30"
                  placeholder="开始"
                  :disabled="hoursSaving"
                />
                <span class="hours-tilde">~</span>
                <el-time-select
                  v-model="slot.close_time"
                  start="00:00"
                  step="00:30"
                  end="23:30"
                  placeholder="结束"
                  :disabled="hoursSaving"
                />
                <el-button
                  link
                  type="danger"
                  :icon="Delete"
                  :disabled="hoursSaving"
                  @click="removeDailySlot(si)"
                />
              </div>
              <el-button link type="primary" :icon="Plus" :disabled="hoursSaving" @click="addDailySlot">
                添加时段
              </el-button>
            </div>
          </div>
        </div>

        <!-- 未配置提示 -->
        <el-empty
          v-if="!hasAnyHour"
          description="尚未配置开放时间（阶段四按不可预约处理）"
          :image-size="60"
        />
      </div>

      <template #footer>
        <el-button @click="hoursVisible = false" :disabled="hoursSaving">取消</el-button>
        <el-button type="primary" :loading="hoursSaving" @click="saveHours">保存</el-button>
      </template>
    </el-dialog>

    <!-- 维护窗口对话框 -->
    <el-dialog
      v-model="maintenanceVisible"
      :title="`维护窗口 - ${maintenanceVenueName}`"
      width="720px"
      @closed="resetMaintenance"
    >
      <!-- 创建表单 -->
      <el-form :model="maintenanceForm" label-width="90px">
        <el-form-item label="开始时间" required>
          <el-date-picker
            v-model="maintenanceForm.start_at"
            type="datetime"
            placeholder="选择维护开始时间"
            value-format="YYYY-MM-DDTHH:mm:ss"
            :disabled-date="disablePastDate"
            style="width: 100%"
          />
        </el-form-item>
        <el-form-item label="结束时间" required>
          <el-date-picker
            v-model="maintenanceForm.end_at"
            type="datetime"
            placeholder="选择维护结束时间"
            value-format="YYYY-MM-DDTHH:mm:ss"
            :disabled-date="disablePastDate"
            style="width: 100%"
          />
        </el-form-item>
        <el-form-item label="维护原因">
          <el-input
            v-model="maintenanceForm.reason"
            type="textarea"
            :rows="2"
            maxlength="255"
            placeholder="请输入维护原因（可选）"
          />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :loading="maintenanceSaving" @click="submitMaintenance">
            创建维护窗口
          </el-button>
          <span class="maintenance-tip">
            创建不会自动取消或修改已有预约，仅提示受影响预约
          </span>
        </el-form-item>
      </el-form>

      <!-- 受影响预约结果 -->
      <div v-if="maintenanceResult" class="maintenance-result">
        <el-alert
          :type="maintenanceResult.affected_count > 0 ? 'warning' : 'success'"
          :closable="false"
          show-icon
          :title="
            maintenanceResult.affected_count > 0
              ? `有 ${maintenanceResult.affected_count} 条预约与该维护窗口时间重叠，请留意处理`
              : '该维护窗口与现有预约无冲突'
          "
        />
        <el-table
          v-if="maintenanceResult.affected_count > 0"
          :data="maintenanceResult.affected_bookings"
          border
          size="small"
          style="margin-top: 12px"
        >
          <el-table-column prop="booking_no" label="预约编号" min-width="140" />
          <el-table-column prop="user_name" label="预约人" min-width="100" />
          <el-table-column prop="start_at" label="开始时间" min-width="160" />
          <el-table-column prop="end_at" label="结束时间" min-width="160" />
          <el-table-column label="状态" width="110">
            <template #default="{ row }">
              <el-tag size="small">{{ row.status }}</el-tag>
            </template>
          </el-table-column>
        </el-table>
      </div>

      <!-- 已有维护窗口记录 -->
      <el-divider content-position="left">已有维护窗口</el-divider>
      <div v-loading="maintenanceLoading">
        <el-table :data="maintenanceList" border size="small" empty-text="暂无维护窗口记录">
          <el-table-column prop="start_at" label="开始时间" min-width="160" />
          <el-table-column prop="end_at" label="结束时间" min-width="160" />
          <el-table-column prop="reason" label="原因" min-width="140" show-overflow-tooltip />
        </el-table>
      </div>

      <template #footer>
        <el-button @click="maintenanceVisible = false">关闭</el-button>
      </template>
    </el-dialog>

    <!-- 特殊预约条件配置对话框 -->
    <el-dialog
      v-model="specialRulesVisible"
      :title="`特殊预约条件 - ${specialRulesVenueName}`"
      width="680px"
      @closed="resetSpecialRules"
    >
      <el-alert
        type="info"
        :closable="false"
        show-icon
        title="任意一项条件命中，预约即进入待审批；由学院管理员配置。"
        style="margin-bottom: 16px"
      />

      <div v-loading="specialRulesLoading">
        <!-- 规则一：人数阈值 -->
        <el-card shadow="never" class="special-rule-card">
          <div class="special-rule-head">
            <el-switch v-model="participantsEnabled" :disabled="specialRulesSaving" />
            <span class="special-rule-title">预约人数达到阈值</span>
          </div>
          <div v-if="participantsEnabled" class="special-rule-body">
            <div class="special-rule-field">
              <span class="special-rule-label">人数阈值</span>
              <el-input-number
                v-model="participantsThreshold"
                :min="1"
                :max="99999"
                controls-position="right"
                :disabled="specialRulesSaving"
                placeholder="如 30"
                style="width: 200px"
              />
              <span class="special-rule-hint">预约人数 ≥ 阈值时命中</span>
            </div>
          </div>
        </el-card>

        <!-- 规则二：活动类型 -->
        <el-card shadow="never" class="special-rule-card">
          <div class="special-rule-head">
            <el-switch v-model="activityEnabled" :disabled="specialRulesSaving" />
            <span class="special-rule-title">特定活动用途需审批</span>
          </div>
          <div v-if="activityEnabled" class="special-rule-body">
            <el-checkbox-group v-model="activityTypes" :disabled="specialRulesSaving">
              <el-checkbox v-for="a in ACTIVITY_OPTIONS" :key="a.value" :label="a.value">
                {{ a.label }}
              </el-checkbox>
            </el-checkbox-group>
          </div>
        </el-card>

        <!-- 规则三：校外人员 -->
        <el-card shadow="never" class="special-rule-card">
          <div class="special-rule-head">
            <el-switch v-model="externalEnabled" :disabled="specialRulesSaving" />
            <span class="special-rule-title">涉及校外人员需审批</span>
          </div>
          <div v-if="externalEnabled" class="special-rule-body">
            <span class="special-rule-hint">预约含校外人员（has_external_participants=true）时命中</span>
          </div>
        </el-card>

        <!-- 规则四：特殊设备/布置 -->
        <el-card shadow="never" class="special-rule-card">
          <div class="special-rule-head">
            <el-switch v-model="equipmentEnabled" :disabled="specialRulesSaving" />
            <span class="special-rule-title">特殊设备或场地布置需审批</span>
          </div>
          <div v-if="equipmentEnabled" class="special-rule-body">
            <el-checkbox-group v-model="equipmentTypes" :disabled="specialRulesSaving">
              <el-checkbox v-for="e in EQUIPMENT_OPTIONS" :key="e.value" :label="e.value">
                {{ e.label }}
              </el-checkbox>
            </el-checkbox-group>
          </div>
        </el-card>

        <el-empty
          v-if="!hasAnySpecialRule"
          description="尚未配置特殊预约条件"
          :image-size="60"
        />
      </div>

      <template #footer>
        <el-button @click="specialRulesVisible = false" :disabled="specialRulesSaving">取消</el-button>
        <el-button type="primary" :loading="specialRulesSaving" @click="saveSpecialRules">保存</el-button>
      </template>
    </el-dialog>

    <!-- 新增/编辑对话框 -->
    <el-dialog
      v-model="formVisible"
      :title="isEdit ? '编辑场地' : '新增场地'"
      width="640px"
      @closed="resetForm"
    >
      <el-form ref="formRef" :model="form" :rules="rules" label-width="100px">
        <el-form-item label="场地名称" prop="name">
          <el-input v-model="form.name" placeholder="请输入场地名称" maxlength="100" />
        </el-form-item>
        <el-form-item label="可读名称" prop="display_name">
          <el-input
            v-model="form.display_name"
            placeholder="学生端展示名称（可留空，默认用场地名称）"
            maxlength="100"
          />
        </el-form-item>
        <el-form-item label="分类" prop="category">
          <el-select v-model="form.category" placeholder="选择分类" clearable style="width: 100%">
            <el-option
              v-for="c in CATEGORY_OPTIONS"
              :key="c.value"
              :label="c.label"
              :value="c.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="建筑/区域" prop="building">
          <el-input v-model="form.building" placeholder="建筑或区域名称（可选）" maxlength="100" />
        </el-form-item>
        <el-form-item label="楼层" prop="floor">
          <el-input v-model="form.floor" placeholder="楼层（可选）" maxlength="32" />
        </el-form-item>
        <el-form-item label="房间号" prop="room_label">
          <el-input v-model="form.room_label" placeholder="房间号/位置标识（可选）" maxlength="64" />
        </el-form-item>
        <el-form-item label="位置" prop="location">
          <el-input v-model="form.location" placeholder="请输入位置（可选）" maxlength="200" />
        </el-form-item>
        <el-form-item label="容量" prop="capacity">
          <el-input-number
            v-model="form.capacity"
            :min="1"
            :max="99999"
            placeholder="容量（可选）"
            controls-position="right"
            style="width: 100%"
          />
        </el-form-item>
        <el-form-item label="已配设备" prop="equipment">
          <el-checkbox-group v-model="form.equipment">
            <el-checkbox v-for="e in VENUE_EQUIPMENT_OPTIONS" :key="e.value" :label="e.value">
              {{ e.label }}
            </el-checkbox>
          </el-checkbox-group>
        </el-form-item>
        <el-form-item label="场地图片" prop="image_url">
          <div class="image-upload">
            <el-input v-model="form.image_url" placeholder="图片 URL（或点击右侧上传）" />
            <el-upload
              :show-file-list="false"
              :http-request="handleImageUpload"
              :before-upload="beforeImageUpload"
              accept="image/*"
            >
              <el-button :loading="imageUploading" type="primary" plain>上传图片</el-button>
            </el-upload>
          </div>
          <div v-if="form.image_url" class="image-preview">
            <el-image :src="form.image_url" fit="cover" style="width: 160px; height: 100px; border-radius: 6px" />
          </div>
        </el-form-item>
        <el-form-item label="描述" prop="description">
          <el-input
            v-model="form.description"
            type="textarea"
            :rows="3"
            placeholder="请输入描述（可选）"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="formVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitForm">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Search, Delete } from '@element-plus/icons-vue'
import {
  listVenues,
  getVenue,
  createVenue,
  updateVenue,
  changeVenueStatus,
  changeVenuePublication,
  getVenueHours,
  replaceVenueHours,
  listVenueMaintenance,
  createVenueMaintenance,
  getVenueSpecialRules,
  replaceVenueSpecialRules,
  uploadImage,
} from '@/api'
import { useUserStore } from '@/stores/user'
import { ROLE_COLLEGE_ADMIN, ROLE_VENUE_ADMIN } from '@/config/roles'

const userStore = useUserStore()

// 权限展示控制（仅前端交互，后端才是最终授权）。
const role = computed(() => userStore.role)
// 新增：仅学院管理员。
const canCreate = computed(() => role.value === ROLE_COLLEGE_ADMIN)
// 编辑：学院管理员 / 场地管理员。
const canEdit = computed(() => [ROLE_COLLEGE_ADMIN, ROLE_VENUE_ADMIN].includes(role.value))
// 启停用：仅学院管理员。
const canChangeStatus = computed(() => role.value === ROLE_COLLEGE_ADMIN)
// 发布/下架：仅学院管理员。
const canChangePublication = computed(() => role.value === ROLE_COLLEGE_ADMIN)
// 特殊预约条件配置：仅学院管理员。
const canConfigSpecialRules = computed(() => role.value === ROLE_COLLEGE_ADMIN)

// 分类 / 设备 / 发布状态枚举（与后端 venue_catalog.py 一致）。
const CATEGORY_OPTIONS = [
  { value: 'STUDY_ROOM', label: '自习空间' },
  { value: 'GROUP_ROOM', label: '小组研讨室' },
  { value: 'ACTIVITY_ROOM', label: '活动空间' },
  { value: 'CLASSROOM', label: '普通教室' },
  { value: 'OTHER', label: '其他场地' },
]
const CATEGORY_LABELS = Object.fromEntries(CATEGORY_OPTIONS.map((c) => [c.value, c.label]))
const VENUE_EQUIPMENT_OPTIONS = [
  { value: 'WHITEBOARD', label: '白板' },
  { value: 'PROJECTOR', label: '投影仪' },
  { value: 'AIR_CONDITIONER', label: '空调' },
  { value: 'WIFI', label: '无线网络' },
  { value: 'POWER_OUTLET', label: '电源插座' },
  { value: 'COMPUTER', label: '电脑终端' },
]
const VENUE_EQUIPMENT_LABELS = Object.fromEntries(VENUE_EQUIPMENT_OPTIONS.map((e) => [e.value, e.label]))
const PUBLICATION_LABELS = { DRAFT: '草稿', PUBLISHED: '已发布', DISABLED: '已下架' }

function categoryText(code) {
  return CATEGORY_LABELS[code] || code || '—'
}

function equipmentText(code) {
  return VENUE_EQUIPMENT_LABELS[code] || code
}

function publicationText(code) {
  return PUBLICATION_LABELS[code] || '草稿'
}

function publicationTagType(code) {
  return code === 'PUBLISHED' ? 'success' : code === 'DISABLED' ? 'info' : 'warning'
}

// 列表状态
const loading = ref(false)
const items = ref([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(20)
const keyword = ref('')
const statusFilter = ref('')
const categoryFilter = ref('')
const publicationFilter = ref('')

// 详情（真实数据聚合）
const detailVisible = ref(false)
const detailLoading = ref(false)
const detailId = ref(null)
const detail = ref({})
const detailError = ref('') // 场地详情整体加载失败
const detailHours = ref([]) // 开放时间（来自 getVenue.weekly_hours）
const detailMaintenance = ref([]) // 维护窗口
const detailSpecialRules = ref([]) // 特殊预约条件
const hoursError = ref('') // 开放时间块加载失败/无权限提示
const maintenanceError = ref('') // 维护窗口块加载失败/无权限提示
const specialRulesError = ref('') // 特殊条件块加载失败/无权限提示

// 表单
const formVisible = ref(false)
const isEdit = ref(false)
const submitting = ref(false)
const formRef = ref(null)
const imageUploading = ref(false)
const form = reactive({
  id: null,
  name: '',
  display_name: '',
  category: '',
  building: '',
  floor: '',
  room_label: '',
  location: '',
  capacity: null,
  equipment: [],
  image_url: '',
  description: '',
})

const rules = {
  name: [{ required: true, message: '请输入场地名称', trigger: 'blur' }],
}

async function loadData() {
  loading.value = true
  try {
    const params = {
      page: page.value,
      page_size: pageSize.value,
    }
    if (keyword.value) params.keyword = keyword.value
    if (statusFilter.value) params.status = statusFilter.value
    if (categoryFilter.value) params.category = categoryFilter.value
    if (publicationFilter.value) params.publication_status = publicationFilter.value
    const data = await listVenues(params)
    items.value = data.items || []
    total.value = data.total || 0
  } catch (err) {
    ElMessage.error(err.message || '加载场地列表失败')
  } finally {
    loading.value = false
  }
}

function handleSearch() {
  page.value = 1
  loadData()
}

function handleSizeChange() {
  page.value = 1
  loadData()
}

// 星期名称（0=周一 … 6=周日），供列表摘要与详情/开放时间共用。
const WEEKDAYS = ['周一', '周二', '周三', '周四', '周五', '周六', '周日']

function openDetail(row) {
  detailId.value = row.id
  detailVisible.value = true
  loadDetail(row.id)
}

// 加载详情：真实 API 聚合场地 + 开放时间 + 维护窗口 + 特殊条件。
async function loadDetail(id) {
  detailLoading.value = true
  detailError.value = ''
  hoursError.value = ''
  maintenanceError.value = ''
  specialRulesError.value = ''
  detailHours.value = []
  detailMaintenance.value = []
  detailSpecialRules.value = []
  try {
    // 场地详情（公开接口，含 weekly_hours）。
    const venue = await getVenue(id)
    detail.value = venue
    detailHours.value = venue.weekly_hours || []

    // 维护窗口 + 特殊条件并行获取，互不阻塞；403 与网络失败分别标记。
    const [maintResult, rulesResult] = await Promise.allSettled([
      listVenueMaintenance(id),
      getVenueSpecialRules(id),
    ])

    if (maintResult.status === 'fulfilled') {
      detailMaintenance.value = maintResult.value.items || []
    } else {
      maintenanceError.value = describeBlockError(maintResult.reason)
    }

    if (rulesResult.status === 'fulfilled') {
      detailSpecialRules.value = rulesResult.value.rules || []
    } else {
      specialRulesError.value = describeBlockError(rulesResult.reason)
    }
  } catch (err) {
    detailError.value = err.message || '加载场地详情失败'
  } finally {
    detailLoading.value = false
  }
}

// 区分 403 无权限 / 其他错误（网络、404、500 等）。
function describeBlockError(reason) {
  if (reason && reason.httpStatus === 403) {
    return '当前角色无查看权限'
  }
  if (reason && reason.message) {
    return `加载失败：${reason.message}`
  }
  return '加载失败'
}

function resetDetail() {
  detailId.value = null
  detail.value = {}
  detailError.value = ''
  detailHours.value = []
  detailMaintenance.value = []
  detailSpecialRules.value = []
  hoursError.value = ''
  maintenanceError.value = ''
  specialRulesError.value = ''
}

// 开放时间摘要（列表列）：每天通用 / 星期 + 全部时段。
function hasHoursText(hours) {
  return Array.isArray(hours) && hours.length > 0
}

function formatHoursSummary(hours) {
  if (!Array.isArray(hours) || hours.length === 0) return ''
  const parts = []
  // 每天通用（weekday=null）。
  const daily = hours.filter((h) => h.weekday == null)
  if (daily.length) {
    parts.push(`每天 ${daily.map((h) => `${h.open_time}~${h.close_time}`).join('、')}`)
  }
  // 具体星期，按 weekday 分组保序。
  for (let wd = 0; wd <= 6; wd++) {
    const dayHours = hours.filter((h) => h.weekday === wd)
    if (dayHours.length) {
      parts.push(
        `${WEEKDAYS[wd]} ${dayHours.map((h) => `${h.open_time}~${h.close_time}`).join('、')}`,
      )
    }
  }
  return parts.join('；')
}

// 特殊条件中文名（与后端 core/special_rules.py 枚举一致）。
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
const EQUIPMENT_LABELS = {
  PROFESSIONAL_AUDIO: '专业音响',
  MULTIPLE_WIRELESS_MICROPHONES: '多套无线麦克风',
  SPECIAL_SEATING_LAYOUT: '特殊桌椅布置',
  EXTRA_EQUIPMENT: '额外设备借用',
}

function formatRuleName(rule) {
  if (!rule.is_enabled) return `${RULE_NAMES[rule.rule_type] || rule.rule_type}（未启用）`
  return RULE_NAMES[rule.rule_type] || rule.rule_type
}

function formatRuleValue(rule) {
  if (!rule.is_enabled) return '—'
  const cfg = rule.config || {}
  if (rule.rule_type === 'PARTICIPANTS_THRESHOLD') {
    return `≥ ${cfg.min_participants ?? '?'} 人`
  }
  if (rule.rule_type === 'ACTIVITY_TYPE') {
    return (cfg.activity_types || []).map((t) => ACTIVITY_LABELS[t] || t).join('、')
  }
  if (rule.rule_type === 'EXTERNAL_PARTICIPANTS') {
    return '命中'
  }
  if (rule.rule_type === 'SPECIAL_EQUIPMENT') {
    return (cfg.equipment_types || []).map((t) => EQUIPMENT_LABELS[t] || t).join('、')
  }
  return JSON.stringify(cfg)
}

// 操作成功后，若详情对话框正展示同一场地则刷新详情（保持数据一致）。
function refreshDetailIfOpen(venueId) {
  if (detailVisible.value && detailId.value === venueId) {
    loadDetail(venueId)
  }
}

function openCreate() {
  isEdit.value = false
  resetForm()
  formVisible.value = true
}

function openEdit(row) {
  isEdit.value = true
  form.id = row.id
  form.name = row.name
  form.display_name = row.display_name || ''
  form.category = row.category || ''
  form.building = row.building || ''
  form.floor = row.floor || ''
  form.room_label = row.room_label || ''
  form.location = row.location || ''
  form.capacity = row.capacity
  form.equipment = row.equipment || []
  form.image_url = row.image_url || ''
  form.description = row.description || ''
  formVisible.value = true
}

function resetForm() {
  form.id = null
  form.name = ''
  form.display_name = ''
  form.category = ''
  form.building = ''
  form.floor = ''
  form.room_label = ''
  form.location = ''
  form.capacity = null
  form.equipment = []
  form.image_url = ''
  form.description = ''
  imageUploading.value = false
  if (formRef.value) formRef.value.clearValidate()
}

async function submitForm() {
  if (!formRef.value) return
  await formRef.value.validate()
  submitting.value = true
  try {
    const payload = {
      name: form.name,
      display_name: form.display_name || null,
      category: form.category || null,
      building: form.building || null,
      floor: form.floor || null,
      room_label: form.room_label || null,
      location: form.location || null,
      capacity: form.capacity,
      equipment: form.equipment.length ? form.equipment : null,
      image_url: form.image_url || null,
      description: form.description || null,
    }
    if (isEdit.value) {
      await updateVenue(form.id, payload)
      ElMessage.success('修改成功')
    } else {
      await createVenue(payload)
      ElMessage.success('新增成功（草稿状态，需发布后才学生可见）')
    }
    formVisible.value = false
    loadData()
    refreshDetailIfOpen(form.id)
  } catch (err) {
    ElMessage.error(err.message || '保存失败')
  } finally {
    submitting.value = false
  }
}

// 发布/下架。
async function togglePublication(row) {
  const target =
    row.publication_status === 'PUBLISHED'
      ? 'DISABLED'
      : 'PUBLISHED'
  const actionText = target === 'PUBLISHED' ? '发布' : '下架'
  try {
    await ElMessageBox.confirm(
      target === 'PUBLISHED'
        ? `确定发布场地「${row.name}」吗？发布后学生端即可查询该场地。`
        : `确定下架场地「${row.name}」吗？下架后学生公开列表不再返回该场地。`,
      `${actionText}确认`,
      { type: 'warning' },
    )
  } catch {
    return
  }
  try {
    await changeVenuePublication(row.id, target)
    ElMessage.success(`${actionText}成功`)
    loadData()
    refreshDetailIfOpen(row.id)
  } catch (err) {
    ElMessage.error(err.message || `${actionText}失败`)
  }
}

// 图片上传（真实上传到对象存储，返回 URL 回填表单）。
function beforeImageUpload(file) {
  const isImage = file.type.startsWith('image/')
  if (!isImage) {
    ElMessage.error('仅支持图片文件')
    return false
  }
  const maxSize = 5 * 1024 * 1024 // 5MB
  if (file.size > maxSize) {
    ElMessage.error('图片大小不能超过 5MB')
    return false
  }
  return true
}

async function handleImageUpload(options) {
  imageUploading.value = true
  try {
    const fd = new FormData()
    fd.append('file', options.file)
    const data = await uploadImage(fd)
    // 数据库统一保存对象 key（object_key），展示时由后端签名生成可访问 URL。
    form.image_url = data.object_key || data.url || ''
    ElMessage.success('图片上传成功')
  } catch (err) {
    ElMessage.error(err.message || '图片上传失败')
  } finally {
    imageUploading.value = false
  }
}

async function toggleStatus(row) {
  const target = row.status === 'ENABLED' ? 'DISABLED' : 'ENABLED'
  const actionText = target === 'ENABLED' ? '启用' : '停用'
  try {
    await ElMessageBox.confirm(
      `确定${actionText}场地「${row.name}」吗？${target === 'DISABLED' ? '停用后该场地不可被预约。' : ''}`,
      `${actionText}确认`,
      { type: 'warning' },
    )
  } catch {
    return // 用户取消
  }
  try {
    await changeVenueStatus(row.id, target)
    ElMessage.success(`${actionText}成功`)
    loadData()
    refreshDetailIfOpen(row.id)
  } catch (err) {
    ElMessage.error(err.message || `${actionText}失败`)
  }
}

// ============ 开放时间（S3-3） ============

const hoursVisible = ref(false)
const hoursLoading = ref(false)
const hoursSaving = ref(false)
const hoursVenueId = ref(null)
const hoursVenueName = ref('')
const hoursMode = ref('week') // 'week' | 'daily'

// 按星期模式：7 天，每天若干时段。
const weekSlots = ref(WEEKDAYS.map(() => []))
// 每天通用模式：若干时段（weekday=null）。
const dailySlots = ref([])

const hasAnyHour = computed(() => {
  if (hoursMode.value === 'week') {
    return weekSlots.value.some((slots) => slots.length > 0)
  }
  return dailySlots.value.length > 0
})

function newSlot() {
  return { open_time: '', close_time: '' }
}

function addWeekSlot(idx) {
  weekSlots.value[idx].push(newSlot())
}

function removeWeekSlot(idx, si) {
  weekSlots.value[idx].splice(si, 1)
}

function addDailySlot() {
  dailySlots.value.push(newSlot())
}

function removeDailySlot(si) {
  dailySlots.value.splice(si, 1)
}

// 打开时：拉取真实开放时间，按 weekday 分布到对应星期 / 通用槽。
async function openHours(row) {
  // 必须先重置再赋值：resetHours() 会清空 hoursVenueId / hoursVenueName，
  // 若顺序颠倒会丢失场地上下文，导致标题缺名且保存时 venueId 为 null 而静默失败。
  resetHours()
  hoursVenueId.value = row.id
  hoursVenueName.value = row.name
  hoursVisible.value = true
  hoursLoading.value = true
  try {
    const data = await getVenueHours(row.id)
    const list = data.hours || []
    const hasDaily = list.some((h) => h.weekday == null)
    const hasWeek = list.some((h) => h.weekday != null)
    if (hasDaily) {
      hoursMode.value = 'daily'
      dailySlots.value = list
        .filter((h) => h.weekday == null)
        .map((h) => ({ open_time: h.open_time, close_time: h.close_time }))
    } else {
      hoursMode.value = 'week'
      weekSlots.value = WEEKDAYS.map((_, idx) =>
        list
          .filter((h) => h.weekday === idx)
          .map((h) => ({ open_time: h.open_time, close_time: h.close_time })),
      )
    }
    // 后端已保证不混用，但防御性处理混用情况（优先 week）。
    if (hasDaily && hasWeek) {
      hoursMode.value = 'week'
      weekSlots.value = WEEKDAYS.map((_, idx) =>
        list
          .filter((h) => h.weekday === idx)
          .map((h) => ({ open_time: h.open_time, close_time: h.close_time })),
      )
    }
  } catch (err) {
    ElMessage.error(err.message || '加载开放时间失败')
  } finally {
    hoursLoading.value = false
  }
}

function resetHours() {
  hoursVenueId.value = null
  hoursVenueName.value = ''
  hoursMode.value = 'week'
  weekSlots.value = WEEKDAYS.map(() => [])
  dailySlots.value = []
}

function onModeChange() {
  // 切换模式时清空另一侧的数据（互斥）。
  if (hoursMode.value === 'week') {
    dailySlots.value = []
  } else {
    weekSlots.value = WEEKDAYS.map(() => [])
  }
}

// 组装提交的 hours 数组。
function buildHoursPayload() {
  if (hoursMode.value === 'daily') {
    return dailySlots.value
      .filter((s) => s.open_time && s.close_time)
      .map((s) => ({ weekday: null, open_time: s.open_time, close_time: s.close_time }))
  }
  const result = []
  weekSlots.value.forEach((slots, idx) => {
    slots
      .filter((s) => s.open_time && s.close_time)
      .forEach((s) => result.push({ weekday: idx, open_time: s.open_time, close_time: s.close_time }))
  })
  return result
}

// 前端基础校验：时间非空、open < close（重叠/混用由后端最终判定）。
function validateHours() {
  const slots = buildHoursPayload()
  for (const s of slots) {
    if (!s.open_time || !s.close_time) {
      ElMessage.warning('请完整填写每个时段的开始和结束时间')
      return false
    }
    if (s.open_time >= s.close_time) {
      ElMessage.warning(`时段 ${s.open_time} ~ ${s.close_time} 非法：开始时间必须早于结束时间`)
      return false
    }
  }
  return true
}

async function saveHours() {
  if (!hoursVenueId.value) return
  if (!validateHours()) return
  hoursSaving.value = true
  try {
    const hours = buildHoursPayload()
    await replaceVenueHours(hoursVenueId.value, hours)
    ElMessage.success('开放时间保存成功')
    hoursVisible.value = false
    // 保存后重新读取数据库真实配置。
    loadData()
    refreshDetailIfOpen(hoursVenueId.value)
  } catch (err) {
    ElMessage.error(err.message || '保存开放时间失败')
  } finally {
    hoursSaving.value = false
  }
}

// ============ 维护窗口（S3-4） ============

const maintenanceVisible = ref(false)
const maintenanceLoading = ref(false)
const maintenanceSaving = ref(false)
const maintenanceVenueId = ref(null)
const maintenanceVenueName = ref('')
const maintenanceForm = reactive({
  start_at: '',
  end_at: '',
  reason: '',
})
const maintenanceList = ref([])
const maintenanceResult = ref(null) // 创建后的 affected_bookings 结果

// 禁止选择过去的日期。
function disablePastDate(date) {
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  return date < today
}

async function openMaintenance(row) {
  // 同 openHours：先重置再赋值，避免 maintenanceVenueId 被清空导致提交打到 null。
  resetMaintenance()
  maintenanceVenueId.value = row.id
  maintenanceVenueName.value = row.name
  maintenanceVisible.value = true
  await loadMaintenanceList()
}

async function loadMaintenanceList() {
  maintenanceLoading.value = true
  try {
    const data = await listVenueMaintenance(maintenanceVenueId.value)
    maintenanceList.value = data.items || []
  } catch (err) {
    ElMessage.error(err.message || '加载维护窗口记录失败')
  } finally {
    maintenanceLoading.value = false
  }
}

function resetMaintenance() {
  maintenanceVenueId.value = null
  maintenanceVenueName.value = ''
  maintenanceForm.start_at = ''
  maintenanceForm.end_at = ''
  maintenanceForm.reason = ''
  maintenanceList.value = []
  maintenanceResult.value = null
}

// 维护时间统一按「北京时间」提交：显式补 +08:00 偏移。
// 不能用 Date#toISOString()——那会把北京时间换算成 UTC，导致入库时间比管理员选择的时间早 8 小时
// （S3-7 浏览器验收发现的缺陷）。
function toBeijingIso(v) {
  const p = (n) => String(n).padStart(2, '0')
  let s
  if (v instanceof Date) {
    s = `${v.getFullYear()}-${p(v.getMonth() + 1)}-${p(v.getDate())}`
      + `T${p(v.getHours())}:${p(v.getMinutes())}:${p(v.getSeconds())}`
  } else {
    s = String(v).slice(0, 19).replace(' ', 'T')
  }
  return `${s}+08:00`
}

async function submitMaintenance() {
  if (!maintenanceForm.start_at || !maintenanceForm.end_at) {
    ElMessage.warning('请选择维护开始和结束时间')
    return
  }
  if (maintenanceForm.start_at >= maintenanceForm.end_at) {
    ElMessage.warning('维护开始时间必须早于结束时间')
    return
  }
  maintenanceSaving.value = true
  try {
    const data = await createVenueMaintenance(maintenanceVenueId.value, {
      start_at: toBeijingIso(maintenanceForm.start_at),
      end_at: toBeijingIso(maintenanceForm.end_at),
      reason: maintenanceForm.reason || null,
    })
    maintenanceResult.value = data
    ElMessage.success('维护窗口创建成功')
    // 清空表单，刷新记录列表。
    maintenanceForm.start_at = ''
    maintenanceForm.end_at = ''
    maintenanceForm.reason = ''
    await loadMaintenanceList()
    refreshDetailIfOpen(maintenanceVenueId.value)
  } catch (err) {
    ElMessage.error(err.message || '创建维护窗口失败')
  } finally {
    maintenanceSaving.value = false
  }
}

// ============ 特殊预约条件（S3-5） ============

// 第一版固定枚举（与后端 core/special_rules.py 保持一致）。
const ACTIVITY_OPTIONS = [
  { value: 'ACADEMIC_LECTURE', label: '学术讲座' },
  { value: 'COMPETITION', label: '竞赛活动' },
  { value: 'COLLEGE_OFFICIAL_EVENT', label: '学院正式活动' },
  { value: 'CLUB_LARGE_EVENT', label: '社团大型活动' },
]
const EQUIPMENT_OPTIONS = [
  { value: 'PROFESSIONAL_AUDIO', label: '专业音响' },
  { value: 'MULTIPLE_WIRELESS_MICROPHONES', label: '多套无线麦克风' },
  { value: 'SPECIAL_SEATING_LAYOUT', label: '特殊桌椅布置' },
  { value: 'EXTRA_EQUIPMENT', label: '额外设备借用' },
]

const RULE_PARTICIPANTS = 'PARTICIPANTS_THRESHOLD'
const RULE_ACTIVITY = 'ACTIVITY_TYPE'
const RULE_EXTERNAL = 'EXTERNAL_PARTICIPANTS'
const RULE_EQUIPMENT = 'SPECIAL_EQUIPMENT'

const specialRulesVisible = ref(false)
const specialRulesLoading = ref(false)
const specialRulesSaving = ref(false)
const specialRulesVenueId = ref(null)
const specialRulesVenueName = ref('')

// 各规则的开关与配置。
const participantsEnabled = ref(false)
const participantsThreshold = ref(30)
const activityEnabled = ref(false)
const activityTypes = ref([])
const externalEnabled = ref(false)
const equipmentEnabled = ref(false)
const equipmentTypes = ref([])

const hasAnySpecialRule = computed(() => {
  return participantsEnabled.value || activityEnabled.value || externalEnabled.value || equipmentEnabled.value
})

// 从后端 rules 列表填充本地表单状态。
function applySpecialRules(rules) {
  participantsEnabled.value = false
  participantsThreshold.value = 30
  activityEnabled.value = false
  activityTypes.value = []
  externalEnabled.value = false
  equipmentEnabled.value = false
  equipmentTypes.value = []

  for (const r of rules || []) {
    if (!r.is_enabled) continue
    if (r.rule_type === RULE_PARTICIPANTS) {
      participantsEnabled.value = true
      participantsThreshold.value = r.config?.min_participants ?? 30
    } else if (r.rule_type === RULE_ACTIVITY) {
      activityEnabled.value = true
      activityTypes.value = r.config?.activity_types || []
    } else if (r.rule_type === RULE_EXTERNAL) {
      externalEnabled.value = true
    } else if (r.rule_type === RULE_EQUIPMENT) {
      equipmentEnabled.value = true
      equipmentTypes.value = r.config?.equipment_types || []
    }
  }
}

async function openSpecialRules(row) {
  // 同 openHours：先重置再赋值，避免 specialRulesVenueId 被清空导致保存静默失效。
  resetSpecialRules()
  specialRulesVenueId.value = row.id
  specialRulesVenueName.value = row.name
  specialRulesVisible.value = true
  specialRulesLoading.value = true
  try {
    const data = await getVenueSpecialRules(row.id)
    applySpecialRules(data.rules || [])
  } catch (err) {
    ElMessage.error(err.message || '加载特殊预约条件失败')
  } finally {
    specialRulesLoading.value = false
  }
}

function resetSpecialRules() {
  specialRulesVenueId.value = null
  specialRulesVenueName.value = ''
  participantsEnabled.value = false
  participantsThreshold.value = 30
  activityEnabled.value = false
  activityTypes.value = []
  externalEnabled.value = false
  equipmentEnabled.value = false
  equipmentTypes.value = []
}

// 组装提交的 rules 数组（整体替换）。
function buildSpecialRulesPayload() {
  const rules = []
  if (participantsEnabled.value) {
    if (!participantsThreshold.value || participantsThreshold.value <= 0) {
      ElMessage.warning('请填写大于 0 的人数阈值')
      return null
    }
    rules.push({
      rule_type: RULE_PARTICIPANTS,
      is_enabled: true,
      config: { min_participants: participantsThreshold.value },
    })
  }
  if (activityEnabled.value) {
    if (activityTypes.value.length === 0) {
      ElMessage.warning('启用活动类型规则时，请至少选择一种活动类型')
      return null
    }
    rules.push({
      rule_type: RULE_ACTIVITY,
      is_enabled: true,
      config: { activity_types: activityTypes.value },
    })
  }
  if (externalEnabled.value) {
    rules.push({ rule_type: RULE_EXTERNAL, is_enabled: true, config: {} })
  }
  if (equipmentEnabled.value) {
    if (equipmentTypes.value.length === 0) {
      ElMessage.warning('启用设备规则时，请至少选择一种设备或布置')
      return null
    }
    rules.push({
      rule_type: RULE_EQUIPMENT,
      is_enabled: true,
      config: { equipment_types: equipmentTypes.value },
    })
  }
  return rules
}

async function saveSpecialRules() {
  if (!specialRulesVenueId.value) return
  const rules = buildSpecialRulesPayload()
  if (rules === null) return
  specialRulesSaving.value = true
  try {
    await replaceVenueSpecialRules(specialRulesVenueId.value, rules)
    ElMessage.success('特殊预约条件保存成功')
    specialRulesVisible.value = false
    refreshDetailIfOpen(specialRulesVenueId.value)
  } catch (err) {
    ElMessage.error(err.message || '保存特殊预约条件失败')
  } finally {
    specialRulesSaving.value = false
  }
}

onMounted(loadData)
</script>

<style scoped>
.venue-page {
  padding: 4px;
}
.toolbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}
.toolbar-left {
  display: flex;
  gap: 12px;
  align-items: center;
}
.pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 16px;
}
.hours-none {
  color: var(--el-text-color-secondary);
}
.detail-block-hint {
  color: var(--el-text-color-secondary);
  font-size: 13px;
  padding: 8px 0;
}
.detail-rules {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.detail-rule-tag {
  line-height: 22px;
  height: auto;
  white-space: normal;
}
.hours-week,
.hours-daily {
  margin-top: 16px;
}
.hours-day-row {
  display: flex;
  align-items: flex-start;
  padding: 8px 0;
  border-bottom: 1px solid var(--el-border-color-lighter);
}
.hours-day-label {
  width: 48px;
  flex-shrink: 0;
  line-height: 32px;
  font-weight: 500;
}
.hours-day-slots {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.hours-slot {
  display: flex;
  align-items: center;
  gap: 8px;
}
.hours-tilde {
  color: var(--el-text-color-secondary);
}
.maintenance-tip {
  margin-left: 12px;
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
.maintenance-result {
  margin-top: 8px;
}
.special-rule-card {
  margin-bottom: 12px;
}
.special-rule-head {
  display: flex;
  align-items: center;
  gap: 12px;
}
.special-rule-title {
  font-weight: 500;
}
.special-rule-body {
  margin-top: 12px;
  padding-left: 4px;
}
.special-rule-field {
  display: flex;
  align-items: center;
  gap: 12px;
}
.special-rule-label {
  color: var(--el-text-color-regular);
}
.special-rule-hint {
  font-size: 12px;
  color: var(--el-text-color-secondary);
}
.image-upload {
  display: flex;
  align-items: center;
  gap: 12px;
  width: 100%;
}
.image-upload .el-input {
  flex: 1;
}
.image-preview {
  margin-top: 8px;
}
</style>
