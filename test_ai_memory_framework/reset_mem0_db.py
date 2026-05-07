#!/usr/bin/env python3
"""重置 Mem0 PostgreSQL 数据库"""

import psycopg2

# 连接参数
conn_params = {
    "host": "localhost",
    "port": 8432,
    "database": "postgres",
    "user": "postgres",
    "password": "postgres"
}

try:
    # 连接数据库
    conn = psycopg2.connect(**conn_params)
    conn.autocommit = True
    cursor = conn.cursor()

    # 删除 memories 表
    cursor.execute("DROP TABLE IF EXISTS memories CASCADE;")
    print("✓ 已删除 memories 表")

    # 关闭连接
    cursor.close()
    conn.close()

    print("✓ 数据库重置完成")

except Exception as e:
    print(f"✗ 错误: {e}")
