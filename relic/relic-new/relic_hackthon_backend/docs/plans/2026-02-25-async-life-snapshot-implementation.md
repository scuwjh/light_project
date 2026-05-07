# 文物识别后异步生成生活随拍图片实施计划

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 在文物识别后自动异步生成生活随拍图片，存储到数据库，并提供补充生成脚本

**Architecture:** 使用 FastAPI BackgroundTasks 在识别后触发异步任务，调用 ImageGenerationService 生成图片并更新 RelicProfileRecord 表。补充脚本批量处理历史数据。

**Tech Stack:** FastAPI BackgroundTasks, SQLAlchemy, asyncio, 现有 ImageGenerationService

---

## Task 1: 扩展数据库模型添加图片URL字段

**Files:**
- Modify: `src/relic_backend/db/models.py:90-103`

**Step 1: 添加 life_snapshot_url 字段**

在 `RelicProfileRecord` 类中添加字段：

```python
class RelicProfileRecord(Base):
    __tablename__ = "relic_profiles"

    relic_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    avatar: Mapped[str | None] = mapped_column(String(512), nullable=True)
    first_message: Mapped[str] = mapped_column(Text)
    personality: Mapped[str] = mapped_column(Text)
    topics_json: Mapped[str] = mapped_column(Text, default="[]")
    keywords_json: Mapped[str] = mapped_column(Text, default="[]")
    is_unknown: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    life_snapshot_url: Mapped[str | None] = mapped_column(String(512), nullable=True)  # 新增
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
```

**Step 2: 运行静态检查**

```bash
poetry run ruff check src/relic_backend/db/models.py
```

Expected: 无错误

**Step 3: Commit**

```bash
git add src/relic_backend/db/models.py
git commit -m "feat(db): 添加 life_snapshot_url 字段到 RelicProfileRecord"
```

---

## Task 2: 创建数据库迁移脚本

**Files:**
- Create: `alembic/versions/xxxx_add_life_snapshot_url.py`

**Step 1: 生成迁移脚本**

```bash
alembic revision -m "add life_snapshot_url to relic_profiles"
```

Expected: 创建新的迁移文件

**Step 2: 编写迁移内容**

编辑生成的迁移文件：

```python
"""add life_snapshot_url to relic_profiles

Revision ID: xxxx
Revises: yyyy
Create Date: 2026-02-25
"""
from alembic import op
import sqlalchemy as sa

revision = 'xxxx'
down_revision = 'yyyy'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        'relic_profiles',
        sa.Column('life_snapshot_url', sa.String(512), nullable=True)
    )


def downgrade():
    op.drop_column('relic_profiles', 'life_snapshot_url')
```

**Step 3: 运行迁移**

```bash
alembic upgrade head
```

Expected: 迁移成功

**Step 4: Commit**

```bash
git add alembic/versions/
git commit -m "feat(db): 添加 life_snapshot_url 字段迁移脚本"
```

---

## Task 3: 扩展 CatalogRepository 添加更新方法

**Files:**
- Modify: `src/relic_backend/db/repositories/catalog_repository.py`

**Step 1: 添加 update_life_snapshot_url 方法**

在 `CatalogRepository` 类中添加：

```python
def update_life_snapshot_url(self, relic_id: str, url: str) -> None:
    """更新文物的生活随拍图片URL

    Args:
        relic_id: 文物ID
        url: 图片URL
    """
    relic = self._session.get(RelicProfileRecord, relic_id)
    if relic is None:
        raise ValueError(f"Relic not found: {relic_id}")

    relic.life_snapshot_url = url
    relic.updated_at = utcnow()
    self._session.commit()
```

**Step 2: 运行静态检查**

```bash
poetry run ruff check src/relic_backend/db/repositories/catalog_repository.py
```

Expected: 无错误

**Step 3: Commit**

```bash
git add src/relic_backend/db/repositories/catalog_repository.py
git commit -m "feat(catalog): 添加更新生活随拍URL方法"
```

---

