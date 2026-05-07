# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

React + TypeScript + Vite 前端项目，用于订单查询和分析。重构自 Streamlit 实现，通过 API 调用后端服务获取订单数据。

## Development Commands

```bash
npm run dev          # 启动开发服务器
npm run build        # 编译并构建生产版本
npm run preview      # 预览生产构建
```

## Architecture

### Core Structure
- `src/pages/` - 页面组件
- `src/components/` - 可复用组件
- `src/api/` - API 调用层
- `src/utils/` - 工具函数
- `src/types/` - TypeScript 类型定义

### Key Components
- **OrderFilterPage**: 主页面，协调筛选面板、订单列表和详情
- **FilterPanel**: 筛选条件输入面板（筛选项、时间范围、关键词搜索）
- **OrderList**: 订单选择列表，支持导航按钮（上一个/下一个/随机）
- **OrderDetail**: 订单详情展示（消息列表、属性、指标）

### API Integration
后端 API 部署在 `http://shiluan.space:18008/`，通过 `src/api/order.ts` 中的函数调用：
- `checkHealthy()` - 健康检查
- `getConditions()` - 获取筛选条件和订单列表
- `getOrderMessages()` - 获取订单消息
- `getOrderAttrs()` - 获取订单属性
- `getOrderSummary()` - 获取摘要信息

### Design System
采用 **Flat Design** 风格（见 `web_design_role.md`）：
- 无阴影、无渐变、纯平面设计
- 通过颜色、大小、typography 建立层级
- 使用 `BauhausUI.tsx` 中的共享组件（FlatCard, FlatInput, FlatSelect, FlatButton）
- 主色调：Primary (#3B82F6 Blue), Secondary (#10B981 Emerald), Accent (#F59E0B Amber)

## Code Conventions

- 使用 `lucide-react` 图标库
- 组件使用 `React.FC` 类型定义
- 样式优先使用 TailwindCSS 类
- 事件处理注意闭包问题，可使用 `useRef` 存储最新值
