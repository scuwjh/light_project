<template>
  <div class="ctx-display">
    <el-card>
      <template #header>
        <div class="ctx-header">
          <span class="ctx-title">Context</span>
          <el-tag v-if="ctx.meta?.source" size="small" type="info">
            {{ ctx.meta.source }}
          </el-tag>
        </div>
      </template>

      <!-- MSC Prompt -->
      <div v-if="ctx.msc_prompt" class="msc-prompt-section">
        <h4>System Prompt:</h4>
        <div class="msc-prompt">{{ ctx.msc_prompt }}</div>
      </div>

      <!-- Conversation Messages -->
      <div v-if="ctx.input?.msc_dict && ctx.input.msc_dict.length > 0" class="conversation-section">
        <h4>Conversation:</h4>
        <div class="messages">
          <div
            v-for="(msg, index) in ctx.input.msc_dict"
            :key="index"
            :class="['message-bubble', msg.from_user ? 'user-message' : 'assistant-message']"
          >
            <div class="message-header">
              <span class="message-role">
                {{ msg.from_user ? 'User' : 'Assistant' }}
              </span>
              <span v-if="msg.ts_ms" class="message-time">
                {{ formatTimestamp(msg.ts_ms) }}
              </span>
            </div>
            <div class="message-content">{{ msg.text }}</div>
          </div>
        </div>
      </div>

      <!-- Additional Metadata -->
      <div v-if="ctx.input?.strategy || ctx.input?.order_datetime" class="metadata-section">
        <el-descriptions :column="2" size="small" border>
          <el-descriptions-item v-if="ctx.input.strategy" label="Strategy">
            {{ ctx.input.strategy }}
          </el-descriptions-item>
          <el-descriptions-item v-if="ctx.input.order_datetime" label="Order Time">
            {{ ctx.input.order_datetime }}
          </el-descriptions-item>
        </el-descriptions>
      </div>

      <!-- Tags -->
      <div v-if="ctx.tags && ctx.tags.length > 0" class="tags-section">
        <el-tag
          v-for="tag in ctx.tags"
          :key="tag"
          size="small"
          style="margin-right: 8px;"
        >
          {{ tag }}
        </el-tag>
      </div>

      <!-- Note -->
      <div v-if="ctx.note" class="note-section">
        <h4>Note:</h4>
        <div class="note-content">{{ ctx.note }}</div>
      </div>
    </el-card>
  </div>
</template>

<script setup>
const props = defineProps({
  ctx: {
    type: Object,
    required: true,
    // Expected structure:
    // {
    //   ctx_id: string,
    //   msc_prompt: string,
    //   input: {
    //     msc_dict: [{from_user: bool, text: string, ts_ms: number}],
    //     strategy: string,
    //     order_datetime: string
    //   },
    //   note: string,
    //   tags: string[],
    //   meta: {source: string, created_at: string}
    // }
  }
})

const formatTimestamp = (ts_ms) => {
  if (!ts_ms) return ''
  const date = new Date(ts_ms)
  return date.toLocaleString('zh-CN', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit'
  })
}
</script>

<style scoped>
.ctx-display {
  margin-bottom: 20px;
}

.ctx-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.ctx-title {
  font-size: 16px;
  font-weight: bold;
}

.msc-prompt-section,
.conversation-section,
.metadata-section,
.tags-section,
.note-section {
  margin-top: 15px;
}

.msc-prompt-section h4,
.conversation-section h4,
.note-section h4 {
  margin: 0 0 10px 0;
  font-size: 14px;
  color: #606266;
}

.msc-prompt {
  padding: 12px;
  background: #f5f7fa;
  border-left: 3px solid #409eff;
  border-radius: 4px;
  white-space: pre-wrap;
  word-break: break-word;
  font-size: 13px;
  line-height: 1.6;
}

.messages {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.message-bubble {
  padding: 10px 14px;
  border-radius: 8px;
  max-width: 85%;
}

.user-message {
  align-self: flex-end;
  background: #409eff;
  color: white;
}

.assistant-message {
  align-self: flex-start;
  background: #f0f0f0;
  color: #303133;
}

.message-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 6px;
  font-size: 12px;
}

.user-message .message-header {
  color: rgba(255, 255, 255, 0.9);
}

.assistant-message .message-header {
  color: #909399;
}

.message-role {
  font-weight: bold;
}

.message-time {
  font-size: 11px;
  opacity: 0.8;
}

.message-content {
  white-space: pre-wrap;
  word-break: break-word;
  line-height: 1.5;
  font-size: 14px;
}

.note-content {
  padding: 10px;
  background: #fef0f0;
  border-left: 3px solid #f56c6c;
  border-radius: 4px;
  font-size: 13px;
  line-height: 1.6;
}

.metadata-section {
  margin-top: 15px;
}

.tags-section {
  margin-top: 12px;
}
</style>
