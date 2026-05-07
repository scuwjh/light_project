#!/bin/bash

# OSS桶路径
OSS_PATH="oss://shiluan_tmp/"

# 下载所有文件的函数
download_all_files() {
    echo "开始从 $OSS_PATH 下载所有文件..."
    
    # 列出所有文件并提取文件路径
    files=$(oss ls $OSS_PATH | grep "oss://" | awk '{print $1}')
    
    # 检查是否有文件
    if [ -z "$files" ]; then
        echo "没有找到文件可下载"
        return
    fi
    
    # 下载每个文件
    for file in $files; do
        echo "正在下载: $file"
        oss cp $file .
        if [ $? -eq 0 ]; then
            echo "✅ 成功下载: $file"
        else
            echo "❌ 下载失败: $file"
        fi
    done
    
    echo "所有文件下载完成！"
}

# 删除所有文件的函数
delete_all_files() {
    echo "准备从 $OSS_PATH 删除所有文件..."
    
    # 列出所有文件并提取文件路径
    files=$(oss ls $OSS_PATH | grep "oss://" | awk '{print $1}')
    
    # 检查是否有文件
    if [ -z "$files" ]; then
        echo "没有找到文件可删除"
        return
    fi
    
    # 列出将要删除的所有文件
    echo "以下文件将被删除:"
    for file in $files; do
        echo "- $file"
    done
    
    # 确认删除
    read -p "确定要删除这些文件吗？(y/n): " confirm
    if [ "$confirm" != "y" ]; then
        echo "操作已取消"
        return
    fi
    
    # 删除每个文件
    for file in $files; do
        echo "正在删除: $file"
        oss rm $file
        if [ $? -eq 0 ]; then
            echo "✅ 成功删除: $file"
        else
            echo "❌ 删除失败: $file"
        fi
    done
    
    echo "所有文件删除完成！"
}

# 主菜单
show_menu() {
    echo "======================================="
    echo "         OSS文件管理工具"
    echo "======================================="
    echo "1. 从OSS中下载所有文件"
    echo "2. 从OSS中删除所有文件"
    echo "3. 退出"
    echo "======================================="
    read -p "请选择功能 (1-3): " choice
    
    case $choice in
        1)
            download_all_files
            ;;
        2)
            delete_all_files
            ;;
        3)
            echo "感谢使用，再见！"
            exit 0
            ;;
        *)
            echo "无效的选择，请重新输入"
            ;;
    esac
}

# 主程序
echo "欢迎使用OSS文件管理工具"
while true; do
    show_menu
    echo ""
done 