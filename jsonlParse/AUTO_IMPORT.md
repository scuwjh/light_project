# 自动导入功能说明

## 功能概述

系统现在支持自动检测和导入固定源文件的功能。每次刷新网页时，系统会自动检查 `/data/public/tmp_data/order_check_results.jsonl` 文件是否需要导入。

## 工作原理

### 1. 触发机制

**自动触发：**
- 打开系统页面（http://localhost:3000）
- 刷新浏览器（F5 或 Ctrl+R）
- 切换页面后返回

**触发流程：**
```
页面加载
  ↓
前端调用 recordAPI.syncUploads()
  ↓
后端执行 /api/v1/records/sync-uploads
  ↓
检查源文件并自动导入（如需要）
```

### 2. 智能检测机制

系统通过 **MD5 哈希值** 判断文件是否已导入：

```python
步骤1: 计算源文件的MD5哈希
步骤2: 在已导入文件中查找相同哈希
步骤3: 判断是否需要导入

如果哈希不存在 → 自动复制并导入
如果哈希已存在 → 跳过，避免重复导入
```

### 3. 文件命名规则

当需要导入时，系统会自动生成带时间戳的文件名：

```
格式: order_check_results.jsonl.YYYYMMDD_HHMM

示例:
- order_check_results.jsonl.20251222_1605
- order_check_results.jsonl.20251223_0930
- order_check_results.jsonl.20251223_1445
```

## 使用场景

### 场景1：首次导入新数据

```bash
# 1. 更新源文件
$ cp new_data.jsonl /data/public/tmp_data/order_check_results.jsonl

# 2. 刷新网页
# 浏览器中按 F5

# 3. 系统自动检测并导入
✓ 自动检测到新数据并导入: order_check_results.jsonl.20251222_1605
✓ 成功导入 1 个新文件
```

### 场景2：数据已导入

```bash
# 1. 刷新网页
# 浏览器中按 F5

# 2. 系统检测到数据已导入
ℹ️ 源文件已经导入过（哈希值匹配）
# 不会重复导入
```

### 场景3：数据更新

```bash
# 1. 源文件内容发生变化
$ echo "new record" >> /data/public/tmp_data/order_check_results.jsonl

# 2. 刷新网页
# 浏览器中按 F5

# 3. 系统检测到新数据（哈希值不同）
✓ 自动检测到新数据并导入: order_check_results.jsonl.20251222_1610
✓ 成功导入 1 个新文件
```

## API 响应格式

### 成功导入新文件

```json
{
  "message": "同步完成：导入 1 个文件，跳过 4 个，失败 0 个",
  "total_files": 5,
  "imported_files": 1,
  "skipped_files": 4,
  "failed_files": 0,
  "auto_import": [
    {
      "action": "auto_copy",
      "source": "/data/public/tmp_data/order_check_results.jsonl",
      "target": "order_check_results.jsonl.20251222_1605",
      "file_hash": "6f71133afef0ad0a845122653a544225",
      "message": "自动复制源文件到 order_check_results.jsonl.20251222_1605"
    }
  ]
}
```

### 文件已导入（跳过）

```json
{
  "auto_import": [
    {
      "action": "skip",
      "source": "/data/public/tmp_data/order_check_results.jsonl",
      "file_hash": "6f71133afef0ad0a845122653a544225",
      "message": "源文件已经导入过（哈希值匹配）"
    }
  ]
}
```

### 源文件不存在

```json
{
  "auto_import": [
    {
      "action": "not_found",
      "source": "/data/public/tmp_data/order_check_results.jsonl",
      "message": "源文件不存在"
    }
  ]
}
```

### 检查出错

```json
{
  "auto_import": [
    {
      "action": "error",
      "source": "/data/public/tmp_data/order_check_results.jsonl",
      "message": "检查源文件时出错: [错误详情]"
    }
  ]
}
```

## 前端用户体验

### 自动导入时

页面会显示绿色成功提示：
```
✓ 自动检测到新数据并导入: order_check_results.jsonl.20251222_1605
✓ 成功导入 1 个新文件
```

### 已导入时

控制台会记录（不打扰用户）：
```javascript
console.log('源文件已导入，无需重复导入')
```

## 技术实现

### 后端实现

**文件位置:** `backend/app/routers/records.py:308-439`

**关键逻辑:**