## Task 4: 扩展 IdentifySessionResponse 添加图片URL字段

**Files:**
- Modify: `src/relic_backend/domain/schemas/session.py:18-27`

**Step 1: 添加 life_snapshot_url 字段**

在 `IdentifySessionResponse` 类中添加：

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

**Step 2: 运行静态检查**

```bash
poetry run ruff check src/relic_backend/domain/schemas/session.py
```

Expected: 无错误

**Step 3: Commit**

```bash
git add src/relic_backend/domain/schemas/session.py
git commit -m "feat(schema): 添加 life_snapshot_url 到识别响应"
```

---

## Task 5: 实现后台任务生成图片逻辑

**Files:**
- Modify: `src/relic_backend/services/session_service.py`

**Step 1: 添加导入**

在文件顶部添加：

```python
import asyncio
from fastapi import BackgroundTasks
from relic_backend.services.image_generation_service import ImageGenerationService
```

**Step 2: 扩展 SessionService.__init__**

添加 image_service 参数：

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
    self._session_repo = session_repo
    self._catalog_repo = catalog_repo
    self._llm_client = llm_client
    self._identify_gpt_type = identify_gpt_type
    self._single_chat_gpt_type = single_chat_gpt_type
    self._image_service = image_service  # 新增
```

**Step 3: 添加后台任务函数**

在 `SessionService` 类中添加：

```python
async def _generate_life_snapshot_background(
    self,
    relic_id: str,
    relic_name: str,
    identify_result: IdentifyResult,
) -> None:
    """后台任务：生成生活随拍图片

    Args:
        relic_id: 文物ID
        relic_name: 文物名称
        identify_result: 识别结果
    """
    if self._image_service is None:
        logger.warning("ImageGenerationService not configured, skip snapshot generation")
        return

    logger.info("开始后台生成生活随拍: relic_id=%s name=%s", relic_id, relic_name)

    # 构造 IdentifySessionResponse
    identify_response = IdentifySessionResponse(
        session_id="background_task",
        relic_info=RelicInfo(id=relic_id, name=relic_name, avatar=None),
        first_message="",
        identify_title=identify_result.title,
        identify_subtitle=identify_result.subtitle,
        identify_epoch=identify_result.epoch,
        identify_location=identify_result.location,
        identify_extended_info=identify_result.extended_info,
        identify_info=identify_result.info,
    )

    # 重试逻辑
    max_retries = 2
    for attempt in range(max_retries + 1):
        try:
            result = await self._image_service.generate_life_snapshot(identify_response)

            if result.success:
                # 更新数据库
                self._catalog_repo.update_life_snapshot_url(relic_id, result.image_url)
                logger.info(
                    "生活随拍生成成功: relic_id=%s url=%s",
                    relic_id,
                    result.image_url,
                )
                return
            else:
                # 检查是否应该重试
                should_retry = result.error_code in ("LLM_ERROR", "IMAGE_API_ERROR")
                if should_retry and attempt < max_retries:
                    logger.warning(
                        "生活随拍生成失败，重试中: relic_id=%s attempt=%d error=%s",
                        relic_id,
                        attempt + 1,
                        result.error_message,
                    )
                    await asyncio.sleep(5)
                    continue
                else:
                    logger.error(
                        "生活随拍生成最终失败: relic_id=%s error=%s",
                        relic_id,
                        result.error_message,
                    )
                    return

        except Exception as exc:
            logger.exception("生活随拍生成异常: relic_id=%s", relic_id)
            if attempt < max_retries:
                await asyncio.sleep(5)
                continue
            return
