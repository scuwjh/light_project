# Label Studio API 最佳实践

## 导出脚本常见错误总结

### 1. API 端点选择错误

**错误做法:**
```python
# 错误：使用项目特定端点，可能有分页限制
response = requests.get(f'{LABEL_STUDIO_URL}/api/projects/{project_id}/tasks/')
```

**正确做法:**
```python
# 正确：使用通用任务端点，支持完整分页
response = requests.get(
    f'{LABEL_STUDIO_URL}/api/tasks/',
    params={'project': project_id, 'page': page, 'page_size': 100}
)
```

### 2. 分页处理缺失

**问题:** 初始实现没有考虑分页，导致只能获取前50个任务，而实际项目有399个任务。

**解决方案:**
```python
# 必须实现分页循环
page = 1
while True:
    params = {'project': project_id, 'page': page, 'page_size': 100}
    response = requests.get(f'{LABEL_STUDIO_URL}/api/tasks/', params=params)
    result = response.json()
    tasks = result.get('tasks', [])
    if not tasks or len(tasks) < page_size:
        break
    page += 1
```

### 3. API 响应结构误解

**错误假设:** 以为API返回格式是 `{'results': [...], 'count': N}`

**实际格式:** Label Studio API返回 `{'tasks': [...], 'total': N, 'total_annotations': N, 'total_predictions': N}`

**不同项目返回的实际格式可能会不一样**

**教训:** 总是先调试API响应结构，不要假设格式。

### 4. 边界条件处理不当

**问题:** 除零错误 - 当没有任务时计算完成率崩溃

**解决方案:**
```python
# 添加安全检查
if total_tasks > 0:
    completion_rate = annotated_tasks/total_tasks*100
else:
    completion_rate = 0.0
```

### 5. 保存文件位置和命名方法
- 导出的文件存放在./label_tmp/下
- 导出的文件名需要包含project_id

## 最佳实践建议

### 1. API 调试流程
1. 先用 `curl` 或浏览器查看API响应格式
2. 打印第一页响应的键值，确认数据结构
3. 检查分页字段（`total`, `count`, `next` 等）

### 2. 分页实现模式
```python
def get_all_tasks(project_id):
    all_tasks = []
    page = 1
    page_size = 100
    
    while True:
        params = {
            'project': project_id,
            'page': page,
            'page_size': page_size,
            'fields': 'all'
        }
        
        response = requests.get(f'{API_URL}/api/tasks/', 
                              headers=headers, params=params)
        result = response.json()
        tasks = result.get('tasks', [])
        
        if not tasks:
            break
            
        all_tasks.extend(tasks)
        
        if len(tasks) < page_size:
            break
            
        page += 1
        
        # 防止无限循环
        if page > 1000:
            break
    
    return all_tasks
```

### 3. 错误处理
- 检查HTTP状态码
- 处理空响应
- 避免除零错误
- 设置合理的循环上限

### 4. 参考现有代码
查看项目中的 `import_to_light_label_script.py` 中的 `get_tasks_all()` 函数，了解正确的API使用模式。

## Label Studio 任务导入最佳实践

### 1. 配置信息

**服务器配置:**
```python
LABEL_STUDIO_URL = 'http://192.168.12.228:8080'
API_KEY = 'a7609b112daeebc7d7c1cb30c92e118d4853e9e8'
```

**认证方式:**
```python
headers = {'Authorization': f'Token {API_KEY}'}
```

### 2. 任务导入核心函数

**import_tasks_to_project 函数特点:**
- 批量导入，每批50个任务
- 使用 `/api/projects/{project_id}/import` 端点
- 输入格式：JSONL文件（每行一个JSON对象）
- 带进度条显示（使用tqdm）

**标准导入流程:**
```python
def import_tasks_to_project(project_id, data_path):
    # 1. 读取JSONL格式数据
    tasks = []
    with open(data_path, 'r', encoding='utf-8') as f:
        for line in f:
            if line.strip():
                tasks.append(json.loads(line.strip()))
    
    # 2. 批量导入（批次大小：50）
    batch_size = 50
    for i in tqdm(range(0, len(tasks), batch_size)):
        batch = tasks[i:i+batch_size]
        response = requests.post(
            f'{LABEL_STUDIO_URL}/api/projects/{project_id}/import',
            headers={'Authorization': f'Token {API_KEY}'},
            json=batch
        )
        # 3. 错误处理
        if response.status_code != 201:
            print(f"导入失败: {response.status_code} - {response.text}")
```

