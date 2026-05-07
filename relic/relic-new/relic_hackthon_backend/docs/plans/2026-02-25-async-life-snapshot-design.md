# 文物识别后异步生成生活随拍图片设计文档

**日期**: 2026-02-25
**功能**: 文物识别后自动异步生成生活随拍图片并存储

## 概述

在文物识别完成后，自动在后台异步生成该文物的生活随拍图片，并将图片URL存储到数据库中。每个文物只生成一次，后续识别复用已生成的图片。同时提供补充脚本，为已有但未生成图片的文物批量生成。

## 需求背景

- 文物识别后需要自动生成生活随拍图片
- 图片生成耗时较长（30-90秒），不能阻塞识别响应
- 每个文物只需生成一次，节省成本
- 需要为历史数据补充生成图片

## 整体架构

### 技术方案

使用 **FastAPI BackgroundTasks** 实现异步图片生成：
- 轻量级，无需额外依赖
- 与 FastAPI 原生集成
- 适合单机部署场景
- 足够满足当前需求

### 数据流

```
用户上传图片
    ↓
文物识别 (LLM)
    ↓
创建/更新会话
    ↓
检查文物是否已有图片
    ↓ (无图片)
提交后台任务 → 返回识别结果 (不阻塞)
    ↓
后台任务执行:
  1. 构造识别信息
  2. 调用图片生成服务
  3. 重试逻辑 (最多3次)
  4. 更新数据库
```

## 数据库设计

### RelicProfileRecord 表扩展

在 `src/relic_backend/db/models.py` 中的 `RelicProfileRecord` 模型添加字段：

```python
life_snapshot_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
```

**字段说明：**
- `life_snapshot_url`: 生成的生活随拍图片URL
- NULL 表示未生成，有值表示已生成

**索引：** 无需额外索引（查询场景少）

## 后台任务设计

### 触发时机

在 `SessionService.identify_and_create_session()` 中：
1. 调用 `ensure_identify_relic_profile()` 获取文物信息
2. 检查 `relic.life_snapshot_url` 是否为 NULL
3. 如果为 NULL，提交后台任务

### 任务实现

**位置：** `src/relic_backend/services/session_service.py`

**函数签名：**
```python
async def _generate_life_snapshot_background(
    relic_id: str,
    identify_result: IdentifyResult,
    catalog_repo: CatalogRepository,
    image_service: ImageGenerationService,
    max_retries: int = 2,
) -> None:
    """后台任务：生成生活随拍图片"""
```

**任务流程：**
1. 构造 `IdentifySessionResponse` 对象（包含识别信息）
2. 调用 `image_service.generate_life_snapshot()`
3. 如果成功：调用 `catalog_repo.update_life_snapshot_url()` 更新数据库
4. 如果失败：重试（最多2次，共3次尝试）
5. 最终失败：记录ERROR日志，不更新数据库

**重试策略：**
- 最多重试 2 次（共 3 次尝试）
- 每次重试间隔 5 秒
- 只重试可恢复的错误（LLM_ERROR, IMAGE_API_ERROR）
- 不重试的错误：GENERATION_ERROR（提示词为空等）

**日志记录：**
- INFO: 开始生成、生成成功
- WARNING: 重试中
- ERROR: 最终失败

### API 路由修改

**位置：** `src/relic_backend/api/routes/sessions.py`

修改 `/sessions/identify` 端点：
```python
@router.post("/identify", response_model=IdentifySessionResponse)
def identify_session(
    payload: IdentifySessionRequest,
    background_tasks: BackgroundTasks,  # 新增
    device_id: str = Header(..., alias="Device-ID"),
    service: SessionService = Depends(get_session_service),
) -> IdentifySessionResponse:
    return service.identify_and_create_session(
        device_id=device_id,
        image_base64=payload.image_base64,
        image_url=payload.image_url,
        enable_search=payload.enable_search,
        background_tasks=background_tasks,  # 新增
    )
```

### Repository 扩展

**位置：** `src/relic_backend/db/repositories/catalog_repository.py`

添加方法：
```python
def update_life_snapshot_url(self, relic_id: str, url: str) -> None:
    """更新文物的生活随拍图片URL"""
```

## API 响应扩展

### IdentifySessionResponse 扩展

**位置：** `src/relic_backend/domain/schemas/session.py`