```

**Step 4: 运行静态检查**

```bash
poetry run ruff check src/relic_backend/services/session_service.py
```

Expected: 无错误

**Step 5: Commit**

```bash
git add src/relic_backend/services/session_service.py
git commit -m "feat(session): 实现后台生成生活随拍任务"
```

---

## Task 6: 修改识别逻辑触发后台任务

**Files:**
- Modify: `src/relic_backend/services/session_service.py:60-139`

**Step 1: 修改 identify_and_create_session 签名**

添加 background_tasks 参数：

```python
def identify_and_create_session(
    self,
    *,
    device_id: str,
    image_base64: str,
    image_url: str | None = None,
    enable_search: bool = True,
    background_tasks: BackgroundTasks | None = None,  # 新增
) -> IdentifySessionResponse:
```

**Step 2: 在返回前添加后台任务触发逻辑**

在 `ensure_identify_relic_profile` 调用后添加：

```python
# 检查是否需要生成生活随拍
if background_tasks is not None and relic.life_snapshot_url is None:
    background_tasks.add_task(
        self._generate_life_snapshot_background,
        relic.relic_id,
        relic.name,
        identify_result,
    )
    logger.info("已提交生活随拍生成任务: relic_id=%s", relic.relic_id)
```

**Step 3: 在两个返回语句中添加 life_snapshot_url**

修改现有会话的返回：

```python
return IdentifySessionResponse(
    session_id=existing_session.session_id,
    relic_info=RelicInfo(id=relic.relic_id, name=relic.name, avatar=relic.avatar),
    first_message=first_message,
    identify_title=identify_result.title,
    identify_subtitle=identify_result.subtitle,
    identify_epoch=identify_result.epoch,
    identify_location=identify_result.location,
    identify_extended_info=identify_result.extended_info,
    identify_info=identify_result.info,
    life_snapshot_url=relic.life_snapshot_url,  # 新增
)
```

修改新会话的返回（在文件末尾找到另一个返回语句，同样添加）。

**Step 4: 运行静态检查**

```bash
poetry run ruff check src/relic_backend/services/session_service.py
```

Expected: 无错误

**Step 5: Commit**

```bash
git add src/relic_backend/services/session_service.py
git commit -m "feat(session): 识别后触发后台生成生活随拍"
```

---

## Task 7: 修改 API 路由传递 BackgroundTasks

**Files:**
- Modify: `src/relic_backend/api/routes/sessions.py:27-38`

**Step 1: 添加导入**

```python
from fastapi import APIRouter, BackgroundTasks, Depends, Header, Request, Response, status
```

**Step 2: 修改 identify_session 端点**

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

**Step 3: 运行静态检查**

```bash
poetry run ruff check src/relic_backend/api/routes/sessions.py
```

Expected: 无错误

**Step 4: Commit**

```bash
git add src/relic_backend/api/routes/sessions.py
git commit -m "feat(api): 传递 BackgroundTasks 到识别服务"
```

---

## Task 8: 修改应用启动配置注入 ImageGenerationService

**Files:**
- Modify: `src/relic_backend/main.py`

**Step 1: 添加导入**

```python
from relic_backend.services.image_generation_service import ImageGenerationService
```

**Step 2: 在创建 SessionService 前创建 ImageGenerationService**

找到创建 `SessionService` 的位置，在之前添加：

```python
# 创建图片生成服务
image_service = None
if settings.charaboard_image_api_key:
    image_service = ImageGenerationService(
        llm_client=llm_client,
        api_key=settings.charaboard_image_api_key,
        image_base_url=settings.charaboard_image_base_url,
        app_id=settings.charaboard_app_id,
        platform_id=settings.charaboard_platform_id,
        prompt_gpt_type=settings.image_prompt_gpt_type,
        timeout=120.0,
    )
```

**Step 3: 修改 SessionService 创建，传入 image_service**

```python
session_service = SessionService(
    session_repo=session_repo,
    catalog_repo=catalog_repo,
    llm_client=llm_client,
    identify_gpt_type=settings.identify_gpt_type,
    single_chat_gpt_type=settings.single_chat_gpt_type,
    image_service=image_service,  # 新增
)
```

**Step 4: 运行静态检查**

```bash
poetry run ruff check src/relic_backend/main.py
```

Expected: 无错误

**Step 5: Commit**

```bash
git add src/relic_backend/main.py
git commit -m "feat(main): 注入 ImageGenerationService 到 SessionService"
```

---

## Task 9: 创建补充生成脚本

**Files:**
- Create: `scripts/generate_missing_snapshots.py`

**Step 1: 创建脚本文件**

```python
"""为数据库中未生成图片的文物批量生成生活随拍"""

