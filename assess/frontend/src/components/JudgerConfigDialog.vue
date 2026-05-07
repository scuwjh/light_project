<template>
  <el-dialog
    v-model="dialogVisible"
    :title="`Configure Judger: ${judgerName}`"
    width="600px"
    @close="handleClose"
  >
    <el-form label-width="120px">
      <!-- Temperature Slider -->
      <el-form-item label="Temperature">
        <div style="display: flex; align-items: center; gap: 16px; width: 100%;">
          <el-slider
            v-model="localConfig.temperature"
            :min="0"
            :max="1"
            :step="0.1"
            :show-tooltip="true"
            :format-tooltip="formatTemperatureTooltip"
            style="flex: 1; min-width: 200px;"
          />
          <el-input-number
            v-model="localConfig.temperature"
            :min="0"
            :max="1"
            :step="0.1"
            :precision="1"
            controls-position="right"
            style="width: 120px;"
          />
        </div>
        <div style="margin-top: 8px; font-size: 12px; color: #909399;">
          Range: 0.0 (deterministic) to 1.0 (creative), step: 0.1
        </div>
      </el-form-item>

      <!-- Prompt Template Selector -->
      <el-form-item label="Prompt Template">
        <div style="display: flex; gap: 8px; width: 100%;">
          <el-select
            v-model="localConfig.promptTemplate"
            placeholder="Select prompt template"
            style="flex: 1;"
          >
            <el-option
              v-for="template in promptTemplates"
              :key="template.id"
              :label="template.name"
              :value="template.id"
            >
              <div style="display: flex; justify-content: space-between; align-items: center;">
                <span>{{ template.name }}</span>
                <div style="display: flex; gap: 4px;">
                  <el-button
                    type="primary"
                    size="small"
                    text
                    @click.stop="handleEditTemplate(template)"
                  >
                    Edit
                  </el-button>
                  <el-button
                    type="danger"
                    size="small"
                    text
                    @click.stop="handleDeleteTemplate(template.id)"
                  >
                    Delete
                  </el-button>
                </div>
              </div>
            </el-option>
          </el-select>
          <el-button type="primary" @click="showImportDialog = true">
            <el-icon><Upload /></el-icon>
            Import
          </el-button>
        </div>
      </el-form-item>

      <!-- Preview Selected Template -->
      <el-form-item v-if="selectedTemplate" label="Preview">
        <el-input
          :model-value="selectedTemplate.content"
          type="textarea"
          :rows="6"
          readonly
          style="font-family: monospace; font-size: 12px;"
        />
      </el-form-item>
    </el-form>

    <template #footer>
      <el-button @click="handleClose">Cancel</el-button>
      <el-button type="primary" @click="handleSave">Save</el-button>
    </template>

    <!-- Import Template Dialog -->
    <el-dialog
      v-model="showImportDialog"
      title="Import Prompt Template"
      width="500px"
      append-to-body
    >
      <el-form label-width="100px">
        <el-form-item label="Template Name" required>
          <el-input
            v-model="newTemplate.name"
            placeholder="Enter template name"
          />
        </el-form-item>
        <el-form-item label="Content" required>
          <el-input
            v-model="newTemplate.content"
            type="textarea"
            :rows="8"
            placeholder="Enter prompt template content..."
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showImportDialog = false">Cancel</el-button>
        <el-button type="primary" @click="handleImportTemplate">Import</el-button>
      </template>
    </el-dialog>

    <!-- Edit Template Dialog -->
    <el-dialog
      v-model="showEditDialog"
      title="Edit Prompt Template"
      width="500px"
      append-to-body
    >
      <el-form label-width="100px">
        <el-form-item label="Template Name" required>
          <el-input
            v-model="editingTemplate.name"
            placeholder="Enter template name"
          />
        </el-form-item>
        <el-form-item label="Content" required>
          <el-input
            v-model="editingTemplate.content"
            type="textarea"
            :rows="8"
            placeholder="Enter prompt template content..."
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showEditDialog = false">Cancel</el-button>
        <el-button type="primary" @click="handleUpdateTemplate">Update</el-button>
      </template>
    </el-dialog>
  </el-dialog>
</template>

<script setup>
import { ref, computed, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Upload } from '@element-plus/icons-vue'

const props = defineProps({
  modelValue: Boolean,
  judgerId: String,
  judgerName: String,
  config: {
    type: Object,
    default: () => ({
      temperature: 0.7,
      promptTemplate: ''
    })
  }
})

const emit = defineEmits(['update:modelValue', 'save'])

const dialogVisible = computed({
  get: () => props.modelValue,
  set: (val) => emit('update:modelValue', val)
})

// Local config state
const localConfig = ref({
  temperature: 0.7,
  promptTemplate: ''
})

// Prompt templates stored in localStorage
const promptTemplates = ref([])
const showImportDialog = ref(false)
const showEditDialog = ref(false)
const newTemplate = ref({
  name: '',
  content: ''
})
const editingTemplate = ref({
  id: '',
  name: '',
  content: ''
})

