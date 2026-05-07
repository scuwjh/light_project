# 任务列表 01 - 项目初始化与基础配置

## Task 1.1 ✅
**描述**: 使用 Vite 创建 React + TypeScript 项目
**命令**:
```bash
npm create vite@latest relic-chat -- --template react-ts
```
**验收标准**: 项目目录 relic-chat 创建成功，包含 package.json 和 vite.config.ts

---

## Task 1.2 ✅
**描述**: 安装核心依赖 zustand、antd、axios
**命令**:
```bash
cd relic-chat && npm install zustand antd axios
```
**验收标准**: package.json 的 dependencies 中包含 zustand、antd、axios

---

## Task 1.3 ✅
**描述**: 安装开发依赖 @types/node
**命令**:
```bash
npm install -D @types/node
```
**验收标准**: package.json 的 devDependencies 中包含 @types/node

---

## Task 1.4 ✅
**描述**: 修改 vite.config.ts，配置路径别名 @ 指向 src 目录
**文件**: vite.config.ts
**内容**:
```typescript
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import path from 'path';

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  server: {
    proxy: {
      '/api': {
        target: 'http://localhost:8080',
        changeOrigin: true,
      },
    },
  },
});
```
**验收标准**: vite.config.ts 包含 alias 配置和 proxy 配置

---

## Task 1.5 ✅
**描述**: 修改 tsconfig.json，添加路径别名映射
**文件**: tsconfig.json
**修改内容**: 在 compilerOptions 中添加:
```json
"baseUrl": ".",
"paths": {
  "@/*": ["src/*"]
}
```
**验收标准**: tsconfig.json 包含 baseUrl 和 paths 配置

---

## Task 1.6 ✅
**描述**: 创建 src/types 目录
**命令**:
```bash
mkdir -p src/types
```
**验收标准**: src/types 目录存在

---

## Task 1.7 ✅
**描述**: 创建 src/stores 目录
**命令**:
```bash
mkdir -p src/stores
```
**验收标准**: src/stores 目录存在

---

## Task 1.8 ✅
**描述**: 创建 src/services 目录
**命令**:
```bash
mkdir -p src/services
```
**验收标准**: src/services 目录存在

---

## Task 1.9 ✅
**描述**: 创建 src/hooks 目录
**命令**:
```bash
mkdir -p src/hooks
```
**验收标准**: src/hooks 目录存在

---

## Task 1.10 ✅
**描述**: 创建 src/components 目录及子目录结构
**命令**:
```bash
mkdir -p src/components/ConversationList
mkdir -p src/components/ChatArea
mkdir -p src/components/InputArea
mkdir -p src/components/RelicDetailModal
mkdir -p src/components/InviteRelicModal
mkdir -p src/components/RecommendRelics
```
**验收标准**: 所有组件目录创建成功
