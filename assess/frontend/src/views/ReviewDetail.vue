<template>
  <div class="review-detail">
    <el-page-header @back="handleBack" title="Back to Review List">
      <template #content>
        <span class="page-title">Review Detail</span>
      </template>
    </el-page-header>

    <div v-loading="loading" class="content-wrapper">
      <el-row :gutter="20">
        <!-- Left Column: Context + Response Display -->
        <el-col :span="12">
          <!-- Context Display -->
          <CtxDisplay v-if="detailData.ctx" :ctx="detailData.ctx" />

          <!-- Response Display -->
          <ResponseEditor
            v-if="detailData.response"
            :response="detailData.response"
            :editable="false"
            style="margin-top: 20px"
          />
        </el-col>

        <!-- Right Column: LLM Output + Review Form -->
        <el-col :span="12">
          <!-- LLM Raw Output -->
          <el-card class="llm-output">
            <template #header>
              <div class="card-header">
                <h3>LLM Evaluation Output</h3>
                <el-tag v-if="detailData.judger" type="info">
                  {{ detailData.judger.name }}
                </el-tag>
              </div>
            </template>

            <!-- Machine Grade -->
            <div class="grade-section">
              <strong>Machine Grade:</strong>
              <el-tag v-if="detailData.evaluation?.machine_grade !== null" type="primary" size="large">
                {{ detailData.evaluation.machine_grade }}
              </el-tag>
              <el-tag v-else type="info">Not parsed</el-tag>
            </div>

            <!-- Raw Output -->
            <el-collapse v-model="activeCollapse" style="margin-top: 15px">
              <el-collapse-item title="Raw LLM Output" name="output">
                <pre class="llm-text">{{ detailData.evaluation?.raw_judge?.output || 'N/A' }}</pre>
              </el-collapse-item>

              <el-collapse-item title="LLM Thinking Process" name="think">
                <pre class="llm-text">{{ detailData.evaluation?.raw_judge?.think || 'N/A' }}</pre>
              </el-collapse-item>

              <el-collapse-item title="Grade Parse Info" name="parse">
                <pre class="llm-text">{{ JSON.stringify(detailData.evaluation?.grade_parse, null, 2) }}</pre>
              </el-collapse-item>
            </el-collapse>
          </el-card>

          <!-- Human Review Form -->
          <el-card class="review-form">
            <template #header>
              <h3>Human Review</h3>
            </template>

            <el-form
              ref="formRef"
              :model="reviewForm"
              :rules="formRules"
              label-width="100px"
              label-position="top"
            >
              <!-- Grade Selector -->
              <GradeSelector
                v-if="taskConfig"
                v-model="reviewForm.grade"
                :grade-config="taskConfig.judge_output_spec"
                label="Your Grade"
                :required="true"
                description="Review and correct the machine grade if needed"
              />

              <!-- Note -->
              <el-form-item label="Review Note" prop="note">
                <el-input
                  v-model="reviewForm.note"
                  type="textarea"
                  :rows="6"
                  placeholder="Explain why you agree/disagree with machine grade (optional)"
                  maxlength="1000"
                  show-word-limit
                />
              </el-form-item>

              <!-- Reviewer Name -->
              <el-form-item label="Reviewer" prop="reviewer">
                <el-input
                  v-model="reviewForm.reviewer"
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
                  :disabled="!reviewForm.grade"
                >
                  {{ existingReview ? 'Update Review' : 'Submit Review' }}
                </el-button>
                <el-button size="large" @click="handleBack">Cancel</el-button>
              </el-form-item>
            </el-form>

            <!-- Existing Review Info -->
            <el-alert
              v-if="existingReview"
              type="warning"
              title="Existing Review"
              :closable="false"
              style="margin-top: 20px"
            >
              <p>Previous grade: {{ existingReview.grade }}</p>
              <p v-if="existingReview.reviewer">Reviewer: {{ existingReview.reviewer }}</p>
              <p v-if="existingReview.reviewed_at">
                Last reviewed: {{ formatDateTime(existingReview.reviewed_at) }}
              </p>
            </el-alert>

            <!-- Conflict Warning -->
            <el-alert
              v-if="hasConflict"
              type="error"
              title="Grade Conflict Detected"
              :closable="false"
              style="margin-top: 10px"
            >
              <p>Your grade ({{ reviewForm.grade }}) differs from machine grade ({{ detailData.evaluation?.machine_grade }})</p>
              <p>Please provide a note explaining the discrepancy.</p>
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
import { getReviewDetail, updateReview } from '@/api/review'
import { getTasks } from '@/api/task'

