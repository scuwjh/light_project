<template>
  <div class="manual-annotation">
    <!-- Workflow Steps -->
    <WorkflowSteps :active="2" status="process" style="margin-bottom: 20px" />

    <el-card>
      <template #header>
        <div class="header">
          <div class="header-left">
            <el-button @click="goBackToTaskManagement" style="margin-right: 10px">
              <el-icon><ArrowLeft /></el-icon>
              Back to Tasks
            </el-button>
            <h2>Manual Annotation</h2>
          </div>
          <el-button type="primary" @click="refreshList">
            <el-icon><Refresh /></el-icon>
            Refresh
          </el-button>
        </div>
      </template>

      <!-- Filter Bar -->
      <div class="filter-bar">
        <el-form :inline="true" :model="filters" size="default">
          <el-form-item label="Task">
            <el-select
              v-model="filters.task_id"
              placeholder="Select Task"
              clearable
              style="width: 200px"
              @change="handleFilterChange"
            >
              <el-option
                v-for="task in tasks"
                :key="task.task_id"
                :label="task.name"
                :value="task.task_id"
              />
            </el-select>
          </el-form-item>

          <el-form-item label="Keywords">
            <el-input
              v-model="filters.keywords"
              placeholder="Search..."
              style="width: 200px"
              clearable
            />
          </el-form-item>

          <el-form-item>
            <el-button type="primary" @click="handleSearch">Search</el-button>
            <el-button @click="handleReset">Reset</el-button>
          </el-form-item>
        </el-form>
      </div>

      <!-- Data Table -->
      <el-table
        v-loading="loading"
        :data="contextsList"
        stripe
        style="width: 100%"
      >
        <el-table-column type="index" label="#" width="60" />

        <el-table-column prop="uuid" label="UUID" width="280">
          <template #default="{ row }">
            <div class="text-content">{{ row.uuid || '-' }}</div>
          </template>
        </el-table-column>

        <el-table-column prop="strategy" label="Strategy" width="150">
          <template #default="{ row }">
            <div class="text-content">{{ row.strategy || '-' }}</div>
          </template>
        </el-table-column>

        <el-table-column prop="order_datetime" label="Order DateTime" width="170">
          <template #default="{ row }">
            <div class="text-content">{{ row.order_datetime || '-' }}</div>
          </template>
        </el-table-column>

        <el-table-column prop="tags" label="Tags" width="150">
          <template #default="{ row }">
            <el-tag
              v-for="tag in (row.tags || []).slice(0, 2)"
              :key="tag"
              size="small"
              style="margin-right: 4px"
            >
              {{ tag }}
            </el-tag>
            <span v-if="row.tags && row.tags.length > 2">...</span>
          </template>
        </el-table-column>

        <el-table-column prop="note" label="Note" width="200">
          <template #default="{ row }">
            <div
              v-if="editingCtxId !== row.ctx_id"
              class="note-view"
              @dblclick="startEditNote(row)"
            >
              {{ row.note || 'Double-click to add note' }}
            </div>
            <el-input
              v-else
              ref="noteInputRef"
              v-model="editingNote"
              type="textarea"
              :rows="2"
              placeholder="Enter note"
              @blur="saveNote(row)"
              @keydown.ctrl.enter="saveNote(row)"
              @keydown.esc="cancelEditNote"
            />
          </template>
        </el-table-column>

        <el-table-column prop="source" label="Source" width="150">
          <template #default="{ row }">
            <div class="text-content">{{ row.source || '-' }}</div>
          </template>
        </el-table-column>

        <el-table-column label="Context" width="100" align="center">
          <template #default="{ row }">
            <el-button
              type="primary"
              size="small"
              plain
              @click="handleViewContext(row)"
            >
              <el-icon><View /></el-icon>
              查看
            </el-button>
          </template>
        </el-table-column>

        <el-table-column label="Response" width="280" fixed="right">
          <template #default="{ row }">
            <div class="response-actions">
              <el-button
                type="primary"
                size="small"
                @click="handleImport(row)"
              >
                Import
              </el-button>
              <el-button
                type="success"
                size="small"
                @click="handleEdit(row)"
              >
                Edit
              </el-button>
              <el-button
                type="info"
                size="small"
                @click="handlePreview(row)"
              >
                Preview
                <el-badge
                  v-if="row.response_count > 0"
                  :value="row.response_count"
                  class="badge"
                />
              </el-button>
            </div>
          </template>
        </el-table-column>
      </el-table>

      <!-- Pagination -->
      <div class="pagination">
        <el-pagination
          v-model:current-page="pagination.page"
          v-model:page-size="pagination.page_size"
          :page-sizes="[10, 20, 50, 100]"
          :total="pagination.total"
          layout="total, sizes, prev, pager, next, jumper"
          @size-change="handleSizeChange"
          @current-change="handlePageChange"
        />
      </div>
    </el-card>

    <!-- Import Dialog -->
    <ResponseImportDialog
      v-model="importDialogVisible"
      :ctx-id="selectedCtxId"
      @success="handleDialogSuccess"
    />

    <!-- Edit Dialog -->
    <ResponseEditDialog
      v-model="editDialogVisible"
      :ctx-id="selectedCtxId"
      @success="handleDialogSuccess"
    />

    <!-- Preview Dialog -->
    <ResponsePreviewDialog
      v-model="previewDialogVisible"
      :ctx-id="selectedCtxId"
      :task-judger-ids="currentTaskJudgerIds"
    />

    <!-- Context Detail Dialog -->
    <CtxDetailDialog
      v-model:visible="showCtxDetail"
      :context="selectedContext"
    />
  </div>