```python
class IdentifySessionResponse(BaseModel):
    session_id: str
    relic_info: RelicInfo
    first_message: str
    identify_title: str | None = None
    identify_subtitle: str | None = None
    identify_epoch: str | None = None
    identify_location: str | None = None
    identify_extended_info: str | None = None
    identify_info: str | None = None
    life_snapshot_url: str | None = None  # 新增
```

**返回逻辑：**
- 从 `RelicProfileRecord.life_snapshot_url` 读取
- 如果为 NULL，返回 None（前端显示占位符）
- 如果有值，返回 URL（前端显示图片）

## 补充生成脚本

### 脚本功能

为数据库中已有但未生成图片的文物批量生成图片。

**位置：** `scripts/generate_missing_snapshots.py`

### 脚本设计

**功能：**
1. 加载配置和依赖
2. 查询所有 `life_snapshot_url IS NULL` 的文物
3. 对每个文物：
   - 构造基本识别信息（从文物名称、personality等生成）
   - 调用图片生成服务
   - 更新数据库
4. 显示进度和结果统计

**并发控制：**
- 使用 `asyncio.Semaphore` 控制并发数（默认3）
- 避免API限流

**错误处理：**
- 每个文物独立处理，失败不影响其他
- 失败自动重试（最多2次）
- 记录失败的文物ID和错误信息

**执行方式：**
```bash
poetry run python scripts/generate_missing_snapshots.py
```

**输出示例：**
```
开始为未生成图片的文物生成生活随拍...
找到 3 个文物需要生成图片

[1/3] 越王勾践剑 (relic_001)
  ✅ 生成成功: https://cdn.iher.ai/...

[2/3] 吴王夫差矛 (relic_002)
  ✅ 生成成功: https://cdn.iher.ai/...

[3/3] 后司母戊鼎 (relic_003)
  ❌ 生成失败: LLM调用失败

完成！
成功: 2
失败: 1
失败列表: relic_003
```

## 依赖注入

### SessionService 扩展

在 `SessionService.__init__()` 中添加：
```python
def __init__(
    self,
    session_repo: SessionRepository,
    catalog_repo: CatalogRepository,
    llm_client: CharaboardV1LLMClient | None = None,
    identify_gpt_type: int | None = None,
    single_chat_gpt_type: int | None = None,
    image_service: ImageGenerationService | None = None,  # 新增
):
    # ...
    self._image_service = image_service
```

### 应用启动配置

在 `src/relic_backend/main.py` 中：
1. 创建 `ImageGenerationService` 实例
2. 注入到 `SessionService`

## 数据库迁移

### 迁移脚本

使用 Alembic 创建迁移：

```bash
alembic revision -m "add life_snapshot_url to relic_profiles"
```

**迁移内容：**
```python
def upgrade():
    op.add_column(
        'relic_profiles',
        sa.Column('life_snapshot_url', sa.String(512), nullable=True)
    )

def downgrade():
    op.drop_column('relic_profiles', 'life_snapshot_url')
```

## 测试建议

### 单元测试

1. **后台任务测试**
   - Mock ImageGenerationService
   - 测试成功场景
   - 测试重试逻辑
   - 测试最终失败场景

2. **Repository 测试**
   - 测试 `update_life_snapshot_url()`

### 集成测试

1. **识别流程测试**
   - 首次识别：触发后台任务
   - 二次识别：不触发任务（已有图片）

2. **脚本测试**
   - 使用测试数据库
   - 验证批量生成逻辑

## 性能考虑

### 预期耗时

- 识别响应：不受影响（后台任务不阻塞）
- 图片生成：35-95秒（后台执行）
- 脚本批量生成：取决于文物数量和并发数

### 资源消耗

- 内存：每个后台任务约 50MB（LLM + HTTP客户端）
- 并发限制：建议不超过 5 个并发任务
- API限流：注意图片生成API的速率限制

## 安全性考虑

- 后台任务异常不影响主流程
- 数据库更新使用事务
- 敏感信息（API Key）通过环境变量管理
- 错误日志不暴露内部实现细节

## 后续扩展

完成基础功能后，可以考虑：

1. 添加任务状态表，记录生成历史
2. 支持手动重新生成图片
3. 添加管理接口查看生成进度
4. 支持其他类型的图片生成（文创产品、文物复原等）
5. 迁移到 Celery（如果需要分布式部署）
