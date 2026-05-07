<template>
  <el-dialog
    v-model="dialogVisible"
    title="导入 Response"
    width="600px"
    :before-close="handleClose"
  >
    <el-form :model="form" label-width="120px">
      <el-form-item label="上传文件">
        <el-upload
          ref="uploadRef"
          :auto-upload="false"
          :limit="1"
          accept=".json,.jsonl"
          :on-change="handleFileChange"
          :file-list="fileList"
          :on-remove="handleRemove"
        >
          <el-button type="primary">选择文件</el-button>
          <template #tip>
            <div class="el-upload__tip">
              仅支持 JSON 或 JSONL 文件。预期格式：
              <pre class="format-example">{{ exampleFormat }}</pre>
            </div>
          </template>
        </el-upload>
      </el-form-item>

      <el-form-item v-if="previewData" label="数据预览">
        <el-scrollbar max-height="200px">
          <pre class="preview-content">{{ JSON.stringify(previewData, null, 2) }}</pre>
        </el-scrollbar>
      </el-form-item>
    </el-form>

    <template #footer>
      <el-button @click="handleClose">取消</el-button>
      <el-button
        type="primary"
        :loading="importing"
        :disabled="!fileContent"
        @click="handleImport"
      >
        导入
      </el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { ref, computed } from 'vue'
import { ElMessage } from 'element-plus'
import { importResponse } from '@/api/annotation'

const props = defineProps({
  modelValue: Boolean,
  ctxId: String
})

const emit = defineEmits(['update:modelValue', 'success'])

const dialogVisible = computed({
  get: () => props.modelValue,
  set: (val) => emit('update:modelValue', val)
})

const uploadRef = ref(null)
const fileList = ref([])
const fileContent = ref('')
const previewData = ref(null)
const importing = ref(false)

const exampleFormat = `{
  "content": "Response text here",
  "producer": {
    "model": "gpt-4",
    "model_version": "v1.0",
    "prompt_version": "p1",
    "decoding": {
      "temperature": 0.7,
      "top_p": 0.9
    }
  }
}`

const handleFileChange = (file) => {
  const reader = new FileReader()
  reader.onload = (e) => {
    try {
      fileContent.value = e.target.result
      previewData.value = JSON.parse(e.target.result)
    } catch (error) {
      ElMessage.error('无效的 JSON 文件')
      fileContent.value = ''
      previewData.value = null
    }
  }
  reader.readAsText(file.raw)
}

const handleRemove = () => {
  fileContent.value = ''
  previewData.value = null
}

const handleImport = async () => {
  if (!fileContent.value) {
    ElMessage.warning('请先选择文件')
    return
  }

  importing.value = true
  try {
    const result = await importResponse({
      ctx_id: props.ctxId,
      file_content: fileContent.value
    })

    ElMessage.success(result.message || 'Response 导入成功')
    emit('success')
    handleClose()
  } catch (error) {
    ElMessage.error('导入失败: ' + (error.message || '未知错误'))
  } finally {
    importing.value = false
  }
}

const handleClose = () => {
  fileList.value = []
  fileContent.value = ''
  previewData.value = null
  dialogVisible.value = false
}
</script>

<style scoped>
.format-example {
  margin-top: 8px;
  padding: 10px;
  background: #f5f7fa;
  border-radius: 4px;
  font-size: 12px;
  overflow-x: auto;
}

.preview-content {
  padding: 10px;
  background: #f5f7fa;
  border-radius: 4px;
  font-size: 12px;
  line-height: 1.5;
}
</style>