</template>

<script setup>
import { ref, computed, onMounted, watch, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Refresh, ArrowLeft, View } from '@element-plus/icons-vue'
import { getContextsList, updateContextNote, getContextDetail } from '@/api/annotation'
import { getTasks } from '@/api/task'
import ResponseImportDialog from '@/components/ResponseImportDialog.vue'
import ResponseEditDialog from '@/components/ResponseEditDialog.vue'
import ResponsePreviewDialog from '@/components/ResponsePreviewDialog.vue'
import WorkflowSteps from '@/components/WorkflowSteps.vue'
import CtxDetailDialog from '@/components/CtxDetailDialog.vue'

const route = useRoute()
const router = useRouter()

// Data
const tasks = ref([])
const contextsList = ref([])
const loading = ref(false)

const filters = ref({
  task_id: route.query.task_id || '',
  keywords: ''
})

const pagination = ref({
  page: 1,
  page_size: 20,
  total: 0
})

// Dialog states
const importDialogVisible = ref(false)
const editDialogVisible = ref(false)
const previewDialogVisible = ref(false)
const selectedCtxId = ref('')
const showCtxDetail = ref(false)
const selectedContext = ref(null)

// Inline editing states
const editingCtxId = ref(null)
const editingNote = ref('')
const noteInputRef = ref(null)

// Get current task's judger IDs
const currentTaskJudgerIds = computed(() => {
  const currentTask = tasks.value.find(t => t.task_id === filters.value.task_id)
  console.log('[ManualAnnotation] currentTask:', currentTask)
  console.log('[ManualAnnotation] currentTaskJudgerIds:', currentTask?.judger_ids || [])
  return currentTask?.judger_ids || []
})

// Methods
const loadTasks = async () => {
  try {
    const response = await getTasks()
    tasks.value = response || []

    if (route.query.task_id && !filters.value.task_id) {
      filters.value.task_id = route.query.task_id
    }
  } catch (error) {
    ElMessage.error('Failed to load tasks: ' + (error.message || 'Unknown error'))
  }
}