import asyncio
import logging
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import select

from relic_backend.config import load_settings
from relic_backend.db.models import RelicProfileRecord
from relic_backend.db.repositories.catalog_repository import CatalogRepository
from relic_backend.db.session import get_session
from relic_backend.domain.schemas.session import IdentifySessionResponse, RelicInfo
from relic_backend.llm.client import CharaboardV1LLMClient
from relic_backend.services.image_generation_service import ImageGenerationService

# 加载环境变量
load_dotenv(Path(__file__).parent.parent / ".env")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


async def generate_for_relic(
    relic: RelicProfileRecord,
    image_service: ImageGenerationService,
    catalog_repo: CatalogRepository,
    semaphore: asyncio.Semaphore,
) -> tuple[str, bool, str | None]:
    """为单个文物生成图片

    Returns:
        (relic_id, success, error_message)
    """
    async with semaphore:
        logger.info("开始生成: %s (%s)", relic.name, relic.relic_id)

        # 构造识别信息
        identify_response = IdentifySessionResponse(
            session_id="script_generation",
            relic_info=RelicInfo(id=relic.relic_id, name=relic.name, avatar=relic.avatar),
            first_message=relic.first_message,
            identify_title=relic.name,
            identify_subtitle=None,
            identify_epoch=None,
            identify_location=None,
            identify_extended_info=relic.personality,
            identify_info=relic.personality,
        )

        # 重试逻辑
        max_retries = 2
        for attempt in range(max_retries + 1):
            try:
                result = await image_service.generate_life_snapshot(identify_response)

                if result.success:
                    catalog_repo.update_life_snapshot_url(relic.relic_id, result.image_url)
                    logger.info("✅ 生成成功: %s - %s", relic.name, result.image_url)
                    return (relic.relic_id, True, None)
                else:
                    should_retry = result.error_code in ("LLM_ERROR", "IMAGE_API_ERROR")
                    if should_retry and attempt < max_retries:
                        logger.warning("重试中: %s (attempt %d)", relic.name, attempt + 1)
                        await asyncio.sleep(5)
                        continue
                    else:
                        logger.error("❌ 生成失败: %s - %s", relic.name, result.error_message)
                        return (relic.relic_id, False, result.error_message)

            except Exception as exc:
                logger.exception("异常: %s", relic.name)
                if attempt < max_retries:
                    await asyncio.sleep(5)
                    continue
                return (relic.relic_id, False, str(exc))

        return (relic.relic_id, False, "Max retries exceeded")


async def main():
    # 加载配置
    settings = load_settings()

    if not settings.charaboard_image_api_key:
        logger.error("错误: 未配置 CHARABOARD_IMAGE_API_KEY")
        return

    # 创建服务
    llm_client = CharaboardV1LLMClient(
        api_key=settings.charaboard_api_key,
        base_url=settings.charaboard_base_url,
        app_id=settings.charaboard_app_id,
        platform_id=settings.charaboard_platform_id,
        quality=settings.charaboard_quality,
        max_time=settings.charaboard_max_time,
        timeout=settings.charaboard_timeout_seconds,
    )

    image_service = ImageGenerationService(
        llm_client=llm_client,
        api_key=settings.charaboard_image_api_key,
        image_base_url=settings.charaboard_image_base_url,
        app_id=settings.charaboard_app_id,
        platform_id=settings.charaboard_platform_id,
        prompt_gpt_type=settings.image_prompt_gpt_type,
        timeout=120.0,
    )

    # 查询未生成图片的文物
    with get_session() as session:
        catalog_repo = CatalogRepository(session)

        stmt = select(RelicProfileRecord).where(
            RelicProfileRecord.life_snapshot_url.is_(None),
            RelicProfileRecord.is_unknown == False,  # noqa: E712
        )
        relics = list(session.execute(stmt).scalars())

        if not relics:
            logger.info("没有需要生成图片的文物")
            return

        logger.info("找到 %d 个文物需要生成图片\n", len(relics))

        # 并发生成（限制并发数为3）
        semaphore = asyncio.Semaphore(3)
        tasks = [
            generate_for_relic(relic, image_service, catalog_repo, semaphore)
            for relic in relics
        ]

        results = await asyncio.gather(*tasks)

        # 统计结果
        success_count = sum(1 for _, success, _ in results if success)
        failed_count = len(results) - success_count
        failed_ids = [relic_id for relic_id, success, _ in results if not success]

        logger.info("\n完成！")
        logger.info("成功: %d", success_count)
        logger.info("失败: %d", failed_count)
        if failed_ids:
            logger.info("失败列表: %s", ", ".join(failed_ids))

    # 关闭服务
    await image_service.close()


