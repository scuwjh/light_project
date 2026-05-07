<template>
  <div class="response-editor">
    <el-card>
      <template #header>
        <div class="response-header">
          <span class="response-title">Response</span>
          <el-tag v-if="response.producer?.model" size="small" type="success">
            {{ response.producer.model }}
          </el-tag>
        </div>
      </template>

      <!-- Producer Information -->
      <div v-if="response.producer" class="producer-section">
        <el-descriptions :column="2" size="small" border>
          <el-descriptions-item v-if="response.producer.model" label="Model">
            {{ response.producer.model }}
          </el-descriptions-item>
          <el-descriptions-item v-if="response.producer.model_version" label="Version">
            {{ response.producer.model_version }}
          </el-descriptions-item>
          <el-descriptions-item v-if="response.producer.prompt_version" label="Prompt Ver">
            {{ response.producer.prompt_version }}
          </el-descriptions-item>
          <el-descriptions-item v-if="response.producer.decoding" label="Decoding">
            temp: {{ response.producer.decoding.temperature }},
            top_p: {{ response.producer.decoding.top_p }}
          </el-descriptions-item>
        </el-descriptions>
      </div>

      <!-- Response Content -->
      <div class="content-section">
        <div class="content-header">
          <h4>Content:</h4>
          <el-switch
            v-if="editable"
            v-model="editMode"
            active-text="Edit"
            inactive-text="View"
            size="small"
          />
        </div>

        <el-input
          v-if="editMode && editable"
          v-model="editableContent"
          type="textarea"
          :rows="10"
          placeholder="Enter response content"
          @blur="handleContentChange"
        />
        <div v-else class="content-display">
          {{ response.content }}
        </div>
      </div>

      <!-- Metadata -->
      <div v-if="response.meta?.created_at" class="meta-section">
        <el-text size="small" type="info">
          Created: {{ formatDateTime(response.meta.created_at) }}
        </el-text>
      </div>
    </el-card>
  </div>
</template>

<script setup>
import { ref, watch } from 'vue'

const props = defineProps({
  response: {
    type: Object,
    required: true,
    // Expected structure:
    // {
    //   resp_id: string,
    //   ctx_id: string,
    //   content: string,
    //   producer: {
    //     model: string,
    //     model_version: string,
    //     prompt_version: string,
    //     decoding: {temperature: number, top_p: number}
    //   },
    //   meta: {created_at: string}
    // }
  },
  editable: {
    type: Boolean,
    default: false
  }
})

const emit = defineEmits(['update:content'])

const editMode = ref(false)
const editableContent = ref(props.response.content)

watch(() => props.response.content, (newVal) => {
  editableContent.value = newVal
})

const handleContentChange = () => {
  if (editableContent.value !== props.response.content) {
    emit('update:content', editableContent.value)
  }
}

const formatDateTime = (dateStr) => {
  if (!dateStr) return ''
  const date = new Date(dateStr)
  return date.toLocaleString('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit'
  })
}
</script>

<style scoped>
.response-editor {
  margin-bottom: 20px;
}

.response-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.response-title {
  font-size: 16px;
  font-weight: bold;
}

.producer-section {
  margin-bottom: 15px;
}

.content-section {
  margin-top: 15px;
}

.content-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10px;
}

.content-header h4 {
  margin: 0;
  font-size: 14px;
  color: #606266;
}

.content-display {
  padding: 12px;
  background: #f5f7fa;
  border: 1px solid #dcdfe6;
  border-radius: 4px;
  white-space: pre-wrap;
  word-break: break-word;
  font-size: 14px;
  line-height: 1.6;
  min-height: 100px;
  max-height: 400px;
  overflow-y: auto;
}

.meta-section {
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px solid #ebeef5;
}
</style>
