# 系统更新说明

## 版本 v1.1.0 - 文件存储版本

### 更新日期
2025-12-11

### 重大更新

#### 1. 移除数据库依赖
- ✅ 不再需要MySQL数据库
- ✅ 使用文件系统存储数据（JSON格式）
- ✅ 零配置启动，开箱即用

#### 2. 文件格式支持
- ✅ 支持标准 `.jsonl` 文件
- ✅ 支持 `.jsonl.1211` 等扩展格式的JSONL文件
- ✅ 自动识别带时间戳或其他后缀的JSONL文件

#### 3. 数据存储方式
- 数据文件：`backend/data/records.json`
- 上传文件：`backend/uploads/`
- 所有数据以JSON格式存储，易于备份和迁移

### 功能特性（保持不变）
- ✅ JSONL文件上传和解析
- ✅ 数据表格展示（支持分页）
- ✅ 多维度数据筛选
- ✅ 列排序功能
- ✅ 数据统计分析
- ✅ 可视化图表展示（饼图、柱状图）
- ✅ 数据分组统计
- ✅ 响应式设计

### 快速启动

#### 无需数据库配置！

**1. 启动后端（8888端口）**
```bash
cd /data/wangjiahao/jsonlParse/backend
python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8888
```

**2. 启动前端（3000端口）**
```bash
cd /data/wangjiahao/jsonlParse/frontend
npm run dev
```

**3. 访问应用**
- 前端页面：http://192.168.12.228:3000
- 后端API：http://192.168.12.228:8888
- API文档：http://192.168.12.228:8888/docs

### 数据备份

数据备份非常简单，只需复制以下目录：

```bash
# 备份数据
cp -r backend/data /path/to/backup/
cp -r backend/uploads /path/to/backup/

# 恢复数据
cp -r /path/to/backup/data backend/
cp -r /path/to/backup/uploads backend/
```

### 技术栈

#### 前端（无变化）
- Vue 3
- Element Plus
- Echarts
- Pinia
- Vue Router
- Axios
- Vite

#### 后端（简化）
- Python 3.8+
- FastAPI
- Pydantic
- ~~SQLAlchemy~~ （已移除）
- ~~MySQL~~ （已移除）

### API接口（无变化）

所有API接口保持不变，前端无需修改：

- `POST /api/v1/records/upload` - 上传JSONL文件
- `GET /api/v1/records/records` - 获取记录列表
- `GET /api/v1/records/statistics` - 获取统计数据
- `GET /api/v1/records/uploads` - 获取上传文件列表
- `DELETE /api/v1/records/records` - 删除记录

### 性能说明

- 适用于中小规模数据（10万条以内）
- 文件I/O性能优秀
- 无数据库连接开销
- 启动速度快

### 注意事项

1. **并发写入**：当前版本不支持高并发写入，适合单用户或低并发场景
2. **数据规模**：建议单文件记录数不超过10万条
3. **数据备份**：定期备份 `backend/data/` 目录

### 升级指南

从数据库版本升级到文件存储版本：

1. **导出现有数据**（如果有）
   ```python
   # 可以写一个脚本从MySQL导出数据到JSON
   ```

2. **更新代码**
   ```bash
   git pull  # 或直接使用新代码
   ```

3. **无需配置**，直接启动即可

### 故障排查

#### 后端无法启动
```bash
# 查看日志
tail -50 /data/wangjiahao/jsonlParse/backend.log

# 检查端口占用
lsof -i:8888
```

#### 前端无法连接后端
```bash
# 测试后端API
curl http://localhost:8888/health

# 应返回: {"status":"healthy","storage":"file-based"}
```

#### 数据丢失
检查 `backend/data/records.json` 文件是否存在

### 联系方式

如有问题，请查看：
- README.md - 完整文档
- NETWORK_ACCESS.md - 网络访问配置
- backend/app/main.py - 后端入口文件

---

## 更新日志

### v1.1.0 (2025-12-11)
- 移除MySQL数据库依赖
- 改用JSON文件存储
- 支持.jsonl.1211等扩展格式
- 简化部署流程
- 提升启动速度

### v1.0.0 (2025-12-11)
- 初始版本
- MySQL + FastAPI + Vue3
- 完整的CRUD功能
- 数据可视化
