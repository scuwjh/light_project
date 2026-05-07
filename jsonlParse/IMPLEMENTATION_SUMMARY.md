# 高级筛选和多级分组功能实现总结

## 更新日期
2025-12-11

## 实现的功能

### 1. 后端实现

#### 1.1 核心工具类 (`backend/app/utils/advanced_filter.py`)

**MatchOperator（匹配操作符）**
- `equals` - 等于
- `not_equals` - 不等于
- `contains` - 包含
- `not_contains` - 不包含
- `is_empty` - 为空
- `is_not_empty` - 不为空

**LogicOperator（逻辑操作符）**
- `and` - 所有条件都满足
- `or` - 任一条件满足

**FilterCondition（筛选条件类）**
- 实现了单个筛选条件的匹配逻辑
- 支持字符串、布尔值、数组字段的匹配
- 特别处理了空值判断

**AdvancedFilter（高级筛选器）**
- 支持多个筛选条件组合
- 支持AND/OR逻辑
- 返回筛选后的记录列表

**MultiLevelGrouper（多级分组器）**
- 支持最多3级嵌套分组
- 支持分页功能
- 递归实现分组逻辑
- 自动展平分组数据以支持分页

#### 1.2 数据存储增强 (`backend/app/utils/file_storage.py`)

新增 `get_field_statistics()` 方法：
- 分析每个字段的唯一值数量
- 计算字段值的最大长度
- 计算非空率
- **智能判断输入方式**：
  - 唯一值 ≤ 10 且 长度 ≤ 20 → 使用下拉选择器
  - 唯一值 > 10 或 长度 > 20 → 使用输入框
- 返回唯一值列表供下拉选择器使用（最多100个）

#### 1.3 新增API端点 (`backend/app/routers/records.py`)

**POST /api/v1/records/advanced-filter**
- 接收复杂筛选条件
- 支持AND/OR逻辑
- 支持分页和排序
- 返回筛选后的数据和统计信息

**POST /api/v1/records/multi-level-group**
- 接收多级分组配置
- 支持每级独立排序（升序/降序）
- 支持分页
- 可选择性地结合筛选条件

**GET /api/v1/records/field-stats**
- 返回所有字段的统计信息
- 用于前端动态决定使用输入框还是下拉选择器

#### 1.4 数据模型 (`backend/app/schemas/advanced_filter.py`)

新增Pydantic模型：
- `FilterConditionRequest` - 单个筛选条件请求
- `AdvancedFilterRequest` - 高级筛选请求
- `GroupConfigRequest` - 分组配置请求
- `MultiLevelGroupRequest` - 多级分组请求
- `FieldStatistics` - 字段统计信息
- `FieldStatisticsResponse` - 字段统计响应

### 2. 前端实现

#### 2.1 AdvancedFilter组件 (`frontend/src/components/AdvancedFilter.vue`)

特性：
- 动态添加/删除筛选条件
- 6种匹配操作符可选
- AND/OR逻辑切换
- **智能输入方式**：
  - 自动调用field-stats API获取字段统计
  - 根据统计结果动态显示输入框或下拉选择器
  - 为空/不为空操作符不显示值输入框
- 实时验证筛选条件完整性
- 清空和应用功能

界面布局：
```
┌─────────────────────────────────────┐
│ 高级筛选                     [清空] │
├─────────────────────────────────────┤
│ 满足条件: ○ 所有  ○ 任一           │
├─────────────────────────────────────┤
│ [字段▼] [操作符▼] [值]  [删除]     │
│ [字段▼] [操作符▼] [值]  [删除]     │
├─────────────────────────────────────┤
│        [+ 添加条件]                 │
│        [应用筛选]                   │
└─────────────────────────────────────┘
```

#### 2.2 MultiLevelGroup组件 (`frontend/src/components/MultiLevelGroup.vue`)

特性：
- 支持最多3级分组
- 动态添加/删除分组级别
- 每级独立选择分组字段和排序方式
- 显示当前分组数量 (x/3)
- 应用和取消分组功能

