<template>
  <el-dialog
    v-model="dialogVisible"
    title="创建新 Response"
    width="700px"
    :before-close="handleClose"
  >
    <el-form
      ref="formRef"
      :model="form"
      :rules="rules"
      label-width="140px"
    >
      <el-form-item label="Context ID">
        <el-input :model-value="ctxId" disabled />
      </el-form-item>

      <el-form-item label="Response ID">
        <el-input v-model="form.resp_id" disabled>
          <template #append>
            <el-button @click="generateNewRespId">重新生成</el-button>
          </template>
        </el-input>
      </el-form-item>

      <el-form-item label="Content" prop="content">
        <el-input
          v-model="form.content"
          type="textarea"
          :rows="8"
          placeholder="输入 response 内容"
          maxlength="10000"
          show-word-limit
        />
      </el-form-item>

      <el-form-item label="Model" prop="model">
        <el-select
          v-model="form.model"
          placeholder="选择模型"
          style="width: 100%"
          filterable
          allow-create
        >
          <el-option
            v-for="option in modelOptions"
            :key="option.value"
            :label="option.label"
            :value="option.value"
          />
        </el-select>
      </el-form-item>

      <el-form-item label="Model Version">
        <el-select
          v-model="form.model_version"
          placeholder="选择模型版本"
          style="width: 100%"
          filterable
          allow-create
          clearable
        >
          <el-option
            v-for="option in modelVersionOptions"
            :key="option.value"
            :label="option.label"
            :value="option.value"
          />
        </el-select>
      </el-form-item>

      <el-form-item label="Prompt Version">
        <el-select
          v-model="form.prompt_version"
          placeholder="选择 prompt 版本"
          style="width: 100%"
          filterable
          allow-create
          clearable
        >
          <el-option
            v-for="option in promptVersionOptions"
            :key="option.value"
            :label="option.label"
            :value="option.value"
          />
        </el-select>
      </el-form-item>

      <el-form-item label="Temperature">
        <el-slider
          v-model="form.temperature"
          :min="0"
          :max="1"
          :step="0.1"
          show-input
          :input-size="'small'"
        />
      </el-form-item>

      <el-form-item label="Top P">
        <el-slider
          v-model="form.top_p"
          :min="0"
          :max="1"
          :step="0.1"
          show-input
          :input-size="'small'"
        />
      </el-form-item>
    </el-form>

    <template #footer>
      <el-button @click="handleClose">取消</el-button>
      <el-button
        type="primary"
        :loading="saving"
        @click="handleSave"
      >
        创建 Response
      </el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { createResponse } from '@/api/annotation'
import { getConfigOptions } from '@/api/config'

const props = defineProps({
  modelValue: Boolean,
  ctxId: String
})

const emit = defineEmits(['update:modelValue', 'success'])

const dialogVisible = computed({
  get: () => props.modelValue,
  set: (val) => emit('update:modelValue', val)
})

const formRef = ref(null)
const saving = ref(false)

const modelOptions = ref([])
const modelVersionOptions = ref([])
const promptVersionOptions = ref([])

const form = ref({
  resp_id: generateUUID(),
  content: '',
  model: '',
  model_version: '',
  prompt_version: '',
  temperature: 0.7,
  top_p: 0.9
})

const rules = {
  content: [
    { required: true, message: '请输入 response 内容', trigger: 'blur' }
  ],
  model: [
    { required: true, message: '请选择模型', trigger: 'change' }
  ]
}

function generateUUID() {
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function(c) {
    const r = Math.random() * 16 | 0
    const v = c === 'x' ? r : (r & 0x3 | 0x8)
    return v.toString(16)
  })
}

const generateNewRespId = () => {
  form.value.resp_id = generateUUID()
}

const loadConfigOptions = async () => {
  try {
    const [models, versions, prompts] = await Promise.all([
      getConfigOptions('model'),
      getConfigOptions('model_version'),
      getConfigOptions('prompt_version')
    ])

    modelOptions.value = models.options || []
    modelVersionOptions.value = versions.options || []
    promptVersionOptions.value = prompts.options || []
  } catch (error) {
    ElMessage.error('加载配置选项失败: ' + (error.message || '未知错误'))
  }
}

const handleSave = async () => {
  if (!formRef.value) return

  await formRef.value.validate(async (valid) => {
    if (!valid) return

    saving.value = true
    try {
      await createResponse({
        ctx_id: props.ctxId,
        content: form.value.content,
        model: form.value.model,
        model_version: form.value.model_version,
        prompt_version: form.value.prompt_version,
        temperature: form.value.temperature,
        top_p: form.value.top_p
      })

      ElMessage.success('Response 创建成功')
      emit('success')
      handleClose()
    } catch (error) {
      ElMessage.error('创建失败: ' + (error.message || '未知错误'))
    } finally {
      saving.value = false
    }
  })
}

const handleClose = () => {
  formRef.value?.resetFields()
  form.value.resp_id = generateUUID()
  form.value.temperature = 0.7
  form.value.top_p = 0.9
  dialogVisible.value = false
}

onMounted(() => {
  loadConfigOptions()
})
</script>

<style scoped>
:deep(.el-slider) {
  margin-right: 20px;
}
</style>
