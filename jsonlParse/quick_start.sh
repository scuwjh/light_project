#!/bin/bash

# JSONL Analysis System - 快速启动指南

echo "=========================================="
echo "  JSONL数据分析系统 - 快速启动"
echo "=========================================="
echo ""

# 1. 安装后端依赖
echo "步骤 1/4: 安装后端依赖..."
cd /data/wangjiahao/jsonlParse/backend
pip install -r requirements.txt

if [ $? -ne 0 ]; then
    echo "❌ 后端依赖安装失败，请检查pip是否正常工作"
    exit 1
fi

echo "✅ 后端依赖安装完成"
echo ""

# 2. 配置数据库
echo "步骤 2/4: 配置数据库..."
echo "请确保MySQL数据库已创建："
echo "  CREATE DATABASE jsonl_analysis CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
echo ""
echo "数据库配置文件位置: backend/app/core/config.py (第10行)"
echo "当前配置: DATABASE_URL = mysql+pymysql://root:123456@localhost:3306/jsonl_analysis"
echo ""
read -p "数据库是否已配置？(y/n) " -n 1 -r
echo ""
if [[ ! $REPLY =~ ^[Yy]$ ]]; then
    echo "请先配置数据库后再运行此脚本"
    exit 1
fi

# 3. 开放防火墙端口
echo ""
echo "步骤 3/4: 开放防火墙端口..."
echo "正在尝试开放端口 3000 和 8888..."

# 检测防火墙类型并开放端口
if command -v firewall-cmd &> /dev/null; then
    echo "检测到 firewalld，正在配置..."
    sudo firewall-cmd --zone=public --add-port=3000/tcp --permanent
    sudo firewall-cmd --zone=public --add-port=8888/tcp --permanent
    sudo firewall-cmd --reload
    echo "✅ firewalld 端口已开放"
elif command -v ufw &> /dev/null; then
    echo "检测到 ufw，正在配置..."
    sudo ufw allow 3000
    sudo ufw allow 8888
    echo "✅ ufw 端口已开放"
else
    echo "⚠️  未检测到防火墙管理工具，请手动开放端口 3000 和 8888"
fi

echo ""

# 4. 启动服务
echo "步骤 4/4: 启动服务..."
echo ""
echo "即将启动后端服务（端口 8888）和前端服务（端口 3000）"
echo ""

cd /data/wangjiahao/jsonlParse

# 启动后端
echo "启动后端服务..."
cd backend
nohup python -m uvicorn app.main:app --host 0.0.0.0 --port 8888 > ../backend.log 2>&1 &
BACKEND_PID=$!
echo "✅ 后端服务已启动 (PID: $BACKEND_PID)"
echo "   日志文件: /data/wangjiahao/jsonlParse/backend.log"

# 等待后端启动
sleep 3

# 启动前端
echo ""
echo "启动前端服务..."
cd ../frontend
nohup npm run dev > ../frontend.log 2>&1 &
FRONTEND_PID=$!
echo "✅ 前端服务已启动 (PID: $FRONTEND_PID)"
echo "   日志文件: /data/wangjiahao/jsonlParse/frontend.log"

echo ""
echo "=========================================="
echo "  🎉 服务启动成功！"
echo "=========================================="
echo ""
echo "📍 访问地址："
echo "   前端页面: http://192.168.12.228:3000"
echo "   后端API:  http://192.168.12.228:8888"
echo "   API文档:  http://192.168.12.228:8888/docs"
echo ""
echo "📝 日志文件："
echo "   后端日志: /data/wangjiahao/jsonlParse/backend.log"
echo "   前端日志: /data/wangjiahao/jsonlParse/frontend.log"
echo ""
echo "🛑 停止服务："
echo "   kill $BACKEND_PID $FRONTEND_PID"
echo "   或运行: pkill -f 'uvicorn app.main:app'"
echo "          pkill -f 'vite'"
echo ""
echo "=========================================="