const loadContextsList = async () => {
  if (!filters.value.task_id) {
    ElMessage.warning('Please select a task first')
    return
  }

  loading.value = true
  try {
    const params = {
      task_id: filters.value.task_id,
      page: pagination.value.page,
      page_size: pagination.value.page_size
    }

    if (filters.value.keywords) {
      params.keywords = filters.value.keywords
    }

    const response = await getContextsList(params)
    contextsList.value = response?.items || []
    pagination.value.total = response?.total || 0
  } catch (error) {
    ElMessage.error('Failed to load contexts: ' + (error.message || 'Unknown error'))
    contextsList.value = []
  } finally {
    loading.value = false
  }
}

const handleFilterChange = () => {
  pagination.value.page = 1
  loadContextsList()
}

const handleSearch = () => {
  pagination.value.page = 1
  loadContextsList()
}

const handleReset = () => {
  filters.value = {
    task_id: '',
    keywords: ''
  }
  pagination.value.page = 1
  contextsList.value = []
}

const handlePageChange = (page) => {
  pagination.value.page = page
  loadContextsList()
}

const handleSizeChange = (size) => {
  pagination.value.page_size = size
  pagination.value.page = 1
  loadContextsList()
}

const refreshList = () => {
  loadContextsList()
}

const goBackToTaskManagement = () => {
  router.push({ name: 'TaskManagement' })
}

// Inline note editing
const startEditNote = (row) => {
  editingCtxId.value = row.ctx_id
  editingNote.value = row.note || ''
  nextTick(() => {
    if (noteInputRef.value) {
      noteInputRef.value.focus()
    }
  })
}

const saveNote = async (row) => {
  if (editingCtxId.value !== row.ctx_id) return

  try {
    await updateContextNote(row.ctx_id, editingNote.value)
    row.note = editingNote.value
    ElMessage.success('Note updated successfully')
  } catch (error) {
    ElMessage.error('Failed to update note: ' + (error.message || 'Unknown error'))
  } finally {
    editingCtxId.value = null
    editingNote.value = ''
  }
}

const cancelEditNote = () => {
  editingCtxId.value = null
  editingNote.value = ''
}

// Response action handlers
const handleImport = (row) => {
  selectedCtxId.value = row.ctx_id
  importDialogVisible.value = true
}

const handleEdit = (row) => {
  selectedCtxId.value = row.ctx_id
  editDialogVisible.value = true
}

const handlePreview = (row) => {
  selectedCtxId.value = row.ctx_id
  previewDialogVisible.value = true
}

const handleDialogSuccess = () => {
  loadContextsList()
}

const handleViewContext = async (row) => {
  try {
    // Fetch full context detail with input and msc_dict
    const contextDetail = await getContextDetail(row.ctx_id)
    selectedContext.value = contextDetail
    showCtxDetail.value = true
  } catch (error) {
    ElMessage.error('Failed to load context detail: ' + (error.message || 'Unknown error'))
  }
}

// Lifecycle
onMounted(() => {
  loadTasks()
  if (filters.value.task_id) {
    loadContextsList()
  }
})

// Watch task_id changes
watch(() => filters.value.task_id, (newVal) => {
  if (newVal) {
    loadContextsList()
  }
})
</script>

<style scoped>
.manual-annotation {
  padding: 20px;
}

.header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.header-left {
  display: flex;
  align-items: center;
  gap: 10px;
}

.header h2 {
  margin: 0;
}

.filter-bar {
  margin-bottom: 20px;
  padding: 15px;
  background: #f5f7fa;
  border-radius: 4px;
}

.text-content {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 13px;
  color: #606266;
}

.note-view {
  cursor: pointer;
  padding: 4px 8px;
  border-radius: 4px;
  font-size: 13px;
  color: #606266;
  transition: background-color 0.2s;
  min-height: 20px;
}

.note-view:hover {
  background-color: #f5f7fa;
}

.response-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.response-actions .el-button {
  position: relative;
}

.badge {
  margin-left: 4px;
}

.pagination {
  margin-top: 20px;
  display: flex;
  justify-content: flex-end;
}

:deep(.el-badge__content.is-fixed) {
  top: 5px;
  right: 10px;
}
</style>