const route = useRoute()
const router = useRouter()

const props = defineProps({
  eval_id: String
})

// Data
const loading = ref(false)
const submitting = ref(false)
const formRef = ref(null)
const activeCollapse = ref(['output'])

const detailData = ref({
  ctx: null,
  response: null,
  evaluation: null,
  judger: null
})

const reviewForm = ref({
  grade: null,
  note: '',
  reviewer: ''
})

const formRules = {
  grade: [
    { required: true, message: 'Please select a grade', trigger: 'change' }
  ]
}

const taskConfig = ref(null)

// Computed
const existingReview = computed(() => {
  return detailData.value.evaluation?.human_review || null
})

const hasConflict = computed(() => {
  const machineGrade = detailData.value.evaluation?.machine_grade
  const humanGrade = reviewForm.value.grade
  return machineGrade !== null && humanGrade !== null && machineGrade !== humanGrade
})

// Methods
const loadDetail = async () => {
  loading.value = true
  try {
    const response = await getReviewDetail(props.eval_id)
    detailData.value = response || {}

    // Pre-fill form if existing review
    if (detailData.value.evaluation?.human_review) {
      const review = detailData.value.evaluation.human_review
      reviewForm.value.grade = review.grade
      reviewForm.value.note = review.note || ''
      reviewForm.value.reviewer = review.reviewer || ''
    } else {
      // Pre-fill with machine grade if no review yet
      reviewForm.value.grade = detailData.value.evaluation?.machine_grade
    }
  } catch (error) {
    ElMessage.error('Failed to load review detail: ' + (error.message || 'Unknown error'))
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
    const tasks = response || []
    if (tasks.length > 0) {
      taskConfig.value = tasks[0]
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
        existingReview.value
          ? 'This will update the existing review. Continue?'
          : 'Submit this review?',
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
      await updateReview(props.eval_id, {
        grade: reviewForm.value.grade,
        note: reviewForm.value.note,
        reviewer: reviewForm.value.reviewer || 'Anonymous'
      })

      ElMessage.success(existingReview.value ? 'Review updated successfully!' : 'Review submitted successfully!')

      // Go back to list
      setTimeout(() => {
        handleBack()
      }, 1000)
    } catch (error) {
      ElMessage.error('Failed to submit review: ' + (error.message || 'Unknown error'))
    } finally {
      submitting.value = false
    }
  })
}

const handleBack = () => {
  router.push({
    name: 'AutoReview',
    query: route.query.task_id ? { task_id: route.query.task_id } : {}
  })
}

const formatDateTime = (timestamp) => {
  if (!timestamp) return ''
  const date = new Date(timestamp * 1000) // Convert from Unix timestamp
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
.review-detail {
  padding: 20px;
}

.page-title {
  font-size: 18px;
  font-weight: bold;
}

.content-wrapper {
  margin-top: 20px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.card-header h3 {
  margin: 0;
  font-size: 16px;
}

.llm-output {
  margin-bottom: 20px;
}

.grade-section {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px;
  background: #f5f7fa;
  border-radius: 4px;
}

.llm-text {
  background: #f5f5f5;
  padding: 15px;
  border-radius: 4px;
  white-space: pre-wrap;
  word-wrap: break-word;
  max-height: 400px;
  overflow-y: auto;
  font-family: 'Courier New', monospace;
  font-size: 13px;
  line-height: 1.5;
}

.review-form h3 {
  margin: 0;
  font-size: 16px;
}

:deep(.el-page-header) {
  margin-bottom: 20px;
}

:deep(.el-collapse-item__header) {
  font-weight: 500;
}
</style>
