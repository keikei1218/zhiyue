<template>
  <div class="users-page">
    <el-card shadow="never">
      <template #header><div class="head"><div><h2>用户管理</h2><span>本学院账户与角色</span></div><el-button :icon="Refresh" :loading="loading" @click="load">刷新</el-button></div></template>
      <div class="toolbar"><el-input v-model="keyword" clearable placeholder="搜索当前页姓名、学号或手机号" style="max-width:320px" @keyup.enter="load" @clear="load"/><el-button type="primary" @click="load">查询</el-button></div>
      <el-table v-loading="loading" :data="filtered" stripe empty-text="暂无用户">
        <el-table-column prop="id" label="ID" width="72"/><el-table-column prop="name" label="姓名" min-width="120"/><el-table-column prop="student_no" label="学号" min-width="140"/><el-table-column prop="phone" label="手机号（脱敏）" min-width="150"/><el-table-column label="角色" width="150"><template #default="{row}"><el-tag>{{ roleText(row.role) }}</el-tag></template></el-table-column><el-table-column label="账户状态" width="110"><template #default="{row}"><el-tag :type="row.is_active?'success':'danger'">{{ row.is_active?'正常':'停用' }}</el-tag></template></el-table-column>
        <el-table-column label="操作" width="210" fixed="right"><template #default="{row}"><el-button link type="primary" @click="openRole(row)">调整角色</el-button><el-button link :type="row.is_active?'danger':'success'" :disabled="row.id===currentId" @click="toggleSuspend(row)">{{ row.is_active?'停权':'恢复' }}</el-button></template></el-table-column>
      </el-table>
      <div class="pager"><el-pagination v-model:current-page="page" v-model:page-size="pageSize" :total="total" :page-sizes="[10,20,50,100]" layout="total, sizes, prev, pager, next" @current-change="load" @size-change="load"/></div>
    </el-card>
    <el-dialog v-model="roleVisible" title="调整用户角色" width="440px"><p>{{ selected?.name }}（{{ selected?.student_no || '无学号' }}）</p><el-form label-width="100px"><el-form-item label="角色"><el-select v-model="roleForm.role"><el-option label="学生" value="STUDENT"/><el-option label="场地管理员" value="VENUE_ADMIN"/><el-option label="学院管理员" value="COLLEGE_ADMIN"/></el-select></el-form-item><el-form-item v-if="roleForm.role==='VENUE_ADMIN'" label="授权场地"><el-select v-model="roleForm.venue_id" placeholder="请选择场地"><el-option v-for="v in venues" :key="v.id" :label="v.name" :value="v.id"/></el-select></el-form-item></el-form><template #footer><el-button @click="roleVisible=false">取消</el-button><el-button type="primary" :loading="saving" @click="saveRole">保存</el-button></template></el-dialog>
  </div>
</template>
<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Refresh } from '@element-plus/icons-vue'
import { listUsers, getAdminUser, updateUserRole, suspendUser, listVenues } from '@/api'
import { useUserStore } from '@/stores/user'
const store=useUserStore(), currentId=computed(()=>store.userInfo?.id)
const loading=ref(false), saving=ref(false), items=ref([]), total=ref(0), page=ref(1), pageSize=ref(20), keyword=ref(''), venues=ref([]), selected=ref(null), roleVisible=ref(false), roleForm=ref({role:'STUDENT',venue_id:null})
const filtered=computed(()=>{const q=keyword.value.trim().toLowerCase();return q?items.value.filter(x=>[x.name,x.student_no,x.phone].some(v=>String(v||'').toLowerCase().includes(q))):items.value})
const roleText=r=>({STUDENT:'学生',VENUE_ADMIN:'场地管理员',COLLEGE_ADMIN:'学院管理员'}[r]||r||'未知')
async function load(){loading.value=true;try{const d=await listUsers({page:page.value,page_size:pageSize.value});items.value=d.items||[];total.value=d.total||0}catch(e){ElMessage.error(e.message||'用户列表加载失败')}finally{loading.value=false}}
async function openRole(row){try{selected.value=await getAdminUser(row.id);roleForm.value={role:selected.value.role,venue_id:null};if(row.role==='VENUE_ADMIN'){const d=await listVenues({page:1,page_size:100});venues.value=d.items||[]}roleVisible.value=true}catch(e){ElMessage.error(e.message||'用户详情读取失败')}}
async function saveRole(){if(roleForm.value.role==='VENUE_ADMIN'&&!roleForm.value.venue_id){ElMessage.warning('请选择授权场地');return}saving.value=true;try{await updateUserRole(selected.value.id,{...roleForm.value});ElMessage.success('角色已更新');roleVisible.value=false;await load()}catch(e){ElMessage.error(e.message||'角色更新失败')}finally{saving.value=false}}
async function toggleSuspend(row){try{await ElMessageBox.confirm(`确认${row.is_active?'停权':'恢复'}用户「${row.name}」？`,'请确认',{type:'warning'});await suspendUser(row.id,{suspend:row.is_active});ElMessage.success('操作完成');await load()}catch(e){if(e!=='cancel')ElMessage.error(e.message||'操作失败')}}
onMounted(load)
</script>
<style scoped>.head{display:flex;align-items:center;justify-content:space-between}.head h2{margin:0 0 6px;color:#653d30}.head span{color:#8c6a5c}.toolbar{display:flex;gap:12px;margin-bottom:18px}.pager{display:flex;justify-content:flex-end;margin-top:18px}</style>
