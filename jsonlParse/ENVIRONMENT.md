# 环境配置说明

本项目支持 dev 和 prod 两套环境配置。

## 端口配置

### Development 环境
- 前端：`http://localhost:3000`
- 后端：`http://localhost:8800`
- 后端 API 文档：`http://localhost:8800/docs`

### Production 环境
- 前端：`http://localhost:3001`
- 后端：`http://localhost:8801`
- 后端 API 文档：`http://localhost:8801/docs`

## 快速启动

### 开发环境 (Development)

```bash
# 启动开发环境
./start-dev.sh

# 停止开发环境
./stop-dev.sh
```

### 生产环境 (Production)

生产环境使用 PM2 进行进程管理，需要先安装 PM2：

```bash
# 安装 PM2（如果未安装）
npm install -g pm2

# 启动生产环境
./start-prod.sh

# 停止生产环境
./stop-prod.sh
```

## PM2 管理命令

```bash
# 查看所有进程状态
pm2 list

# 查看所有日志
pm2 logs

# 查看前端日志
pm2 logs frontend-prod

# 查看后端日志
pm2 logs backend-prod

# 重启所有服务
pm2 restart all

# 重启特定服务
pm2 restart frontend-prod
pm2 restart backend-prod

# 停止所有服务
pm2 stop all

# 删除所有服务
pm2 delete all
```

## 配置文件说明

### 后端配置

- `backend/.env.dev` - 开发环境配置
- `backend/.env.prod` - 生产环境配置
- `backend/.env.example` - 配置模板

### 前端配置

- `frontend/.env.dev` - 开发环境配置
- `frontend/.env.prod` - 生产环境配置
- `frontend/.env.example` - 配置模板
- `frontend/vite.config.dev.js` - 开发环境 Vite 配置
- `frontend/vite.config.js` - 生产环境 Vite 配置

### PM2 配置

- `ecosystem.config.js` - PM2 进程管理配置

## 手动启动

### 开发环境

```bash
# 启动后端
cd backend
cp .env.dev .env
python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8800 --reload

# 启动前端（新终端）
cd frontend
npm run dev
```

### 生产环境

```bash
# 启动后端
cd backend
cp .env.prod .env
python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8801

# 启动前端（新终端）
cd frontend
npm run prod
```

## 构建生产版本

```bash
# 构建开发版本
cd frontend
npm run build:dev

# 构建生产版本
cd frontend
npm run build:prod
```

## 注意事项

1. 确保端口 3000, 3001, 8800, 8801 未被占用
2. 生产环境建议使用 PM2 管理进程，实现自动重启和日志管理
3. 修改环境配置后需要重启对应的服务
4. `.env` 文件不应提交到版本控制系统中

## 环境差异对比

### 主要差异

| 配置项 | 开发环境 (Dev) | 生产环境 (Prod) |
|--------|---------------|----------------|
| **前端端口** | 3000 | 3001 |
| **后端端口** | 8800 | 8801 |
| **进程管理** | 后台进程 | PM2守护进程 |
| **热重载** | ✅ 支持 | ❌ 不支持 |
| **SQL日志** | 显示 (ECHO_SQL=True) | 隐藏 (ECHO_SQL=False) |
| **自动重启** | ❌ 需手动 | ✅ PM2自动 |
| **日志管理** | 终端输出 | PM2日志系统 |
| **Python环境** | jsonl_parse_env | jsonl_parse_env |
| **数据库** | advisor_db @ 3307 | advisor_db @ 3307 |

### 配置文件对比

#### 后端环境变量差异
```bash
# .env.dev
ENV=dev
PORT=8800
ECHO_SQL=True    # 开发环境显示SQL便于调试

# .env.prod
ENV=prod
PORT=8801
ECHO_SQL=False   # 生产环境隐藏SQL提升性能
```

#### 前端Vite配置差异
```javascript
// vite.config.dev.js
server: {
  port: 3000,
  proxy: {
    '/api': { target: 'http://localhost:8800' }
  }
}

// vite.config.js (生产)
server: {
  port: 3001,
  proxy: {
    '/api': { target: 'http://localhost:8801' }
  }
}
```

## 如何确保环境一致性

### 1. 代码层面一致性 ✅