### 3. CLI 脚本组织结构

**使用 click 分命令模式:**
```python
from pytools.cli import script

@script.command()
@click.option('--data-path', '-d', required=True, help='输入数据文件路径')
@click.option('--output-path', '-o', default='/data/shi/gen/output.jsonl', help='输出文件路径')
@click.option('--max-size', '-m', type=int, help='最大处理数据量')
def convert(data_path, output_path, max_size):
    """转换数据为Label Studio格式"""
    pass

@script.command()
@click.option('--data-path', '-d', help='要导入的数据文件路径（可选）')
def create(data_path):
    """创建Label Studio项目并可选导入数据"""
    project_id = create_project()
    if project_id and data_path:
        import_tasks_to_project(project_id, data_path)

@script.command()
@click.option('--project-id', '-p', required=True, help='Label Studio项目ID')
@click.option('--output-path', '-o', help='输出文件路径')
def export_annotations(project_id, output_path):
    """导出标注结果"""
    pass

if __name__ == "__main__":
    script()
```

**标准命令分类:**
- **convert**: 数据格式转换命令
- **create**: 项目创建和数据导入命令  
- **export**: 标注结果导出命令

### 4. 导入注意事项

**数据准备:**
1. 确保JSONL文件格式正确，每行都是有效JSON
2. 文件编码必须是UTF-8
3. 大文件建议分批处理，使用 `--max-size` 参数限制
4. 临时数据（例如转化的数据）应该存放在 ./label_tmp/下面

**网络和服务器:**
1. 确认Label Studio服务可访问（http://192.168.12.228:8080）
2. API Key有效且有足够权限
3. 批量导入时注意网络稳定性

**错误处理:**
1. 监控HTTP响应状态码（成功应为201）
2. 记录失败的批次信息
3. 大批量导入时建议增加重试机制

**性能优化:**
1. 批次大小：50个任务为最佳平衡点
2. 避免单次导入过大数据集
3. 使用进度条监控导入进度

### 5. 常见问题

**导入失败排查:**
1. 检查API Key是否正确
2. 验证Label Studio服务状态
3. 确认JSONL文件格式无误
4. 检查项目ID是否存在

**数据量控制:**
- 建议单次导入不超过5000个任务
- 使用 `--max-size` 参数控制数据量
- 大数据集分批次导入

## 通用函数使用指南

### 项目创建和数据导入通用函数

从 `common_label_studio.py` 中可以使用以下通用函数：

**1. create_project(project_config)**
```python
from common_label_studio import create_project

project_config = {
    'title': '项目标题',
    'description': '项目描述', 
    'label_config': '标注配置XML',
    'expert_instruction': '专家说明（可选）',
    'color': '#4CAF50'  # 项目颜色（可选）
}

project_id = create_project(project_config)
```

**2. import_tasks_to_project(project_id, data_path)**
```python
from common_label_studio import import_tasks_to_project

success = import_tasks_to_project(project_id, '/path/to/data.jsonl')
```

### 标注脚本组织规范

**脚本位置**: 所有标注相关脚本应放在 `./labels/` 目录下，而不是项目根目录。

**CLI结构**: 使用click.group()代替pytools.cli，示例：
```python
import click

@click.group()
def cli():
    """标注工具"""
    pass

@cli.command()
@click.option('--data-path', '-d', help='数据路径')
def convert(data_path):
    """转换数据格式"""
    pass

if __name__ == "__main__":
    cli()
```

**数据采样**: 对于大数据集，建议每种类型最多标注100-300条：
```python
def process_data_sampling(data_path, max_per_type=100):
    type_groups = defaultdict(list)
    # 按类型分组并随机采样
    for error_type, items in type_groups.items():
        sample_size = min(len(items), max_per_type)
        sampled_items = random.sample(items, sample_size)
```

### 对话内容渲染最佳实践

**推荐方式**: 使用Label Studio的Paragraphs组件渲染对话，而不是简单的Text组件

**Label Studio配置示例:**
```xml
<Paragraphs name="prg" value="$msc_list" layout="dialogue" />
```

**数据格式要求:**
```python
def convert_to_label_studio_format(data_list):
    tasks = []
    for i, item in enumerate(data_list):
        # 构建对话历史（标准格式）
        dialogue_history = []
        for msg in item['msc_dict']:
            if msg.get('from_user'):
                author = "User"
            else:
                author = "Advisor"
                
            dialogue_history.append({
                "author": author,
                "text": msg.get('text', '')
            })
        
        task = {
            "data": {
                "msc_list": dialogue_history,  # 使用标准对话格式
                # 其他字段...
            }
        }
        tasks.append(task)
    return tasks
```

