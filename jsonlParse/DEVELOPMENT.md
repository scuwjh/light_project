# 开发环境配置说明

## 双环境运行方案

为了在修改代码的同时保持系统可用,已配置双环境部署:

### 环境一: 稳定版(给同事使用)
- 后端: http://0.0.0.0:8888
- 前端: http://0.0.0.0:3000
- 用途: 稳定运行,供团队使用
- 数据: 使用 backend/data 和 backend/uploads

**启动命令**:
```bash
# 后端
cd /data/wangjiahao/jsonlParse/backend
python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8888 &

# 前端
cd /data/wangjiahao/jsonlParse/frontend
npm run dev  # 在vite.config.js中配置端口3000
```

### 环境二: 开发版(你自己使用)
- 后端: http://0.0.0.0:8889 (带热重载)
- 前端: http://0.0.0.0:3001
- 用途: 开发调试,修改代码
- 数据: 使用相同的data和uploads(注意冲突)

**启动命令**:
```bash
# 后端(--reload 自动重载)
cd /data/wangjiahao/jsonlParse/backend
python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8889 --reload > /tmp/backend_dev.log 2>&1 &

# 前端(使用开发配置)
cd /data/wangjiahao/jsonlParse/frontend
npx vite --config vite.config.dev.js > /tmp/frontend_dev_3001.log 2>&1 &
```

## 工作流程

### 日常开发:

1. **给同事使用的稳定版**
   - 让同事访问: http://<你的IP>:3000
   - 保持这套环境运行,不要动

2. **你自己开发**
   - 访问: http://localhost:3001
   - 修改代码会自动刷新
   - 测试功能完成后,再更新稳定版

### 更新稳定版:

```bash
# 1. 杀掉稳定版进程
pkill -f "uvicorn.*8888"
pkill -f "vite.*3006"

# 2. 重新启动稳定版
cd /data/wangjiahao/jsonlParse/backend
python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8888 &

cd /data/wangjiahao/jsonlParse/frontend
npm run dev &
```

## 数据隔离注意事项

两套环境共享同一份数据文件:
- `backend/data/records.json`
- `backend/uploads/*.jsonl`

如果需要完全隔离测试环境:

```bash
# 创建开发版专用数据目录
mkdir -p /data/wangjiahao/jsonlParse/backend/data_dev
mkdir -p /data/wangjiahao/jsonlParse/backend/uploads_dev

# 修改开发版backend环境变量(需要在代码中支持)
# 或者复制一份backend代码单独运行
```

## 查看日志

```bash
# 开发版后端日志
tail -f /tmp/backend_dev.log

# 开发版前端日志
tail -f /tmp/frontend_dev.log

# 稳定版日志(如果有重定向)
tail -f /data/wangjiahao/jsonlParse/backend.log
```

## 端口占用处理

```bash
# 查看端口占用
lsof -i :8888   # 稳定版后端
lsof -i :8889   # 开发版后端
lsof -i :3006   # 稳定版前端
lsof -i :5174   # 开发版前端

# 杀掉进程
kill -9 <PID>
```

## 优势

- **同事不受影响**: 稳定版持续运行
- **开发效率高**: 代码修改自动刷新(--reload)
- **环境独立**: 互不干扰
- **随时切换**: 开发完成后一键更新稳定版

## Git协作建议

```bash
# 创建开发分支
git checkout -b dev

# 开发完成后合并到主分支
git checkout main
git merge dev
git push

# 通知同事拉取最新代码
```