// Computed selected template
const selectedTemplate = computed(() => {
  return promptTemplates.value.find(t => t.id === localConfig.value.promptTemplate)
})

// Load prompt templates from localStorage
const loadPromptTemplates = () => {
  const stored = localStorage.getItem('judger_prompt_templates')
  if (stored) {
    try {
      promptTemplates.value = JSON.parse(stored)
    } catch (e) {
      console.error('Failed to load prompt templates:', e)
      promptTemplates.value = []
    }
  } else {
    // Initialize with default template
    promptTemplates.value = [
      {
        id: 'default',
        name: 'Default Template',
        content: `You are an expert judge evaluating the quality of AI responses.

Given the conversation context and a response, please evaluate it based on the following criteria:
- Accuracy and correctness
- Helpfulness and relevance
- Clarity and coherence
- Tone and professionalism

Provide your evaluation in the following format:
1. Score: [score category from task definition]
2. Reasoning: [detailed explanation of your judgment]`
      }
    ]
    savePromptTemplates()
  }
}

// Save prompt templates to localStorage
const savePromptTemplates = () => {
  localStorage.setItem('judger_prompt_templates', JSON.stringify(promptTemplates.value))
}

// Format temperature tooltip
const formatTemperatureTooltip = (value) => {
  return value.toFixed(1)
}

// Import new template
const handleImportTemplate = () => {
  if (!newTemplate.value.name.trim()) {
    ElMessage.warning('Please enter template name')
    return
  }
  if (!newTemplate.value.content.trim()) {
    ElMessage.warning('Please enter template content')
    return
  }

  const templateId = `template_${Date.now()}`
  promptTemplates.value.push({
    id: templateId,
    name: newTemplate.value.name.trim(),
    content: newTemplate.value.content.trim()
  })

  savePromptTemplates()

  // Auto-select the newly imported template
  localConfig.value.promptTemplate = templateId

  ElMessage.success('Template imported successfully')
  showImportDialog.value = false
  newTemplate.value = { name: '', content: '' }
}

// Edit template
const handleEditTemplate = (template) => {
  if (template.id === 'default') {
    ElMessage.warning('Cannot edit default template')
    return
  }

  editingTemplate.value = {
    id: template.id,
    name: template.name,
    content: template.content
  }
  showEditDialog.value = true
}

// Update template
const handleUpdateTemplate = () => {
  if (!editingTemplate.value.name.trim()) {
    ElMessage.warning('Please enter template name')
    return
  }
  if (!editingTemplate.value.content.trim()) {
    ElMessage.warning('Please enter template content')
    return
  }

  const index = promptTemplates.value.findIndex(t => t.id === editingTemplate.value.id)
  if (index !== -1) {
    promptTemplates.value[index] = {
      id: editingTemplate.value.id,
      name: editingTemplate.value.name.trim(),
      content: editingTemplate.value.content.trim()
    }

    savePromptTemplates()
    ElMessage.success('Template updated successfully')
    showEditDialog.value = false
    editingTemplate.value = { id: '', name: '', content: '' }
  }
}

// Delete template
const handleDeleteTemplate = async (templateId) => {
  if (templateId === 'default') {
    ElMessage.warning('Cannot delete default template')
    return
  }

  try {
    await ElMessageBox.confirm(
      'Are you sure you want to delete this template?',
      'Warning',
      {
        confirmButtonText: 'Delete',
        cancelButtonText: 'Cancel',
        type: 'warning'
      }
    )

    promptTemplates.value = promptTemplates.value.filter(t => t.id !== templateId)
    savePromptTemplates()

    // Clear selection if deleted template was selected
    if (localConfig.value.promptTemplate === templateId) {
      localConfig.value.promptTemplate = ''
    }

    ElMessage.success('Template deleted successfully')
  } catch {
    // User cancelled
  }
}

// Save configuration
const handleSave = () => {
  if (!localConfig.value.promptTemplate) {
    ElMessage.warning('Please select a prompt template')
    return
  }

  emit('save', {
    judgerId: props.judgerId,
    config: {
      temperature: localConfig.value.temperature,
      promptTemplate: localConfig.value.promptTemplate,
      promptContent: selectedTemplate.value?.content || ''
    }
  })

  ElMessage.success('Configuration saved')
  dialogVisible.value = false
}

const handleClose = () => {
  dialogVisible.value = false
}

// Watch dialog visibility to reset local config
watch(dialogVisible, (newVal) => {
  if (newVal) {
    loadPromptTemplates()
    // Initialize local config with props
    localConfig.value = {
      temperature: props.config?.temperature ?? 0.7,
      promptTemplate: props.config?.promptTemplate ?? 'default'
    }
  }
})
</script>

<style scoped>
:deep(.el-slider) {
  margin-right: 16px;
}

:deep(.el-option .el-button) {
  padding: 0 8px;
}
</style>
