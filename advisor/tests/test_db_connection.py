import pymysql
from sqlalchemy import create_engine, text
import os
from dotenv import load_dotenv

load_dotenv()

def test_pymysql_direct():
    """直接使用 PyMySQL 测试"""
    try:
        connection = pymysql.connect(
            host='localhost',
            user='root',
            password='qzapl,',
            database='advisor_db'
        )
        cursor = connection.cursor()
        cursor.execute("SELECT COUNT(*) FROM users")
        result = cursor.fetchone()
        print(f"✅ PyMySQL 直接连接成功，用户表记录数: {result[0]}")
        connection.close()
        return True
    except Exception as e:
        print(f"❌ PyMySQL 直接连接失败: {e}")
        return False

def test_sqlalchemy_connection(database_url):
    """使用 SQLAlchemy 测试连接"""
    try:
        engine = create_engine(database_url)
        with engine.connect() as conn:
            result = conn.execute(text("SELECT COUNT(*) FROM users"))
            count = result.scalar()
            print(f"✅ SQLAlchemy 连接成功 ({database_url}): 用户表记录数 {count}")
            return True
    except Exception as e:
        print(f"❌ SQLAlchemy 连接失败 ({database_url}): {e}")
        return False

def test_app_config():
    """测试应用配置"""
    try:
        from app.database import engine, DATABASE_URL
        print(f"应用使用的数据库 URL: {DATABASE_URL}")
        with engine.connect() as conn:
            result = conn.execute(text("SELECT COUNT(*) FROM users"))
            count = result.scalar()
            print(f"✅ 应用数据库配置正常: 用户表记录数 {count}")
            return True
    except Exception as e:
        print(f"❌ 应用数据库配置失败: {e}")
        return False

if __name__ == "__main__":
    print("=== 数据库连接测试 ===")
    
    print("\n1. 测试 PyMySQL 直接连接:")
    test_pymysql_direct()
    
    print("\n2. 测试 SQLAlchemy 连接:")
    test_configs = [
        "mysql+pymysql://root:qzapl,@localhost:3306/advisor_db",
        "mysql+pymysql://root:qzapl,@127.0.0.1:3306/advisor_db",
    ]
    for config in test_configs:
        test_sqlalchemy_connection(config)
    
    print("\n3. 测试应用配置:")
    test_app_config()
