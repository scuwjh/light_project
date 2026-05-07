# 任务列表 04 - 聊天区域组件

## Task 4.1 ✅
**描述**: 创建 src/components/ChatArea/MessageBubble.tsx，实现消息气泡组件
**文件**: src/components/ChatArea/MessageBubble.tsx
**内容**: 参考 plan.md 6.5 节完整代码
**验收标准**: 文件创建成功，导出 MessageBubble 组件，支持文本、图片、视频、音频消息类型

---

## Task 4.2 ✅
**描述**: 创建 src/components/ChatArea/index.tsx，实现聊天区域主组件
**文件**: src/components/ChatArea/index.tsx
**内容**: 参考 plan.md 6.4 节完整代码
**验收标准**: 文件创建成功，导出 ChatArea 组件，包含消息列表、自动滚动、消息上限提示

---

## Task 4.3 ✅
**描述**: 创建 src/components/InputArea/index.module.css
**文件**: src/components/InputArea/index.module.css
**内容**: 参考 plan.md 7.4 节完整代码
**验收标准**: 文件创建成功，包含输入区域所有样式类

---

## Task 4.4 ✅
**描述**: 创建 src/components/InputArea/MentionPopover.module.css
**文件**: src/components/InputArea/MentionPopover.module.css
**内容**: 参考 plan.md 7.5 节完整代码
**验收标准**: 文件创建成功，包含 @ 提及弹出层样式

---

## Task 4.5 ✅
**描述**: 创建 src/components/InputArea/MentionPopover.tsx，实现 @ 提及弹出层组件
**文件**: src/components/InputArea/MentionPopover.tsx
**内容**: 参考 plan.md 6.7 节完整代码
**验收标准**: 文件创建成功，导出 MentionPopover 组件

---

## Task 4.6 ✅
**描述**: 创建 src/components/InputArea/index.tsx，实现输入区域组件
**文件**: src/components/InputArea/index.tsx
**内容**: 参考 plan.md 6.6 节完整代码
**验收标准**: 文件创建成功，导出 InputArea 组件，包含文本输入、@ 提及、发送、停止生成功能

---

## Task 4.7 ✅
**描述**: 创建 src/components/RelicDetailModal/index.module.css
**文件**: src/components/RelicDetailModal/index.module.css
**内容**:
```css
.loading {
  display: flex;
  justify-content: center;
  align-items: center;
  min-height: 200px;
}

.content {
  padding: 0;
}

.header {
  display: flex;
  gap: 16px;
  margin-bottom: 24px;
}

.avatar {
  width: 80px;
  height: 80px;
  border-radius: 8px;
  object-fit: cover;
}

.info {
  flex: 1;
}

.name {
  margin: 0 0 8px 0;
  font-size: 18px;
}

.meta {
  margin: 0;
  color: #666;
  font-size: 14px;
}

.meta span {
  display: block;
  margin-bottom: 4px;
}

.description {
  margin-bottom: 24px;
}

.description h4 {
  margin: 0 0 8px 0;
  font-size: 14px;
  color: #333;
}

.description p {
  margin: 0;
  color: #666;
  line-height: 1.6;
}

.gallery h4 {
  margin: 0 0 12px 0;
  font-size: 14px;
  color: #333;
}
```
**验收标准**: 文件创建成功，包含文物详情弹窗所有样式类

---

## Task 4.8 ✅
**描述**: 创建 src/components/RelicDetailModal/index.tsx，实现文物详情弹窗组件
**文件**: src/components/RelicDetailModal/index.tsx
**内容**: 参考 plan.md 6.8 节完整代码
**验收标准**: 文件创建成功，导出 RelicDetailModal 组件，监听 show-relic-detail 事件

---

## Task 4.9 ✅
**描述**: 创建 src/components/InviteRelicModal/index.module.css
**文件**: src/components/InviteRelicModal/index.module.css
**内容**:
```css
.content {
  display: flex;
  align-items: center;
  gap: 16px;
}

.info h4 {
  margin: 0 0 8px 0;
  font-size: 16px;
}

.reason {
  margin: 0;
  color: #666;
  font-size: 14px;
}
```
**验收标准**: 文件创建成功，包含邀请文物弹窗样式

---

## Task 4.10 ✅
**描述**: 创建 src/components/InviteRelicModal/index.tsx，实现邀请文物弹窗组件
**文件**: src/components/InviteRelicModal/index.tsx
**内容**: 参考 plan.md 6.9 节完整代码
**验收标准**: 文件创建成功，导出 InviteRelicModal 组件，监听 relic-invite 事件
