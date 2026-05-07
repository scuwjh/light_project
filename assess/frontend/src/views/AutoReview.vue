<template>
  <div class="auto-review">
    <el-card>
      <template #header>
        <div class="header">
          <h2>Auto Evaluation Review</h2>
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

          <el-form-item label="Judger">
            <el-select
              v-model="filters.judger_id"
              placeholder="All Judgers"
              clearable
              style="width: 180px"
              @change="handleFilterChange"
            >
              <el-option
                v-for="judger in judgers"
                :key="judger.judger_id"
                :label="judger.name"
                :value="judger.judger_id"
              />
            </el-select>
          </el-form-item>

          <el-form-item label="Review Status">
            <el-select
              v-model="filters.review_status"
              placeholder="All"
              clearable
              style="width: 150px"
              @change="handleFilterChange"
            >
              <el-option label="Reviewed" value="reviewed" />
              <el-option label="Unreviewed" value="unreviewed" />
            </el-select>
          </el-form-item>

          <el-form-item label="Conflicts Only">
            <el-switch
              v-model="filters.conflict_only"
              @change="handleFilterChange"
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
        :data="reviewList"
        stripe
        style="width: 100%"
        @row-click="handleRowClick"
      >
        <el-table-column type="index" label="#" width="60" />

        <el-table-column prop="ctx_preview" label="Context" min-width="200">
          <template #default="{ row }">
            <div class="preview-text">{{ row.ctx_preview }}</div>
          </template>
        </el-table-column>

        <el-table-column prop="response_preview" label="Response" min-width="200">
          <template #default="{ row }">
            <div class="preview-text">{{ row.response_preview }}</div>
          </template>
        </el-table-column>

        <el-table-column prop="machine_grade" label="Machine Grade" width="120" align="center">
          <template #default="{ row }">
            <el-tag v-if="row.machine_grade !== null" type="primary">
              {{ row.machine_grade }}
            </el-tag>
            <el-tag v-else type="info">N/A</el-tag>
          </template>
        </el-table-column>

        <el-table-column prop="human_grade" label="Human Grade" width="120" align="center">
          <template #default="{ row }">
            <el-tag v-if="row.human_grade !== null" type="success">
              {{ row.human_grade }}
            </el-tag>
            <el-tag v-else type="info">Not reviewed</el-tag>
          </template>
        </el-table-column>

        <el-table-column prop="conflict" label="Conflict" width="100" align="center">
          <template #default="{ row }">
            <el-tag v-if="row.has_conflict" type="danger" effect="dark">
              Conflict
            </el-tag>
            <el-tag v-else-if="row.has_human_review" type="success">
              Match
            </el-tag>
            <span v-else>-</span>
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

        <el-table-column label="Actions" width="120" fixed="right">
          <template #default="{ row }">
            <el-button
              type="primary"
              size="small"
              @click.stop="handleReview(row)"
            >
              Review
            </el-button>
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
  </div>
</template>

<script setup>
import { ref, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Refresh } from '@element-plus/icons-vue'
import { getReviewList } from '@/api/review'
import { getTasks } from '@/api/task'
import { getJudgers } from '@/api/judger'

const route = useRoute()
const router = useRouter()

// Data
const tasks = ref([])
const judgers = ref([])
const reviewList = ref([])
const loading = ref(false)

const filters = ref({
  task_id: route.query.task_id || '',
  judger_id: '',
  review_status: '',
  conflict_only: false
})

const pagination = ref({
  page: 1,
  page_size: 20,
  total: 0
})

// Methods
const loadTasks = async () => {
  try {
    const response = await getTasks()
    tasks.value = response || []

    // If task_id in query, set it
    if (route.query.task_id && !filters.value.task_id) {
      filters.value.task_id = route.query.task_id
    }
  } catch (error) {
    ElMessage.error('Failed to load tasks: ' + (error.message || 'Unknown error'))
  }
}

const loadJudgers = async () => {
  try {
    const response = await getJudgers()
    judgers.value = response || []
  } catch (error) {
    console.error('Failed to load judgers:', error)
    // Don't show error - judgers are optional
  }
}

const loadReviewList = async () => {
  loading.value = true
  try {
    const params = {
      page: pagination.value.page,
      page_size: pagination.value.page_size,
      ...filters.value
    }

    // Remove empty params
    Object.keys(params).forEach(key => {
      if (params[key] === '' || params[key] === null || params[key] === undefined) {
        delete params[key]
      }
    })

    const response = await getReviewList(params)
    reviewList.value = response?.items || []
    pagination.value.total = response?.total || 0
  } catch (error) {
    ElMessage.error('Failed to load reviews: ' + (error.message || 'Unknown error'))
    reviewList.value = []
  } finally {
    loading.value = false
  }
}

const handleFilterChange = () => {
  pagination.value.page = 1
  loadReviewList()
}

const handleSearch = () => {
  pagination.value.page = 1
  loadReviewList()
}

const handleReset = () => {
  filters.value = {
    task_id: '',
    judger_id: '',
    review_status: '',
    conflict_only: false
  }
  pagination.value.page = 1
  loadReviewList()
}

const handlePageChange = (page) => {
  pagination.value.page = page
  loadReviewList()
}

const handleSizeChange = (size) => {
  pagination.value.page_size = size
  pagination.value.page = 1
  loadReviewList()
}

const refreshList = () => {
  loadReviewList()
}

const handleRowClick = (row) => {
  handleReview(row)
}

const handleReview = (row) => {
  if (!row.eval_id) {
    ElMessage.warning('Invalid data: missing eval_id')
    return
  }
  router.push({
    name: 'ReviewDetail',
    params: {
      eval_id: row.eval_id
    },
    query: {
      task_id: filters.value.task_id
    }
  })
}

// Lifecycle
onMounted(() => {
  loadTasks()
  loadJudgers()
  if (filters.value.task_id) {
    loadReviewList()
  }
})

// Watch task_id changes
watch(() => filters.value.task_id, (newVal) => {
  if (newVal) {
    loadReviewList()
  }
})
</script>

<style scoped>
.auto-review {
  padding: 20px;
}

.header {
  display: flex;
  justify-content: space-between;
  align-items: center;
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

.preview-text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 13px;
  color: #606266;
}

.pagination {
  margin-top: 20px;
  display: flex;
  justify-content: flex-end;
}

:deep(.el-table__row) {
  cursor: pointer;
}

:deep(.el-table__row:hover) {
  background-color: #f5f7fa;
}
</style>