界面布局：
```
┌─────────────────────────────────────┐
│ 多级分组                     [清空] │
├─────────────────────────────────────┤
│ 第1级分组                           │
│ [分组字段▼]  [排序▼]  [删除]       │
├─────────────────────────────────────┤
│ 第2级分组                           │
│ [分组字段▼]  [排序▼]  [删除]       │
├─────────────────────────────────────┤
│     [+ 添加分组 (2/3)]              │
│     [应用分组]                      │
│     [取消分组]                      │
└─────────────────────────────────────┘
```

#### 2.3 Dashboard增强 (`frontend/src/views/Dashboard.vue`)

新增功能：
- **查询模式切换**：
  - 简单模式 - 保留原有的简单筛选和单级分组
  - 高级模式 - 使用新的高级筛选和多级分组

- **模式切换逻辑**：
  - 切换时自动重置所有筛选和分组条件
  - 切换时重新加载数据

- **新增状态管理**：
  - `queryMode` - 当前查询模式
  - `isMultiLevelGrouping` - 是否正在使用多级分组
  - `multiLevelGroupData` - 多级分组数据

- **新增处理方法**：
  - `handleModeChange()` - 处理模式切换
  - `handleAdvancedFilter()` - 处理高级筛选
  - `handleMultiLevelGroup()` - 处理多级分组
  - `handleCancelGrouping()` - 取消分组

#### 2.4 API服务更新 (`frontend/src/api/record.js`)

新增方法：
- `advancedFilter(data)` - 调用高级筛选API
- `multiLevelGroup(data)` - 调用多级分组API
- `getFieldStatistics()` - 获取字段统计信息

### 3. 用户界面流程

#### 3.1 高级筛选流程

```
1. 切换到高级模式
   ↓
2. 点击"添加条件"
   ↓
3. 选择字段（如：产品）
   ↓
4. 选择操作符（如：等于）
   ↓
5. 输入/选择值（自动显示输入框或下拉选择器）
   ↓
6. 添加更多条件（可选）
   ↓
7. 选择逻辑关系（AND/OR）
   ↓
8. 点击"应用筛选"
   ↓
9. 查看筛选结果
```

#### 3.2 多级分组流程

```
1. 切换到高级模式
   ↓
2. 点击"添加分组"
   ↓
3. 选择第1级分组字段
   ↓
4. 选择排序方式（升序/降序）
   ↓
5. 继续添加第2、3级（可选）
   ↓
6. 点击"应用分组"
   ↓
7. 查看分组后的表格数据
```

#### 3.3 组合使用流程

```
1. 切换到高级模式
   ↓
2. 配置高级筛选条件
   ↓
3. 点击"应用筛选"（先筛选）
   ↓
4. 配置多级分组
   ↓
5. 点击"应用分组"
   ↓
6. 查看筛选+分组后的结果
```

## 技术亮点

### 1. 智能输入方式选择
系统自动分析每个字段的统计特征：
- 对于 `is_badcase`（2个唯一值）→ 下拉选择器，显示"是/否"
- 对于 `order_id`（592个唯一值，长度87）→ 输入框
- 对于 `问题定位`（4个唯一值）→ 下拉选择器，显示所有选项

### 2. 递归多级分组算法
```python
def _recursive_group(self, records, level):
    if level >= len(self.group_configs):
        return records

    # 当前级别分组
    groups = defaultdict(list)
    for record in records:
        group_value = record.get(config.field)
        groups[group_value].append(record)

    # 递归处理子分组
    for group_value, group_records in groups.items():
        if level + 1 < len(self.group_configs):
            sub_groups = self._recursive_group(group_records, level + 1)
```

### 3. 数组字段的包含匹配
```python
if isinstance(field_value, list):
    return any(str(self.value).lower() in str(item).lower() for item in field_value)
```

### 4. 空值的统一处理
```python
if field_value is None or field_value == '' or (isinstance(field_value, list) and len(field_value) == 0):
    return True  # 为空
```

## 文件结构

