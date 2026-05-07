<template>
  <div class="json-schema-section">
    <el-radio-group v-model="mode" @change="handleModeChange" style="margin-bottom: 15px">
      <el-radio label="template">Use Template</el-radio>
      <el-radio label="custom">Custom Schema</el-radio>
    </el-radio-group>

    <!-- Template Mode -->
    <div v-if="mode === 'template'" class="template-mode">
      <el-select
        v-model="selectedTemplate"
        placeholder="Select template"
        @change="applyTemplate"
        style="width: 100%"
      >
        <el-option
          v-for="template in templates"
          :key="template.template_id"
          :label="template.name"
          :value="template.template_id"
        >
          <span>{{ template.name }}</span>
          <span style="float: right; color: #8492a6; font-size: 13px">
            {{ template.description }}
          </span>
        </el-option>
      </el-select>

      <el-card v-if="currentSchema" class="schema-preview" shadow="never" style="margin-top: 10px">
        <template #header>
          <span>Schema Preview</span>
        </template>
        <pre style="max-height: 200px; overflow-y: auto">{{ JSON.stringify(currentSchema, null, 2) }}</pre>
      </el-card>
    </div>

    <!-- Custom Mode -->
    <div v-else class="custom-mode">
      <el-input
        v-model="schemaText"
        type="textarea"
        :rows="10"
        placeholder="Enter JSON Schema..."
        @blur="validateSchema"
      />
      <div class="toolbar" style="margin-top: 10px">
        <el-button size="small" @click="formatSchema">Format</el-button>
        <el-button size="small" @click="resetToTemplate">Reset to Template</el-button>
      </div>
      <el-alert
        v-if="validationError"
        type="error"
        :closable="false"
        style="margin-top: 10px"
      >
        {{ validationError }}
      </el-alert>
    </div>
  </div>
</template>

<script setup>
import { ref, watch, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { getJsonSchemaTemplates } from '@/api/template'

const props = defineProps({
  schema: {
    type: Object,
    default: null
  }
})

const emit = defineEmits(['update:schema', 'schema-changed'])

const mode = ref('template')
const templates = ref([])
const selectedTemplate = ref('')
const currentSchema = ref(props.schema)
const schemaText = ref('')
const validationError = ref('')

const loadTemplates = async () => {
  try {
    const result = await getJsonSchemaTemplates()
    templates.value = result.templates || []

    // Select first template by default
    if (templates.value.length > 0 && !selectedTemplate.value) {
      selectedTemplate.value = templates.value[0].template_id
      applyTemplate()
    }
  } catch (error) {
    console.error('Failed to load templates:', error)
    ElMessage.error('Failed to load templates')
  }
}

const applyTemplate = () => {
  const template = templates.value.find(t => t.template_id === selectedTemplate.value)
  if (template) {
    currentSchema.value = template.schema
    emit('update:schema', template.schema)
    emit('schema-changed', template)
  }
}

const handleModeChange = (newMode) => {
  if (newMode === 'custom' && currentSchema.value) {
    schemaText.value = JSON.stringify(currentSchema.value, null, 2)
  }
}

const validateSchema = () => {
  try {
    const schema = JSON.parse(schemaText.value)
    validationError.value = ''
    currentSchema.value = schema
    emit('update:schema', schema)
    emit('schema-changed', { schema })
  } catch (error) {
    validationError.value = `Invalid JSON: ${error.message}`
  }
}

const formatSchema = () => {
  try {
    const schema = JSON.parse(schemaText.value)
    schemaText.value = JSON.stringify(schema, null, 2)
    validationError.value = ''
  } catch (error) {
    ElMessage.error('Cannot format invalid JSON')
  }
}

const resetToTemplate = () => {
  mode.value = 'template'
  if (selectedTemplate.value) {
    applyTemplate()
  }
}

onMounted(() => {
  loadTemplates()
})
</script>

<style scoped>
.json-schema-section {
  width: 100%;
}

.schema-preview pre {
  margin: 0;
  font-size: 12px;
  font-family: 'Courier New', monospace;
}

.toolbar {
  display: flex;
  gap: 10px;
}
</style>