**已保证措施：**
- ✅ 两个环境运行相同的代码库
- ✅ 共用同一个Python虚拟环境 (`jsonl_parse_env`)
- ✅ 共用同一个数据库实例 (`advisor_db @ localhost:3307`)
- ✅ 前端和后端依赖版本完全一致
- ✅ 业务逻辑代码无任何差异

**结论：** 两个环境的功能完全一致，仅运行方式和端口不同。

### 2. 测试与部署流程

推荐的开发部署流程：

```bash
# 步骤1: 开发环境开发和测试
./start-dev.sh
# 访问 http://localhost:3000 进行开发和测试

# 步骤2: 功能测试通过后，验证生产环境
./start-prod.sh
# 访问 http://localhost:3001 确认功能正常

# 步骤3: 检查生产环境状态
pm2 list         # 确认进程正常运行
pm2 logs         # 检查是否有错误日志
```

### 3. 环境切换检查清单

部署到生产环境前的检查项：

- [ ] 开发环境功能测试通过
- [ ] 数据库迁移已执行（如需要）
- [ ] 环境变量配置正确（.env.prod）
- [ ] Python虚拟环境依赖完整
- [ ] 前端npm依赖已安装
- [ ] PM2进程运行正常
- [ ] 生产环境端口未被占用（3001, 8801）
- [ ] 生产环境功能验证通过

### 4. 常见问题排查

| 问题 | 开发环境 | 生产环境 |
|------|---------|---------|
| **端口被占用** | `./stop-dev.sh` 然后 `./start-dev.sh` | `./stop-prod.sh` 然后 `./start-prod.sh` |
| **代码更改未生效** | 热重载自动生效 | `pm2 restart all` |
| **进程崩溃** | 手动重启 `./start-dev.sh` | PM2自动重启，或手动 `pm2 restart all` |
| **查看日志** | 终端直接输出 | `pm2 logs` 或 `pm2 logs [app-name]` |
| **Python模块缺失** | 确认使用虚拟环境Python路径 | 检查 `ecosystem.config.js` 中的解释器路径 |

### 5. 数据库一致性说明

**当前配置：**
- 开发和生产环境共用同一个数据库：`advisor_db @ localhost:3307`
- 优点：数据一致，无需同步
- 风险：开发环境的测试操作可能影响生产数据

**风险提示：** ⚠️
如果需要避免开发环境影响生产数据，建议：
1. 创建独立的开发数据库（如 `advisor_db_dev`）
2. 定期从生产数据库导出数据到开发数据库
3. 在 `.env.dev` 中配置不同的 `DB_NAME`

### 6. 快速验证命令

验证两个环境是否都正常运行：

```bash
# 检查前端服务
curl -I http://localhost:3000  # 开发环境应返回 200
curl -I http://localhost:3001  # 生产环境应返回 200

# 检查后端API
curl -I http://localhost:8800/docs  # 开发环境API文档
curl -I http://localhost:8801/docs  # 生产环境API文档

# 检查端口占用
lsof -i :3000  # 开发前端
lsof -i :3001  # 生产前端
lsof -i :8800  # 开发后端
lsof -i :8801  # 生产后端

# 检查PM2进程
pm2 list       # 查看生产环境进程状态
```

### 7. 最佳实践建议

1. **始终在开发环境先测试**
   - 利用热重载快速开发
   - 使用 `ECHO_SQL=True` 调试数据库查询

2. **部署前在生产环境验证**
   - 确保生产环境配置正确
   - 验证PM2进程稳定运行

3. **保持依赖同步**
   ```bash
   # Python依赖
   pip freeze > requirements.txt

   # Node.js依赖在package.json中已锁定
   ```

4. **定期检查日志**
   ```bash
   # 开发环境：观察终端输出
   # 生产环境：定期检查PM2日志
   pm2 logs --lines 100
   ```

5. **环境配置版本控制**
   - ✅ 已提交：`.env.example`（配置模板）
   - ❌ 已忽略：`.env`, `.env.dev`, `.env.prod`（包含敏感信息）

## 总结

### 环境一致性结论

✅ **功能完全一致**
- 业务逻辑相同
- 数据库相同
- API接口相同
- 前端页面相同

🔧 **仅配置不同**
- 运行端口不同（避免冲突）
- 进程管理方式不同（开发便利 vs 生产稳定）
- 日志详细程度不同（开发调试 vs 生产性能）

因此，**只要代码在开发环境测试通过，生产环境的功能必然一致**。
