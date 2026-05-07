# 外网访问配置指南

## 问题：无法从外部访问服务器上的前端应用

如果你在本地浏览器无法访问 `http://192.168.12.228:3000`，请按以下步骤排查和修复：

## 已修复的配置

### 1. Vite服务器配置
已在 `frontend/vite.config.js` 中添加 `host: '0.0.0.0'`，允许外部访问。

### 2. API请求配置
已修改为使用相对路径，通过Vite代理访问后端API。

## 需要检查的事项

### 1. 检查服务是否正在运行

```bash
# 检查后端服务
netstat -tlnp | grep 8000
# 或
lsof -i :8000

# 检查前端服务
netstat -tlnp | grep 3000
# 或
lsof -i :3000
```

### 2. 检查防火墙设置

#### Ubuntu/Debian (使用ufw)
```bash
# 检查防火墙状态
sudo ufw status

# 允许3000和8000端口
sudo ufw allow 3000
sudo ufw allow 8000

# 重新加载防火墙
sudo ufw reload
```

#### CentOS/RHEL (使用firewalld)
```bash
# 检查防火墙状态
sudo firewall-cmd --state

# 允许3000和8000端口
sudo firewall-cmd --zone=public --add-port=3000/tcp --permanent
sudo firewall-cmd --zone=public --add-port=8000/tcp --permanent

# 重新加载防火墙
sudo firewall-cmd --reload

# 查看开放的端口
sudo firewall-cmd --list-ports
```

#### 使用iptables
```bash
# 允许3000和8000端口
sudo iptables -A INPUT -p tcp --dport 3000 -j ACCEPT
sudo iptables -A INPUT -p tcp --dport 8000 -j ACCEPT

# 保存规则
sudo iptables-save | sudo tee /etc/iptables/rules.v4
```

### 3. 重启前端服务

修改配置后，需要重启前端服务：

```bash
# 停止当前运行的前端服务 (Ctrl+C)
# 然后重新启动
cd /data/wangjiahao/jsonlParse/frontend
npm run dev
```

### 4. 验证访问

```bash
# 在服务器上测试本地访问
curl http://localhost:3000

# 在服务器上测试网络接口访问
curl http://192.168.12.228:3000

# 在本地电脑上测试（PowerShell/CMD）
curl http://192.168.12.228:3000
# 或直接在浏览器访问
```

### 5. 检查网络连通性

```bash
# 在本地电脑上ping服务器
ping 192.168.12.228

# 检查端口是否可达（在本地电脑上执行）
telnet 192.168.12.228 3000
# 或使用
nc -zv 192.168.12.228 3000
```

## 启动服务的完整步骤

```bash
# 1. 启动后端（在一个终端）
cd /data/wangjiahao/jsonlParse/backend
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# 2. 启动前端（在另一个终端）
cd /data/wangjiahao/jsonlParse/frontend
npm run dev

# 3. 访问应用
# 浏览器打开: http://192.168.12.228:3000
```

## 常见问题

### 问题1：服务启动但无法访问
- 检查防火墙配置
- 确认服务监听在 0.0.0.0 而不是 127.0.0.1

### 问题2：前端可以访问但API请求失败
- 检查后端服务是否运行
- 检查8000端口是否开放
- 检查CORS配置（已在代码中配置）

### 问题3：上传文件失败
- 确保后端 `uploads` 目录有写权限
- 检查文件大小不超过100MB

## 生产环境部署建议

如果要部署到生产环境，建议：

1. 使用Nginx反向代理
2. 使用PM2管理Node.js进程
3. 使用Supervisor或Systemd管理Python进程
4. 配置HTTPS证书

详细的生产环境部署指南请参考 `DEPLOYMENT.md`
