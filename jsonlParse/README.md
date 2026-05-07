# JSONL数据分析系统

基于Vue 3 + FastAPI的JSONL数据分析和可视化平台。

## 功能特性

- JSONL文件上传和解析
- 数据表格展示和筛选
- 多维度数据统计
- 字段分布可视化(饼图)
- Badcase趋势分析(折线图)
- 高级筛选(多条件AND/OR组合)
- 订单级/上下文级统计切换

## 技术栈

**前端**:
- Vue 3 (Composition API)
- Element Plus UI
- ECharts
- Axios
- Vite

**后端**:
- FastAPI
- Python 3.11
- Uvicorn

## 协作方式

### 方式一: Git版本控制(推荐)

适用于代码协作和版本管理。

**同事获取代码**:
```bash
# 如果使用GitHub/GitLab等平台
git clone <仓库地址>
cd jsonlParse

# 安装依赖
cd backend && pip install -r requirements.txt
cd ../frontend && npm install
```

**同事提交代码**:
```bash
git pull                    # 获取最新代码
git add .                   # 添加修改
git commit -m "描述修改内容"
git push                    # 推送到远程仓库
```

### 方式二: 局域网访问(简单快速)

适用于同事只需使用系统,不需要修改代码。

**当前服务已运行**:
- 后端: http://<你的IP>:8888
- 前端: http://<你的IP>:3006

**同事访问步骤**:
1. 确保在同一局域网内
2. 浏览器打开: http://<你的IP>:3006
3. 直接使用系统功能

**查看本机IP**:
```bash
# Linux/Mac
ifconfig | grep "inet " | grep -v 127.0.0.1

# Windows
ipconfig | findstr "IPv4"
```

### 方式三: Docker部署(最佳实践)

适用于快速部署和环境隔离。

**使用Docker Compose部署**:
```bash
cd /data/wangjiahao/jsonlParse

# 构建并启动服务
docker-compose up -d

# 查看日志
docker-compose logs -f

# 停止服务
docker-compose down

# 重启服务
docker-compose restart
```

**访问地址**:
- 前端: http://localhost:3006
- 后端API: http://localhost:8888

**同事部署**:
```bash
# 1. 获取代码
git clone <仓库地址>
cd jsonlParse

# 2. 一键启动
docker-compose up -d

# 3. 浏览器访问
# http://localhost:3006
```

## 本地开发

### 启动后端

```bash
cd backend
pip install -r requirements.txt
python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8888
```

后端运行在: http://localhost:8888

### 启动前端

```bash
cd frontend
npm install
npm run dev
```

前端运行在: http://localhost:5173 (Vite默认) 或配置的端口

## 项目结构

```
jsonlParse/
├── backend/               # FastAPI后端
│   ├── app/
│   │   ├── main.py       # 应用入口
│   │   ├── routers/      # API路由
│   │   └── utils/        # 工具函数
│   ├── data/             # 数据存储
│   ├── uploads/          # 上传文件
│   ├── Dockerfile        # 后端Docker配置
│   └── requirements.txt  # Python依赖
├── frontend/             # Vue 3前端
│   ├── src/
│   │   ├── views/        # 页面组件
│   │   ├── components/   # 公共组件
│   │   └── api/          # API客户端
│   ├── Dockerfile        # 前端Docker配置
│   ├── nginx.conf        # Nginx配置
│   └── package.json      # Node依赖
├── docker-compose.yml    # Docker编排配置
└── README.md             # 本文档
```

## 常见问题

### 端口被占用
```bash
# 查看端口占用
lsof -i :8888  # 后端
lsof -i :3006  # 前端

# 杀掉进程
kill -9 <PID>
```

### Docker容器无法启动
```bash
# 查看详细日志
docker-compose logs backend
docker-compose logs frontend

# 重新构建
docker-compose build --no-cache
docker-compose up -d
```

### 前端无法连接后端API
- 检查nginx.conf中的proxy_pass配置
- 确保后端服务正常运行: `curl http://localhost:8888/health`
- 查看浏览器Network面板的请求详情

## 数据文件说明

- `backend/data/records.json`: 解析后的JSONL记录
- `backend/uploads/*.jsonl`: 原始上传文件
- `.gitignore`已配置忽略数据文件,不会提交到Git

## 开发建议

1. **代码协作**: 使用Git分支管理,避免直接在主分支修改
2. **环境隔离**: 推荐使用虚拟环境(venv)或Docker
3. **数据备份**: 定期备份data和uploads目录
4. **日志查看**: 出现问题先查看日志文件

## 许可证

MIT License
