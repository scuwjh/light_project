<template>
  <div class="contexts-selection">
    <el-tabs v-model="activeTab">
      <!-- Tab 1: Select Existing -->
      <el-tab-pane label="Select Existing" name="existing">
        <el-input
          v-model="searchKeyword"
          placeholder="Search contexts..."
          clearable
          style="margin-bottom: 10px"
        />
        <el-table
          :data="filteredContexts"
          @selection-change="handleSelectionChange"
          max-height="300"
          v-loading="loading"
        >
          <el-table-column type="selection" width="55" />
          <el-table-column prop="ctx_id" label="UUID" width="280" show-overflow-tooltip />
          <el-table-column label="Strategy" width="120">
            <template #default="{ row }">
              {{ row.input?.strategy || '-' }}
            </template>
          </el-table-column>
          <el-table-column prop="tags" label="Tags" width="150">
            <template #default="{ row }">
              <el-tag
                v-for="(tag, index) in (row.tags || []).slice(0, 2)"
                :key="`tag-${index}-${tag}`"
                size="small"
                style="margin-right: 5px"
              >
                {{ tag }}
              </el-tag>
            </template>
          </el-table-column>
        </el-table>
        <div class="selected-count">
          Selected: {{ selectedIds.length }} context(s)
        </div>
      </el-tab-pane>

      <!-- Tab 2: Import New -->
      <el-tab-pane label="Import New" name="import">
        <el-upload
          ref="uploadRef"
          :auto-upload="false"
          :limit="1"
          accept=".json,.jsonl"
          :on-change="handleFileChange"
          :file-list="fileList"
          drag
        >
          <el-icon class="el-icon--upload"><upload-filled /></el-icon>
          <div class="el-upload__text">
            Drop file here or <em>click to upload</em>
          </div>
          <template #tip>
            <div class="el-upload__tip">
              Upload JSON or JSONL file. Format example:
              <pre style="margin-top: 5px; font-size: 12px">
[
  {
    "msc_prompt": "User: question\\nAssistant: ",
    "input": {"strategy": "customer_service"},
    "note": "Optional note",
    "tags": ["tag1", "tag2"]
  }
]</pre>
            </div>
          </template>
        </el-upload>

        <el-table
          v-if="previewData.length > 0"
          :data="previewData"
          max-height="200"
          style="margin-top: 15px"
        >
          <el-table-column prop="msc_prompt" label="Prompt" show-overflow-tooltip />
          <el-table-column label="Strategy" width="120">
            <template #default="{ row }">
              {{ row.input?.strategy || '-' }}
            </template>
          </el-table-column>
          <el-table-column prop="tags" label="Tags" width="150">
            <template #default="{ row }">
              <el-tag
                v-for="(tag, index) in (row.tags || []).slice(0, 2)"
                :key="`tag-${index}-${tag}`"
                size="small"
                style="margin-right: 5px"
              >
                {{ tag }}
              </el-tag>
            </template>
          </el-table-column>
        </el-table>

        <el-button
          v-if="previewData.length > 0"
          type="success"
          :loading="importing"
          @click="handleImport"
          style="margin-top: 10px"
        >
          Import {{ previewData.length }} Context(s)
        </el-button>
      </el-tab-pane>
    </el-tabs>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { UploadFilled } from '@element-plus/icons-vue'
import { getContextsList, batchImportContexts } from '@/api/context'

const props = defineProps({
  selectedIds: {
    type: Array,
    default: () => []
  },
  importedContexts: {
    type: Array,
    default: () => []
  }
})

const emit = defineEmits(['update:selectedIds', 'update:importedContexts'])

// Tab state
const activeTab = ref('existing')

// Existing contexts
const contexts = ref([])
const selectedIds = ref(props.selectedIds || [])
const searchKeyword = ref('')
const loading = ref(false)

// Import contexts
const fileList = ref([])
const previewData = ref([])
const importing = ref(false)
const uploadRef = ref(null)

const filteredContexts = computed(() => {
  if (!searchKeyword.value) return contexts.value
  const keyword = searchKeyword.value.toLowerCase()
  return contexts.value.filter(ctx =>
    ctx.ctx_id?.toLowerCase().includes(keyword) ||
    (ctx.strategy && ctx.strategy.toLowerCase().includes(keyword))
  )
})

const loadContexts = async () => {
  loading.value = true
  try {
    // Note: This endpoint might need a task_id in a real scenario
    // For now we'll use a generic endpoint
    const result = await getContextsList({ page: 1, page_size: 100 })
    contexts.value = result.items || []
  } catch (error) {
    console.error('Failed to load contexts:', error)
    ElMessage.error('Failed to load contexts')
  } finally {
    loading.value = false
  }
}

const handleSelectionChange = (selection) => {
  selectedIds.value = selection.map(item => item.ctx_id)
  emit('update:selectedIds', selectedIds.value)
}

const handleFileChange = (file) => {
  const reader = new FileReader()
  reader.onload = (e) => {
    try {
      const content = e.target.result
      // Support JSONL
      if (file.name.endsWith('.jsonl')) {
        const lines = content.split('\n').filter(l => l.trim())
        previewData.value = lines.map(line => JSON.parse(line))
      } else {
        const data = JSON.parse(content)
        previewData.value = Array.isArray(data) ? data : [data]
      }
      ElMessage.success(`Loaded ${previewData.value.length} context(s) for preview`)
    } catch (error) {
      ElMessage.error(`Invalid file format: ${error.message}`)
      previewData.value = []
    }
  }
  reader.readAsText(file.raw)
}

const handleImport = async () => {
  importing.value = true
  try {
    const result = await batchImportContexts(previewData.value)
    ElMessage.success(`Imported ${result.created_count} context(s)`)

    // Add imported IDs to selection
    const importedIds = result.ctx_ids || []
    selectedIds.value.push(...importedIds)
    emit('update:selectedIds', selectedIds.value)
    emit('update:importedContexts', importedIds)

    // Clear upload
    fileList.value = []
    previewData.value = []
    if (uploadRef.value) {
      uploadRef.value.clearFiles()
    }

    // Reload contexts list
    await loadContexts()
  } catch (error) {
    console.error('Import failed:', error)
    ElMessage.error('Import failed')
  } finally {
    importing.value = false
  }
}

onMounted(() => {
  loadContexts()
})
</script>

<style scoped>
.contexts-selection {
  width: 100%;
}

.selected-count {
  margin-top: 10px;
  padding: 8px;
  background-color: #f5f7fa;
  border-radius: 4px;
  text-align: right;
  font-size: 14px;
  color: #606266;
}

.el-upload__tip pre {
  background-color: #f5f7fa;
  padding: 8px;
  border-radius: 4px;
  overflow-x: auto;
}
</style>
