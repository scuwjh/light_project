<template>
  <el-dialog
    v-model="dialogVisible"
    title="Create Task"
    width="900px"
    :before-close="handleClose"
  >
    <el-form ref="formRef" :model="formData" :rules="rules" label-width="140px">
      <!-- 1. Basic Information -->
      <el-divider content-position="left">Basic Information</el-divider>
      <el-form-item label="Task Name" prop="name">
        <el-input v-model="formData.name" placeholder="Enter task name" />
      </el-form-item>
      <el-form-item label="Description">
        <el-input v-model="formData.desc" type="textarea" :rows="3" />
      </el-form-item>

      <!-- 2. Contexts Selection -->
      <el-divider content-position="left">Contexts</el-divider>
      <ContextsSelectionSection
        v-model:selectedIds="formData.selectedContextIds"
        v-model:importedContexts="formData.importedContextIds"
      />

      <!-- 3. Judgers Configuration -->
      <el-divider content-position="left">Judgers</el-divider>
      <JudgersSection
        v-model:judgerIds="formData.judgerIds"
        v-model:defaultJudger="formData.defaultJudgerId"
      />

      <!-- 4. JSON Schema -->
      <el-divider content-position="left">JSON Output Format</el-divider>
      <JsonSchemaSection
        v-model:schema="formData.jsonSchema"
        @schema-changed="handleSchemaChange"
      />

      <!-- 5. Score Field Selection -->
      <el-divider content-position="left">Score Field</el-divider>
      <ScoreFieldSelector
        :json-schema="formData.jsonSchema"
        v-model:field-path="formData.gradeFieldPath"
        v-model:grade-type="formData.gradeType"
        v-model:grade-scale="formData.gradeScale"
      />

      <!-- 6. Tags -->
      <el-divider content-position="left">Tags (Optional)</el-divider>
      <el-form-item label="Tags">
        <el-tag
          v-for="(tag, index) in formData.tags"
          :key="`tag-${index}-${tag}`"
          closable
          @close="handleRemoveTag(tag)"
          style="margin-right: 5px"
        >
          {{ tag }}
        </el-tag>
        <el-input
          v-if="tagInputVisible"
          ref="tagInputRef"
          v-model="tagInputValue"
          size="small"
          style="width: 100px"
          @blur="handleTagInputConfirm"
          @keyup.enter="handleTagInputConfirm"
        />
        <el-button v-else size="small" @click="showTagInput">+ Add Tag</el-button>
      </el-form-item>
    </el-form>

    <template #footer>
      <el-button @click="handleClose">Cancel</el-button>
      <el-button type="primary" :loading="submitting" @click="handleSubmit">
        Create Task
      </el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { ref, reactive, computed, nextTick } from 'vue'
import { ElMessage } from 'element-plus'
import { createTask } from '@/api/task'
import ContextsSelectionSection from './ContextsSelectionSection.vue'
import JudgersSection from './JudgersSection.vue'
import JsonSchemaSection from './JsonSchemaSection.vue'
import ScoreFieldSelector from './ScoreFieldSelector.vue'

const props = defineProps({
  visible: {
    type: Boolean,
    default: false
  }
})

const emit = defineEmits(['update:visible', 'task-created'])

const dialogVisible = computed({
  get: () => props.visible,
  set: (val) => emit('update:visible', val)
})

const formRef = ref(null)
const submitting = ref(false)

// Form data
const formData = reactive({
  name: '',
  desc: '',
  selectedContextIds: [],
  importedContextIds: [],
  judgerIds: [],
  defaultJudgerId: '',
  jsonSchema: null,
  gradeFieldPath: '$.grade',
  gradeType: 'int',
  gradeScale: '1-5',
  tags: []
})

// Tag input
const tagInputVisible = ref(false)
const tagInputValue = ref('')
const tagInputRef = ref(null)

// Validation rules
const rules = {
  name: [
    { required: true, message: 'Task name is required', trigger: 'blur' },
    { min: 3, max: 255, message: 'Length should be 3-255 characters', trigger: 'blur' }
  ]
}

const handleSchemaChange = (templateData) => {
  // Auto-fill grade fields from template
  if (templateData.default_field_path) {
    formData.gradeFieldPath = templateData.default_field_path
  }
  if (templateData.grade_type) {
    formData.gradeType = templateData.grade_type
  }
  if (templateData.grade_scale) {
    formData.gradeScale = templateData.grade_scale
  }
}

const showTagInput = () => {
  tagInputVisible.value = true
  nextTick(() => {
    tagInputRef.value?.focus()
  })
}

const handleTagInputConfirm = () => {
  if (tagInputValue.value && !formData.tags.includes(tagInputValue.value)) {
    formData.tags.push(tagInputValue.value)
  }
  tagInputValue.value = ''
  tagInputVisible.value = false
}

const handleRemoveTag = (tag) => {
  const index = formData.tags.indexOf(tag)
  if (index > -1) {
    formData.tags.splice(index, 1)
  }
}

const handleClose = () => {
  dialogVisible.value = false
}

const resetForm = () => {
  formData.name = ''
  formData.desc = ''
  formData.selectedContextIds = []
  formData.importedContextIds = []
  formData.judgerIds = []
  formData.defaultJudgerId = ''
  formData.jsonSchema = null
  formData.gradeFieldPath = '$.grade'
  formData.gradeType = 'int'
  formData.gradeScale = '1-5'
  formData.tags = []
  formRef.value?.resetFields()
}

const handleSubmit = async () => {
  if (!formRef.value) return

  try {
    await formRef.value.validate()
  } catch (error) {
    ElMessage.warning('Please fill in all required fields')
    return
  }

  // Combine all context IDs (existing + imported)
  const allContextIds = [
    ...formData.selectedContextIds,
    ...formData.importedContextIds
  ]

  const payload = {
    name: formData.name,
    desc: formData.desc,
    ctx_ids: allContextIds,
    judger_ids: formData.judgerIds,
    default_judger_id: formData.defaultJudgerId,
    judge_output_spec: {
      schema_version: 'v1',
      json_schema: formData.jsonSchema,
      grade_field_path: formData.gradeFieldPath,
      grade_type: formData.gradeType,
      grade_scale: formData.gradeScale
    },
    tags: formData.tags
  }

  submitting.value = true
  try {
    await createTask(payload)
    ElMessage.success('Task created successfully')
    dialogVisible.value = false
    resetForm()
    emit('task-created')
  } catch (error) {
    console.error('Failed to create task:', error)
    ElMessage.error('Failed to create task')
  } finally {
    submitting.value = false
  }
}
</script>

<style scoped>
.el-divider {
  margin: 20px 0;
}
</style>