if __name__ == "__main__":
    asyncio.run(main())
```

**Step 2: 运行静态检查**

```bash
poetry run ruff check scripts/generate_missing_snapshots.py
```

Expected: 无错误

**Step 3: Commit**

```bash
git add scripts/generate_missing_snapshots.py
git commit -m "feat(script): 添加批量生成生活随拍脚本"
```

---

## Task 10: 执行脚本生成历史数据图片

**Files:**
- N/A (执行脚本)

**Step 1: 确保数据库迁移已执行**

```bash
alembic upgrade head
```

Expected: 数据库已是最新版本

**Step 2: 执行生成脚本**

```bash
poetry run python scripts/generate_missing_snapshots.py
```

Expected: 脚本成功执行，显示生成进度和结果统计

**Step 3: 验证数据库**

```bash
poetry run python -c "
from relic_backend.db.session import get_session
from relic_backend.db.models import RelicProfileRecord
from sqlalchemy import select

with get_session() as session:
    stmt = select(RelicProfileRecord).where(RelicProfileRecord.life_snapshot_url.isnot(None))
    relics = list(session.execute(stmt).scalars())
    print(f'已生成图片的文物数量: {len(relics)}')
    for relic in relics:
        print(f'  - {relic.name}: {relic.life_snapshot_url}')
"
```

Expected: 显示已生成图片的文物列表

**Step 4: Commit（如果有数据库变更）**

```bash
git add -A
git commit -m "chore: 执行历史数据生活随拍生成"
```

---

## Task 11: 最终验证和测试

**Step 1: 运行完整静态检查**

```bash
poetry run ruff check src/relic_backend/
```

Expected: 无错误

**Step 2: 启动应用测试识别流程**

```bash
poetry run uvicorn relic_backend.main:app --reload
```

使用 API 客户端测试 `/sessions/identify` 端点，验证：
- 识别成功返回
- 响应中包含 `life_snapshot_url` 字段
- 后台任务正常执行（查看日志）

**Step 3: 验证数据库更新**

识别完成后，检查数据库中对应文物的 `life_snapshot_url` 是否已更新。

**Step 4: 最终 Commit**

```bash
git add -A
git commit -m "feat: 完成文物识别后异步生成生活随拍功能"
```

---

## 注意事项

1. **环境变量**: 确保 `.env` 中配置了 `CHARABOARD_IMAGE_API_KEY`
2. **数据库迁移**: 必须先执行迁移再启动应用
3. **后台任务**: 任务在后台执行，不阻塞识别响应
4. **重试逻辑**: 失败会自动重试2次，最终失败只记录日志
5. **并发控制**: 脚本限制并发数为3，避免API限流
6. **日志监控**: 关注日志中的生成成功/失败信息

---

## 后续扩展

完成基础功能后，可以考虑：

1. 添加管理接口查看生成状态
2. 支持手动重新生成图片
3. 添加任务状态表记录生成历史
4. 支持其他类型的图片生成
