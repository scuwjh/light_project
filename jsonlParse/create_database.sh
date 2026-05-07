#!/bin/bash

echo "创建JSONL分析系统数据库..."
echo ""
echo "请输入MySQL root密码（或按Ctrl+C取消）:"

# 创建数据库
mysql -u root -p <<EOF
CREATE DATABASE IF NOT EXISTS jsonl_analysis CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
SHOW DATABASES LIKE 'jsonl_analysis';
EOF

if [ $? -eq 0 ]; then
    echo ""
    echo "✅ 数据库创建成功！"
    echo ""
    echo "现在启动后端服务..."
    cd /data/wangjiahao/jsonlParse/backend
    python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8888 > /data/wangjiahao/jsonlParse/backend.log 2>&1 &
    echo "后端服务已启动 (PID: $!)"

    sleep 3

    # 检查服务是否成功启动
    if netstat -tlnp 2>/dev/null | grep -q 8888; then
        echo "✅ 后端服务启动成功！"
        echo ""
        echo "访问地址:"
        echo "  - 前端: http://192.168.12.228:3000"
        echo "  - 后端: http://192.168.12.228:8888"
        echo "  - API文档: http://192.168.12.228:8888/docs"
    else
        echo "❌ 后端服务启动失败，请查看日志:"
        echo "  tail -50 /data/wangjiahao/jsonlParse/backend.log"
    fi
else
    echo "❌ 数据库创建失败"
    echo "请检查MySQL是否运行，以及密码是否正确"
fi