```python
@router.post("/sync-uploads")
def sync_uploads():
    # 步骤1: 检查固定源文件
    SOURCE_FILE_PATH = "/data/public/tmp_data/order_check_results.jsonl"

    if os.path.exists(SOURCE_FILE_PATH):
        # 计算文件哈希
        source_file_hash = file_metadata_manager.calculate_file_hash_external(SOURCE_FILE_PATH)

        # 检查是否已导入
        if source_file_hash and not file_metadata_manager.file_hash_exists(source_file_hash):
            # 复制到uploads目录
            timestamp = datetime.now().strftime("%Y%m%d_%H%M")
            target_filename = f"order_check_results.jsonl.{timestamp}"
            shutil.copy2(SOURCE_FILE_PATH, target_path)

    # 步骤2: 扫描uploads目录并导入新文件
    # ... 原有逻辑
```

### 前端实现

**文件位置:** `frontend/src/views/Dashboard.vue:1973-2004`

**关键逻辑:**

```javascript
onMounted(async () => {
  const result = await recordAPI.syncUploads()

  // 显示自动导入信息
  if (result.auto_import && result.auto_import.length > 0) {
    const autoImportInfo = result.auto_import[0]
    if (autoImportInfo.action === 'auto_copy') {
      ElMessage.success(`自动检测到新数据并导入: ${autoImportInfo.target}`)
    }
  }
})
```

## 优势特点

### ✅ 智能去重
- 通过MD5哈希判断，即使文件名不同也能识别相同内容
- 避免重复导入相同数据

### ✅ 自动化
- 无需手动操作
- 刷新页面即可自动检测和导入

### ✅ 时间戳命名
- 每次导入都有唯一的时间戳
- 方便追溯导入历史

### ✅ 安全可靠
- 只在检测到新数据时才导入
- 完整的错误处理机制

### ✅ 用户友好
- 清晰的导入提示
- 不打扰用户的静默跳过

## 配置说明

### 修改源文件路径

如果需要修改源文件路径，编辑：

**文件:** `backend/app/routers/records.py:322`

```python
# 修改这一行
SOURCE_FILE_PATH = "/data/public/tmp_data/order_check_results.jsonl"

# 改为你的路径
SOURCE_FILE_PATH = "/your/custom/path/data.jsonl"
```

### 修改目标文件名前缀

**文件:** `backend/app/routers/records.py:340`

```python
# 修改这一行
target_filename = f"order_check_results.jsonl.{timestamp}"

# 改为你的前缀
target_filename = f"custom_prefix.jsonl.{timestamp}"
```

## 测试验证

### 手动测试

```bash
# 1. 更新源文件
$ cp test_data.jsonl /data/public/tmp_data/order_check_results.jsonl

# 2. 调用API测试
$ curl -X POST http://localhost:8800/api/v1/records/sync-uploads | python3 -m json.tool

# 3. 检查响应中的 auto_import 字段
```

### 验证文件是否导入

```bash
# 查看uploads目录
$ ls -lht backend/uploads/

# 查看文件元数据
$ cat backend/data/file_metadata.json | python3 -m json.tool

# 查看API文件列表
$ curl http://localhost:8800/api/v1/records/uploads | python3 -m json.tool
```

## 日志记录

### 后端日志

开发环境查看：
```bash
# 终端输出会显示API请求
INFO: 127.0.0.1 - "POST /api/v1/records/sync-uploads HTTP/1.1" 200 OK
```

生产环境查看：
```bash
pm2 logs backend-prod
```

### 前端日志

浏览器控制台（F12）：
```javascript
console.log('源文件已导入，无需重复导入')
console.error('同步uploads目录失败:', error)
```

## 故障排查

### 问题1: 源文件未被检测到

**检查:**
```bash
# 确认文件存在
$ ls -lh /data/public/tmp_data/order_check_results.jsonl

# 检查文件权限
$ stat /data/public/tmp_data/order_check_results.jsonl
```

**解决:** 确保文件存在且有读取权限

### 问题2: 重复导入

**检查:**
```bash
# 查看文件元数据中的哈希值
$ cat backend/data/file_metadata.json | grep file_hash
```

**解决:** 检查哈希计算逻辑是否正确

### 问题3: 导入失败

**检查:**
```bash
# 查看后端日志
$ pm2 logs backend-prod --lines 50

# 或开发环境直接看终端输出
```

**解决:** 根据错误信息修复问题

## 总结

现在你的系统已经具备了自动检测和导入固定源文件的能力：

1. ✅ **每次刷新页面** → 自动检查源文件
2. ✅ **通过MD5哈希** → 智能判断是否需要导入
3. ✅ **自动复制导入** → 无需手动操作
4. ✅ **时间戳命名** → 保留历史记录
5. ✅ **友好提示** → 清晰的用户反馈

只需刷新页面，系统就会自动处理一切！
