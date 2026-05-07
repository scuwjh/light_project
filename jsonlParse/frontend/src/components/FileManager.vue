<template>
  <el-card class="file-manager" shadow="hover">
    <template #header>
      <div class="card-header">
        <span>文件管理</span>
        <el-button type="text" @click="refreshFiles" :loading="loading">
          <el-icon><Refresh /></el-icon>
        </el-button>
      </div>
    </template>

    <!-- 搜索和排序控制 -->
    <div class="file-controls">
      <el-input
        v-model="searchQuery"
        placeholder="搜索文件名"
        clearable
        @input="filterFiles"
        class="search-input"
      >
        <template #prefix>
          <el-icon><Search /></el-icon>
        </template>
      </el-input>

      <div class="sort-controls">
        <el-select
          v-model="sortBy"
          placeholder="排序字段"
          size="small"
          @change="sortFiles"
          class="sort-select"
        >
          <el-option label="上传时间" value="upload_time" />
          <el-option label="文件名" value="filename" />
          <el-option label="文件大小" value="file_size" />
          <el-option label="记录数" value="records_count" />
        </el-select>

        <el-radio-group v-model="sortOrder" size="small" @change="sortFiles">
          <el-radio-button label="asc">升序</el-radio-button>
          <el-radio-button label="desc">降序</el-radio-button>
        </el-radio-group>
      </div>
    </div>

    <div class="file-list">
      <!-- 全部文件选项 -->
      <div
        class="file-item"
        :class="{ active: selectedFile === null }"
        @click="selectFile(null)"
      >
        <div class="file-info">
          <el-icon class="file-icon"><FolderOpened /></el-icon>
          <span class="file-name">全部文件</span>
        </div>
        <div class="file-actions">
          <el-tag type="info" size="small">{{ totalRecords }} 条</el-tag>
        </div>
      </div>

      <!-- 文件列表 -->
      <div
        v-for="file in filteredFiles"
        :key="file.filename"
        class="file-item"
        :class="{ active: selectedFile === file.filename }"
        @click="selectFile(file.filename)"
      >
        <div class="file-info">
          <el-icon class="file-icon"><Document /></el-icon>
          <div class="file-details">
            <span class="file-name" :title="file.display_name || file.filename">
              {{ file.display_name || file.filename }}
            </span>
            <div class="file-meta">
              <span class="meta-item">{{ file.file_size_formatted || 'N/A' }}</span>
              <span class="meta-separator">•</span>
              <span class="meta-item">{{ file.count }} 条记录</span>
              <span class="meta-separator">•</span>
              <span class="meta-item">{{ formatTime(file.upload_time) }}</span>
            </div>
          </div>
        </div>
        <div class="file-actions">
          <el-button
            type="danger"
            size="small"
            text
            @click.stop="confirmDelete(file.filename)"
            :loading="deletingFile === file.filename"
          >
            删除
          </el-button>
        </div>
      </div>

      <!-- 空状态 -->
      <el-empty
        v-if="files.length === 0 && !loading"
        description="暂无上传文件"
        :image-size="80"
      />
    </div>
  </el-card>
</template>

<script setup>
import { ref, onMounted, computed } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Document, FolderOpened, Refresh, Search } from '@element-plus/icons-vue'
import { recordAPI } from '../api/record'

// Props
const props = defineProps({
  totalRecords: {
    type: Number,
    default: 0
  }
})

// Emits
const emit = defineEmits(['fileSelected', 'fileDeleted', 'refresh'])

// State
const files = ref([])
const selectedFile = ref(null)
const loading = ref(false)
const deletingFile = ref(null)
const searchQuery = ref('')
const sortBy = ref('upload_time')
const sortOrder = ref('desc')

// Computed
const filteredFiles = computed(() => {
  let result = [...files.value]

  // 搜索过滤
  if (searchQuery.value) {
    const query = searchQuery.value.toLowerCase()
    result = result.filter(file => {
      const displayName = file.display_name || file.filename
      return displayName.toLowerCase().includes(query)
    })
  }

  // 排序
  result.sort((a, b) => {
    let aVal, bVal
    switch (sortBy.value) {
      case 'upload_time':
        aVal = a.upload_time || ''
        bVal = b.upload_time || ''
        break
      case 'filename':
        aVal = (a.display_name || a.filename).toLowerCase()
        bVal = (b.display_name || b.filename).toLowerCase()
        break
      case 'file_size':
        aVal = a.file_size || 0
        bVal = b.file_size || 0
        break
      case 'records_count':
        aVal = a.records_count || 0
        bVal = b.records_count || 0
        break
      default:
        return 0
    }

    if (aVal < bVal) return sortOrder.value === 'asc' ? -1 : 1
    if (aVal > bVal) return sortOrder.value === 'asc' ? 1 : -1
    return 0
  })

  return result
})

