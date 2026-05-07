# 任务列表 05 - 推荐文物组件与全局样式

## Task 5.1 ✅
**描述**: 创建 src/components/RecommendRelics/index.module.css
**文件**: src/components/RecommendRelics/index.module.css
**内容**:
```css
.container {
  margin-top: 24px;
}

.title {
  margin: 0 0 16px 0;
  font-size: 14px;
  color: #333;
  text-align: center;
}

.grid {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  justify-content: center;
}

.card {
  width: 100px;
  text-align: center;
  padding: 12px !important;
}

.card :global(.ant-card-body) {
  padding: 0 !important;
}

.avatar {
  width: 60px;
  height: 60px;
  border-radius: 8px;
  object-fit: cover;
  margin-bottom: 8px;
}

.name {
  font-size: 12px;
  color: #333;
  display: block;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
```
**验收标准**: 文件创建成功，包含推荐文物组件所有样式类

---

## Task 5.2 ✅
**描述**: 创建 src/components/RecommendRelics/index.tsx，实现推荐文物组件
**文件**: src/components/RecommendRelics/index.tsx
**内容**: 参考 plan.md 6.10 节完整代码
**验收标准**: 文件创建成功，导出 RecommendRelics 组件，点击可创建新对话

---

## Task 5.3 ✅
**描述**: 修改 src/index.css，添加全局样式重置
**文件**: src/index.css
**内容**:
```css
* {
  margin: 0;
  padding: 0;
  box-sizing: border-box;
}

html, body, #root {
  height: 100%;
  width: 100%;
}

body {
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
}
```
**验收标准**: 文件包含全局样式重置

---

## Task 5.4 ✅
**描述**: 修改 src/main.tsx，确保正确引入样式和渲染 App
**文件**: src/main.tsx
**内容**:
```typescript
import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './App';
import './index.css';

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
```
**验收标准**: main.tsx 正确引入 index.css 和 App 组件

---

## Task 5.5 ✅
**描述**: 创建 .env 文件，配置 API 基础地址
**文件**: .env
**内容**:
```
VITE_API_BASE_URL=/api
```
**验收标准**: .env 文件创建成功

---

## Task 5.6 ✅
**描述**: 创建 .env.example 文件作为环境变量模板
**文件**: .env.example
**内容**:
```
VITE_API_BASE_URL=/api
```
**验收标准**: .env.example 文件创建成功

---

## Task 5.7
**描述**: 运行 npm install 确保所有依赖安装完成
**命令**:
```bash
npm install
```
**验收标准**: 命令执行成功，无报错

---

## Task 5.8
**描述**: 运行 npm run dev 启动开发服务器，验证项目能正常启动
**命令**:
```bash
npm run dev
```
**验收标准**: 开发服务器启动成功，浏览器可访问页面

---

## Task 5.9
**描述**: 运行 npx tsc --noEmit 检查 TypeScript 类型错误
**命令**:
```bash
npx tsc --noEmit
```
**验收标准**: 无 TypeScript 类型错误

---

## Task 5.10
**描述**: 运行 npm run build 验证生产构建
**命令**:
```bash
npm run build
```
**验收标准**: 构建成功，dist 目录生成
