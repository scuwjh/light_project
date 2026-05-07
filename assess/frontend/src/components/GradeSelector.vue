<template>
  <div class="grade-selector">
    <el-form-item :label="label" :required="required">
      <el-radio-group
        :model-value="modelValue"
        @update:model-value="handleChange"
        :disabled="disabled"
      >
        <el-radio
          v-for="grade in gradeOptions"
          :key="grade.value"
          :value="grade.value"
          :label="grade.value"
        >
          {{ grade.label }}
        </el-radio>
      </el-radio-group>
      <div v-if="description" class="grade-description">
        {{ description }}
      </div>
    </el-form-item>
  </div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  modelValue: {
    type: [Number, String],
    default: null
  },
  gradeConfig: {
    type: Object,
    required: true,
    // Example: { grade_scale: "1-5", grade_type: "int" }
    // Or: { grade_scale: "pass-fail", grade_type: "string" }
  },
  label: {
    type: String,
    default: 'Grade'
  },
  required: {
    type: Boolean,
    default: true
  },
  disabled: {
    type: Boolean,
    default: false
  },
  description: {
    type: String,
    default: ''
  }
})

const emit = defineEmits(['update:modelValue', 'change'])

const gradeOptions = computed(() => {
  const { grade_scale, grade_type } = props.gradeConfig

  if (!grade_scale) return []

  // Handle numeric scales like "1-5"
  if (grade_scale.includes('-') && !isNaN(grade_scale.split('-')[0])) {
    const [min, max] = grade_scale.split('-').map(Number)
    return Array.from({ length: max - min + 1 }, (_, i) => ({
      value: min + i,
      label: `Grade ${min + i}`
    }))
  }

  // Handle custom scales like "pass-fail", "good-bad"
  const options = grade_scale.split('-')
  return options.map(opt => ({
    value: grade_type === 'int' ? parseInt(opt) : opt,
    label: opt.charAt(0).toUpperCase() + opt.slice(1)
  }))
})

const handleChange = (value) => {
  emit('update:modelValue', value)
  emit('change', value)
}
</script>

<style scoped>
.grade-selector {
  margin: 10px 0;
}

.grade-description {
  margin-top: 8px;
  font-size: 12px;
  color: #909399;
  line-height: 1.5;
}

:deep(.el-radio-group) {
  display: flex;
  flex-wrap: wrap;
  gap: 15px;
}

:deep(.el-radio) {
  margin-right: 0;
}
</style>
