<template>
  <div class="annotation-detail">
    <el-page-header @back="handleBack" title="Back to List">
      <template #content>
        <span class="page-title">Annotation Detail</span>
      </template>
    </el-page-header>

    <div v-loading="loading" class="content-wrapper">
      <el-row :gutter="20">
        <!-- Left Column: Context Display -->
        <el-col :span="12">
          <CtxDisplay v-if="detailData.ctx" :ctx="detailData.ctx" />
        </el-col>

        <!-- Right Column: Response + Annotation Form -->
        <el-col :span="12">
          <!-- Response Display -->
          <ResponseEditor
            v-if="detailData.response"
            :response="detailData.response"
            :editable="false"
          />

          <!-- Annotation Form -->
          <el-card class="annotation-form">
            <template #header>
              <h3>Annotation</h3>
            </template>

            <el-form
              ref="formRef"
              :model="annotationForm"
              :rules="formRules"
              label-width="100px"
              label-position="top"
            >
              <!-- Grade Selector -->
              <GradeSelector
                v-if="taskConfig"
                v-model="annotationForm.grade"
                :grade-config="taskConfig.judge_output_spec"
                label="Grade"
                :required="true"
                description="Select a grade based on response quality"
              />

              <!-- Note -->
              <el-form-item label="Note" prop="note">
                <el-input
                  v-model="annotationForm.note"
                  type="textarea"
                  :rows="6"
                  placeholder="Enter your review notes (optional)"
                  maxlength="1000"
                  show-word-limit
                />
              </el-form-item>

              <!-- Reviewer Name (Optional) -->
              <el-form-item label="Reviewer" prop="reviewer">
                <el-input
                  v-model="annotationForm.reviewer"
                  placeholder="Your name (optional)"
                  maxlength="100"
                />
              </el-form-item>

              <!-- Action Buttons -->
              <el-form-item>
                <el-button
                  type="primary"
                  size="large"
                  @click="handleSubmit"
                  :loading="submitting"
                  :disabled="!annotationForm.grade"
                >
                  {{ existingEvalId ? 'Update Annotation' : 'Save Annotation' }}
                </el-button>
                <el-button size="large" @click="handleBack">Cancel</el-button>
              </el-form-item>
            </el-form>

            <!-- Existing Annotation Info -->
            <el-alert
              v-if="existingEvalId"
              type="warning"
              title="Existing Annotation"
              :closable="false"
              style="margin-top: 20px"
            >
              <p>This pair has been annotated before (Eval ID: {{ existingEvalId }})</p>
              <p v-if="detailData.evaluation?.human_review?.reviewed_at">
                Last reviewed: {{ formatDateTime(detailData.evaluation.human_review.reviewed_at) }}
              </p>
            </el-alert>
          </el-card>
        </el-col>
      </el-row>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import CtxDisplay from '@/components/CtxDisplay.vue'
import ResponseEditor from '@/components/ResponseEditor.vue'
import GradeSelector from '@/components/GradeSelector.vue'
import { getAnnotationDetail, saveAnnotation, updateAnnotation } from '@/api/annotation'
import { getTasks } from '@/api/task'

const route = useRoute()
const router = useRouter()

const props = defineProps({
  ctx_id: String,
  resp_id: String
})

// Data
const loading = ref(false)
const submitting = ref(false)
const formRef = ref(null)

const detailData = ref({
  ctx: null,
  response: null,
  evaluation: null,
  task: null
})

const annotationForm = ref({
  grade: null,
  note: '',
  reviewer: ''
})

const formRules = {
  grade: [
    { required: true, message: 'Please select a grade', trigger: 'change' }
  ]
}

// Computed
const existingEvalId = computed(() => {
  return detailData.value.evaluation?.eval_id || null
})

const taskConfig = computed(() => {
  return detailData.value.task || null
})

// Methods
const loadDetail = async () => {
  loading.value = true
  try {
    const response = await getAnnotationDetail(props.ctx_id, props.resp_id)
    detailData.value = response.data || {}

    // Pre-fill form if existing evaluation
    if (detailData.value.evaluation?.human_review) {
      const review = detailData.value.evaluation.human_review
      annotationForm.value.grade = review.grade
      annotationForm.value.note = review.note || ''
      annotationForm.value.reviewer = review.reviewer || ''
    }
  } catch (error) {
    ElMessage.error('Failed to load annotation detail: ' + (error.message || 'Unknown error'))
  } finally {
    loading.value = false
  }
}

const loadTaskConfig = async () => {
  try {
    const taskId = route.query.task_id
    if (!taskId) {
      ElMessage.warning('No task_id in query, some features may not work')
      return
    }

    const response = await getTasks({ task_id: taskId })
    const tasks = response.data || []
    if (tasks.length > 0) {
      detailData.value.task = tasks[0]
    }
  } catch (error) {
    console.error('Failed to load task config:', error)
  }
}

const handleSubmit = async () => {
  if (!formRef.value) return

  await formRef.value.validate(async (valid) => {
    if (!valid) {
      ElMessage.warning('Please complete the required fields')
      return
    }

    // Confirm submission
    try {
      await ElMessageBox.confirm(
        existingEvalId.value
          ? 'This will update the existing annotation. Continue?'
          : 'Save this annotation?',
        'Confirmation',
        {
          confirmButtonText: 'Confirm',
          cancelButtonText: 'Cancel',
          type: 'info'
        }
      )
    } catch {
      return // User cancelled
    }

    submitting.value = true
    try {
      const payload = {
        ctx_id: props.ctx_id,
        resp_id: props.resp_id,
        grade: annotationForm.value.grade,
        note: annotationForm.value.note,
        reviewer: annotationForm.value.reviewer || 'Anonymous'
      }

      if (existingEvalId.value) {
        // Update existing
        await updateAnnotation(existingEvalId.value, payload)
        ElMessage.success('Annotation updated successfully!')
      } else {
        // Create new
        await saveAnnotation(payload)
        ElMessage.success('Annotation saved successfully!')
      }

      // Go back to list
      setTimeout(() => {
        handleBack()
      }, 1000)
    } catch (error) {
      ElMessage.error('Failed to save annotation: ' + (error.message || 'Unknown error'))
    } finally {
      submitting.value = false
    }
  })
}

const handleBack = () => {
  router.push({
    name: 'ManualAnnotation',
    query: route.query.task_id ? { task_id: route.query.task_id } : {}
  })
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

// Lifecycle
onMounted(() => {
  loadTaskConfig()
  loadDetail()
})
</script>

<style scoped>
.annotation-detail {
  padding: 20px;
}

.page-title {
  font-size: 18px;
  font-weight: bold;
}

.content-wrapper {
  margin-top: 20px;
}

.annotation-form {
  margin-top: 20px;
}

.annotation-form h3 {
  margin: 0;
  font-size: 16px;
}

:deep(.el-page-header) {
  margin-bottom: 20px;
}
</style>