**对话渲染优势:**
- 自动区分用户和顾问的消息
- 美观的对话气泡显示
- 更好的阅读体验
- 支持长对话的滚动显示

### 使用注意事项

1. **函数通用性**: `create_project` 和 `import_tasks_to_project` 是通用函数，适用于各种标注项目
2. **错误处理**: 通用函数已包含详细的错误处理和进度显示
3. **批量导入**: 自动分批导入（每批50个任务），提高稳定性
4. **编码规范**: 确保JSONL文件使用UTF-8编码
5. **命名约定**: 脚本命名格式：`{功能}_label_studio.py`
6. **对话渲染**: 优先使用Paragraphs组件的dialogue布局，而不是简单的Text显示

### 成功案例：Time Error 标注项目

最新的 `labels/time_error_label_studio.py` 脚本展示了所有最佳实践：

**技术特性:**
- ✅ 使用通用函数创建项目和导入数据
- ✅ 脚本放置在 `./labels/` 目录
- ✅ 每种类型采样100条数据
- ✅ 完整的CLI命令支持
- ✅ **使用Paragraphs对话渲染** (新增)
- ✅ 美观的标注界面设计

**对话渲染效果:**
```xml
<!-- 使用dialogue布局的对话渲染 -->
<Paragraphs name="prg" value="$msc_list" layout="dialogue" />

<!-- 而不是简单的文本显示 -->
<Text name="conversation" value="$conversation" />
```

**数据格式优化:**
- 从简单字符串格式: `"User: 消息内容\nAdvisor: 回复内容"`
- 升级为结构化格式: `[{"author": "User", "text": "消息内容"}, {"author": "Advisor", "text": "回复内容"}]`

使用示例：
```bash
# 转换数据格式
python labels/time_error_label_studio.py convert --max-per-type 100

# 创建项目并导入数据  
python labels/time_error_label_studio.py create-time-error-project --data-path /path/to/data.jsonl --max-per-type 100
```

**项目演进对比:**
- 项目ID: 390 (旧版本，简单文本渲染) - 300条数据
- 项目ID: 391 (新版本，Paragraphs对话渲染) - 60条数据 
- **项目ID: 392 (最终版本，Paragraphs对话渲染) - 300条数据** 🏆

**推荐使用:**
- **最终版本: http://192.168.12.228:8080/projects/392/** ⭐⭐⭐
- 对比地址:
  - 旧版本: http://192.168.12.228:8080/projects/390/
  - 测试版本: http://192.168.12.228:8080/projects/391/

## 数据格式转换最佳实践

### msc_list 到 msc_dict 转换

在标注结果导出时，需要处理数据格式转换问题。Label Studio中使用msc_list格式存储对话内容，而训练数据需要msc_dict格式。

**转换场景:**
- 导出标注结果时需要统一数据格式
- 确保所有导出数据都包含结构化的对话内容
- 保持与训练数据格式的一致性

**转换实现:**
```python
# 导出时自动转换msc_list为msc_dict
def convert_msc_list_to_msc_dict(task_data):
    """将msc_list格式转换为msc_dict结构化格式"""
    
    # 将msc_list转换为msc_dict格式
    msc_dict = []
    if 'msc_list' in task_data:
        msc_list = task_data.get('msc_list', [])
        for msg in msc_list:
            author = msg.get('author', '')
            text = msg.get('text', '')
            
            msc_dict.append({
                'from_user': author == 'User',
                'text': text
            })
        
        task_data['msc_dict'] = msc_dict
    
    return task_data
```

**数据格式对比:**

Label Studio格式 (msc_list):
```python
{
    "msc_list": [
        {
            "author": "User",
            "text": "我想了解一下投资建议"
        },
        {
            "author": "Advisor", 
            "text": "好的，我来为您介绍一些投资选项"
        }
    ]
}
```

训练数据格式 (msc_dict):
```python
{
    "msc_dict": [
        {
            "from_user": True,
            "text": "我想了解一下投资建议"
        },
        {
            "from_user": False,
            "text": "好的，我来为您介绍一些投资选项"
        }
    ]
}
```

**标签映射处理:**
在导出标注结果时，需要将Label Studio中的中文标签映射回英文代码，确保与原始数据格式一致。