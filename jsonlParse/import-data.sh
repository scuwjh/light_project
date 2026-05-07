#!/bin/bash

# 数据导入脚本
# 功能：从指定路径复制JSONL文件到uploads目录，并添加时间戳

# 源文件路径
SOURCE_FILE="/data/public/tmp_data/order_check_results.jsonl"

# 目标目录
TARGET_DIR="./backend/uploads"

# 获取当前日期时间（格式：YYYYMMDD_HHMM）
TIMESTAMP=$(date +"%Y%m%d_%H%M")

# 目标文件名：原文件名.日期_时分
TARGET_FILE="${TARGET_DIR}/order_check_results.jsonl.${TIMESTAMP}"

# 颜色输出
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo "========================================"
echo "数据导入脚本"
echo "========================================"
echo ""

# 检查源文件是否存在
if [ ! -f "$SOURCE_FILE" ]; then
    echo -e "${RED}错误: 源文件不存在${NC}"
    echo "文件路径: $SOURCE_FILE"
    exit 1
fi

# 检查目标目录是否存在，不存在则创建
if [ ! -d "$TARGET_DIR" ]; then
    echo -e "${YELLOW}目标目录不存在，正在创建...${NC}"
    mkdir -p "$TARGET_DIR"
    if [ $? -ne 0 ]; then
        echo -e "${RED}错误: 无法创建目标目录${NC}"
        exit 1
    fi
    echo -e "${GREEN}✓ 目标目录创建成功${NC}"
fi

# 获取源文件大小
FILE_SIZE=$(du -h "$SOURCE_FILE" | cut -f1)

# 显示导入信息
echo "源文件: $SOURCE_FILE"
echo "文件大小: $FILE_SIZE"
echo "目标文件: $TARGET_FILE"
echo ""

# 复制文件
echo "正在复制文件..."
cp "$SOURCE_FILE" "$TARGET_FILE"

# 检查复制是否成功
if [ $? -eq 0 ]; then
    echo -e "${GREEN}✓ 文件复制成功${NC}"
    echo ""
    echo "导入文件: $(basename $TARGET_FILE)"
    echo "文件路径: $TARGET_FILE"
    echo ""

    # 统计记录数（JSONL每行一条记录）
    RECORD_COUNT=$(wc -l < "$TARGET_FILE")
    echo "记录数: $RECORD_COUNT 条"
    echo ""

    echo -e "${GREEN}========================================"
    echo "导入完成！"
    echo "========================================${NC}"
    echo ""
    echo "下一步操作："
    echo "1. 刷新浏览器页面，系统会自动同步新文件"
    echo "2. 或手动触发同步："
    echo "   curl -X POST http://localhost:8800/api/records/sync-uploads"
    echo ""
else
    echo -e "${RED}✗ 文件复制失败${NC}"
    exit 1
fi