// Methods
const formatTime = (isoString) => {
  if (!isoString) return 'N/A'
  const date = new Date(isoString)
  const now = new Date()
  const diffMs = now - date
  const diffMins = Math.floor(diffMs / 60000)
  const diffHours = Math.floor(diffMs / 3600000)
  const diffDays = Math.floor(diffMs / 86400000)

  if (diffMins < 1) return '刚刚'
  if (diffMins < 60) return `${diffMins}分钟前`
  if (diffHours < 24) return `${diffHours}小时前`
  if (diffDays < 7) return `${diffDays}天前`

  return date.toLocaleDateString('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit'
  })
}

const filterFiles = () => {
  // 搜索过滤会自动通过computed属性触发
}

const sortFiles = () => {
  // 排序会自动通过computed属性触发
}

const loadFiles = async () => {
  loading.value = true
  try {
    const response = await recordAPI.getUploadedFiles()
    files.value = response.files || []
  } catch (error) {
    console.error('Failed to load files:', error)
    ElMessage.error('加载文件列表失败')
  } finally {
    loading.value = false
  }
}

const selectFile = (filename) => {
  selectedFile.value = filename
  emit('fileSelected', filename)
}

const confirmDelete = async (filename) => {
  try {
    await ElMessageBox.confirm(
      `确定要删除文件 "${filename}" 的所有数据吗？此操作不可恢复。`,
      '确认删除',
      {
        confirmButtonText: '确定',
        cancelButtonText: '取消',
        type: 'warning'
      }
    )
    await deleteFile(filename)
  } catch (error) {
    // 用户取消删除
    if (error !== 'cancel') {
      console.error('Delete confirmation error:', error)
    }
  }
}

const deleteFile = async (filename) => {
  deletingFile.value = filename
  try {
    const response = await recordAPI.deleteRecords({ upload_filename: filename })
    ElMessage.success(response.message || '删除成功')

    // 如果删除的是当前选中的文件，切换到全部文件
    if (selectedFile.value === filename) {
      selectedFile.value = null
      emit('fileSelected', null)
    }

    // 重新加载文件列表
    await loadFiles()
    emit('fileDeleted', filename)
  } catch (error) {
    console.error('Failed to delete file:', error)
    ElMessage.error('删除失败')
  } finally {
    deletingFile.value = null
  }
}

const refreshFiles = async () => {
  await loadFiles()
  emit('refresh')
}

// Lifecycle
onMounted(() => {
  loadFiles()
})

// Expose methods for parent component
defineExpose({
  refreshFiles,
  loadFiles
})
</script>

<style scoped>
.file-manager {
  height: 100%;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.file-controls {
  margin-bottom: 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.search-input {
  width: 100%;
}

.sort-controls {
  display: flex;
  gap: 8px;
  align-items: center;
}

.sort-select {
  flex: 1;
  max-width: 150px;
}

.file-list {
  max-height: 500px;
  overflow-y: auto;
}

.file-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px;
  margin-bottom: 8px;
  border: 1px solid #e4e7ed;
  border-radius: 4px;
  cursor: pointer;
  transition: all 0.3s;
}

.file-item:hover {
  background-color: #f5f7fa;
  border-color: #409eff;
}

.file-item.active {
  background-color: #ecf5ff;
  border-color: #409eff;
  box-shadow: 0 2px 4px rgba(64, 158, 255, 0.2);
}

.file-info {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  flex: 1;
  min-width: 0;
}

.file-icon {
  font-size: 20px;
  color: #409eff;
  flex-shrink: 0;
  margin-top: 2px;
}

.file-details {
  display: flex;
  flex-direction: column;
  gap: 4px;
  flex: 1;
  min-width: 0;
}

.file-name {
  font-size: 14px;
  color: #606266;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.file-item.active .file-name {
  color: #409eff;
  font-weight: 500;
}

.file-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: #909399;
}

.meta-item {
  white-space: nowrap;
}

.meta-separator {
  color: #dcdfe6;
}

.file-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
}

.el-empty {
  padding: 20px;
}
</style>
