<template>
  <el-dialog
    v-model="dialogVisible"
    title="Context详情"
    width="700px"
    :before-close="handleClose"
  >
    <div v-if="contextData" class="ctx-detail">
      <!-- Context Info -->
      <div class="ctx-info">
        <el-descriptions :column="2" border size="small">
          <el-descriptions-item label="Context ID">
            <el-text size="small" type="info">{{ contextData.ctx_id }}</el-text>
          </el-descriptions-item>
          <el-descriptions-item label="Strategy">
            <el-tag size="small">{{ contextData.input?.strategy || '-' }}</el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="Order DateTime" v-if="contextData.input?.order_datetime">
            {{ contextData.input.order_datetime }}
          </el-descriptions-item>
          <el-descriptions-item label="Note" v-if="contextData.note">
            {{ contextData.note }}
          </el-descriptions-item>
        </el-descriptions>
      </div>

      <!-- Message Conversation -->
      <div class="conversation-container">
        <div class="conversation-header">
          <el-icon><ChatDotRound /></el-icon>
          <span>对话记录</span>
        </div>

        <div class="messages-wrapper">
          <div
            v-for="(message, index) in messages"
            :key="index"
            :class="['message-item', message.from_user ? 'user-message' : 'assistant-message']"
          >
            <div class="message-avatar">
              <el-avatar :size="32" :style="{ backgroundColor: message.from_user ? '#409eff' : '#67c23a' }">
                <el-icon>
                  <User v-if="message.from_user" />
                  <Service v-else />
                </el-icon>
              </el-avatar>
            </div>

            <div class="message-content-wrapper">
              <div class="message-header">
                <span class="message-role">{{ message.from_user ? 'User' : 'Assistant' }}</span>
                <span class="message-time">{{ formatTimestamp(message.ts_ms) }}</span>
              </div>
              <div class="message-bubble">
                <div class="message-text">{{ message.text || '(空消息)' }}</div>
              </div>
            </div>
          </div>

          <div v-if="!messages || messages.length === 0" class="empty-messages">
            <el-empty description="暂无对话记录" :image-size="80" />
          </div>
        </div>
      </div>

      <!-- Tags -->
      <div v-if="contextData.tags && contextData.tags.length > 0" class="ctx-tags">
        <div class="tags-label">标签：</div>
        <el-tag
          v-for="(tag, index) in contextData.tags"
          :key="index"
          size="small"
          style="margin-right: 5px"
        >
          {{ tag }}
        </el-tag>
      </div>
    </div>

    <template #footer>
      <el-button @click="handleClose">关闭</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { ref, computed, watch } from 'vue'
import { ChatDotRound, User, Service } from '@element-plus/icons-vue'

const props = defineProps({
  visible: {
    type: Boolean,
    default: false
  },
  context: {
    type: Object,
    default: null
  }
})

const emit = defineEmits(['update:visible'])

const dialogVisible = computed({
  get: () => props.visible,
  set: (val) => emit('update:visible', val)
})

const contextData = ref(null)

const messages = computed(() => {
  if (!contextData.value?.input?.msc_dict) {
    return []
  }
  return contextData.value.input.msc_dict
})

watch(() => props.context, (newContext) => {
  if (newContext) {
    contextData.value = newContext
  }
}, { immediate: true })

const formatTimestamp = (ts_ms) => {
  if (!ts_ms) return '-'
  const date = new Date(ts_ms)
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  const hours = String(date.getHours()).padStart(2, '0')
  const minutes = String(date.getMinutes()).padStart(2, '0')
  const seconds = String(date.getSeconds()).padStart(2, '0')
  return `${year}-${month}-${day} ${hours}:${minutes}:${seconds}`
}

const handleClose = () => {
  dialogVisible.value = false
}
</script>

<style scoped>
.ctx-detail {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.ctx-info {
  padding: 10px 0;
}

.conversation-container {
  border: 1px solid #ebeef5;
  border-radius: 4px;
  overflow: hidden;
}

.conversation-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px 16px;
  background-color: #f5f7fa;
  border-bottom: 1px solid #ebeef5;
  font-weight: 500;
  color: #303133;
}

.messages-wrapper {
  max-height: 400px;
  overflow-y: auto;
  padding: 16px;
  background-color: #fafafa;
}

.message-item {
  display: flex;
  margin-bottom: 16px;
  gap: 12px;
}

.message-item:last-child {
  margin-bottom: 0;
}

.user-message {
  flex-direction: row;
}

.assistant-message {
  flex-direction: row;
}

.message-avatar {
  flex-shrink: 0;
}

.message-content-wrapper {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 4px;
  max-width: 80%;
}

.message-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 0 8px;
}

.message-role {
  font-size: 12px;
  font-weight: 600;
  color: #606266;
}

.message-time {
  font-size: 11px;
  color: #909399;
}

.message-bubble {
  background-color: #fff;
  border-radius: 8px;
  padding: 10px 14px;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.05);
  border: 1px solid #e4e7ed;
}

.user-message .message-bubble {
  background-color: #ecf5ff;
  border-color: #d9ecff;
}

.assistant-message .message-bubble {
  background-color: #f0f9ff;
  border-color: #c6f6d5;
}

.message-text {
  font-size: 14px;
  line-height: 1.6;
  color: #303133;
  word-wrap: break-word;
  white-space: pre-wrap;
}

.empty-messages {
  display: flex;
  justify-content: center;
  align-items: center;
  min-height: 200px;
}

.ctx-tags {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 0;
}

.tags-label {
  font-size: 14px;
  font-weight: 500;
  color: #606266;
}

/* Scrollbar styling */
.messages-wrapper::-webkit-scrollbar {
  width: 6px;
}

.messages-wrapper::-webkit-scrollbar-track {
  background: #f1f1f1;
  border-radius: 3px;
}

.messages-wrapper::-webkit-scrollbar-thumb {
  background: #c1c1c1;
  border-radius: 3px;
}

.messages-wrapper::-webkit-scrollbar-thumb:hover {
  background: #a8a8a8;
}
</style>