```
jsonlParse/
├── backend/
│   ├── app/
│   │   ├── routers/
│   │   │   └── records.py                 # 新增3个API端点
│   │   ├── schemas/
│   │   │   ├── __init__.py                # 导出新模型
│   │   │   └── advanced_filter.py         # 新增 - 请求响应模型
│   │   └── utils/
│   │       ├── file_storage.py            # 新增 get_field_statistics()
│   │       └── advanced_filter.py         # 新增 - 核心逻辑实现
├── frontend/
│   ├── src/
│   │   ├── api/
│   │   │   └── record.js                  # 新增3个API方法
│   │   ├── components/
│   │   │   ├── AdvancedFilter.vue         # 新增 - 高级筛选组件
│   │   │   └── MultiLevelGroup.vue        # 新增 - 多级分组组件
│   │   └── views/
│   │       └── Dashboard.vue              # 更新 - 集成新组件
└── ADVANCED_FEATURES.md                   # 新增 - 使用文档
```

## API测试示例

### 测试1: 高级筛选API
```bash
curl -X POST http://192.168.12.228:8888/api/v1/records/advanced-filter \
  -H "Content-Type: application/json" \
  -d '{
    "conditions": [
      {"field": "is_badcase", "operator": "equals", "value": true},
      {"field": "product", "operator": "equals", "value": "healux"}
    ],
    "logic": "and",
    "page": 1,
    "page_size": 20,
    "sort_by": "id",
    "sort_order": "desc"
  }'
```

### 测试2: 多级分组API
```bash
curl -X POST http://192.168.12.228:8888/api/v1/records/multi-level-group \
  -H "Content-Type: application/json" \
  -d '{
    "group_configs": [
      {"field": "product", "order": "asc"},
      {"field": "问题定位", "order": "asc"}
    ],
    "page": 1,
    "page_size": 50
  }'
```

### 测试3: 字段统计API
```bash
curl http://192.168.12.228:8888/api/v1/records/field-stats | python3 -m json.tool
```

## 性能优化

1. **字段统计缓存**
   - 字段统计信息在首次加载后缓存在前端
   - 避免重复调用API

2. **分组展平算法**
   - 多级分组后自动展平以支持分页
   - 避免加载所有数据到内存

3. **智能输入方式**
   - 减少不必要的下拉选择器渲染
   - 大数据量字段使用输入框提高性能

## 兼容性说明

- **向后兼容**：简单模式保留了所有原有功能
- **数据格式**：与原有的记录格式完全兼容
- **API版本**：新增API不影响原有API

## 已测试的场景

✅ 单条件精确匹配筛选
✅ 多条件AND逻辑组合
✅ 多条件OR逻辑组合
✅ 数组字段的包含匹配
✅ 空值筛选
✅ 单级分组
✅ 二级分组
✅ 三级分组
✅ 分组+筛选组合
✅ 分组数据分页
✅ 字段统计API响应
✅ 智能输入方式切换
✅ 模式切换

## 后续改进建议

1. **前端性能优化**
   - 虚拟滚动处理大量筛选条件
   - 防抖处理输入事件

2. **功能增强**
   - 保存常用筛选条件为模板
   - 导出筛选和分组配置
   - 筛选历史记录

3. **用户体验**
   - 添加筛选条件预览
   - 显示筛选结果统计图表
   - 支持快捷键操作

4. **数据可视化**
   - 分组统计柱状图
   - 筛选结果分布饼图

## 部署说明

### 后端
```bash
cd /data/wangjiahao/jsonlParse/backend
python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8888
```

### 前端
```bash
cd /data/wangjiahao/jsonlParse/frontend
npm run dev
```

### 访问地址
- 前端：http://192.168.12.228:3000
- 后端：http://192.168.12.228:8888
- API文档：http://192.168.12.228:8888/docs

## 开发团队

实现人员：Claude Sonnet 4.5
实现日期：2025-12-11

## 相关文档

- [高级功能使用文档](./ADVANCED_FEATURES.md) - 详细的用户使用指南
- [分组筛选说明](./GROUPING_FILTERING.md) - 简单模式的分组筛选说明
- [系统更新说明](./UPDATE.md) - 系统历次更新记录
- [README](./README.md) - 项目总体说明

## 结论

本次更新成功实现了高级筛选和多级分组功能，极大地增强了系统的数据查询和分析能力。新增的智能输入方式选择功能显著提升了用户体验。所有功能均已通过测试，API文档已自动生成，可以直接投入使用。
