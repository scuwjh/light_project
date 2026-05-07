<template>
  <div class="score-field-selector">
    <el-form-item label="Grade Field Path" prop="gradeFieldPath">
      <el-select
        :model-value="fieldPath"
        @update:model-value="val => $emit('update:fieldPath', val)"
        placeholder="Select field"
        style="width: 100%"
        :disabled="!fieldOptions.length"
        :loading="loading"
      >
        <el-option
          v-for="field in fieldOptions"
          :key="field.path"
          :label="`${field.path} (${field.type})`"
          :value="field.path"
        >
          <span>{{ field.path }}</span>
          <el-tag size="small" style="margin-left: 10px; float: right">{{ field.type }}</el-tag>
        </el-option>
      </el-select>
      <div v-if="!fieldOptions.length" class="hint-text">
        No fields available. Please select a JSON schema first.
      </div>
    </el-form-item>

    <el-form-item label="Grade Type">
      <el-radio-group
        :model-value="gradeType"
        @update:model-value="val => $emit('update:gradeType', val)"
      >
        <el-radio label="int">Integer</el-radio>
        <el-radio label="string">String</el-radio>
      </el-radio-group>
    </el-form-item>

    <el-form-item label="Grade Scale">
      <el-input
        :model-value="gradeScale"
        @update:model-value="val => $emit('update:gradeScale', val)"
        placeholder="e.g., 1-5, pass-fail, A-F"
      />
    </el-form-item>
  </div>
</template>

<script setup>
import { ref, watch } from 'vue'
import { extractSchemaFields } from '@/api/template'

const props = defineProps({
  jsonSchema: {
    type: Object,
    default: null
  },
  fieldPath: {
    type: String,
    default: ''
  },
  gradeType: {
    type: String,
    default: 'int'
  },
  gradeScale: {
    type: String,
    default: '1-5'
  }
})

const emit = defineEmits(['update:fieldPath', 'update:gradeType', 'update:gradeScale'])

const fieldOptions = ref([])
const loading = ref(false)

// Watch schema changes and extract fields
watch(() => props.jsonSchema, async (newSchema) => {
  if (!newSchema) {
    fieldOptions.value = []
    return
  }

  loading.value = true
  try {
    const result = await extractSchemaFields(newSchema)
    fieldOptions.value = result.paths || []

    // Auto-select first field if current selection is invalid
    if (fieldOptions.value.length > 0) {
      const currentValid = fieldOptions.value.some(f => f.path === props.fieldPath)
      if (!currentValid) {
        emit('update:fieldPath', fieldOptions.value[0].path)
      }
    }
  } catch (error) {
    console.error('Failed to extract fields:', error)
    fieldOptions.value = []
  } finally {
    loading.value = false
  }
}, { immediate: true, deep: true })
</script>

<style scoped>
.score-field-selector {
  width: 100%;
}

.hint-text {
  margin-top: 5px;
  font-size: 12px;
  color: #909399;
}
</style>
