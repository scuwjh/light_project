"""为数据库中未生成图片的文物批量生成生活随拍"""

import asyncio
import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import select

from relic_backend.config import load_settings
from relic_backend.db.models import RelicProfileRecord
from relic_backend.db.repositories.catalog_repository import CatalogRepository
from relic_backend.db.session import create_session_factory, create_sqlite_engine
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

            except Exception:
                logger.exception("异常: %s", relic.name)
                if attempt < max_retries:
                    await asyncio.sleep(5)
                    continue
                return (relic.relic_id, False, "Unknown error")

        return (relic.relic_id, False, "Max retries exceeded")


async def main():
    # 加载配置
    settings = load_settings()

    # 使用 image api key，如果没有则使用普通 api key
    image_api_key = settings.charaboard_image_api_key or settings.charaboard_api_key
    if not image_api_key:
        logger.error("错误: 未配置 CHARABOARD_IMAGE_API_KEY 或 CHARABOARD_API_KEY")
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
        api_key=image_api_key,
        image_base_url=settings.charaboard_image_base_url,
        app_id=settings.charaboard_app_id,
        platform_id=settings.charaboard_platform_id,
        prompt_gpt_type=settings.image_prompt_gpt_type,
        timeout=300.0,
    )

    # 创建数据库连接
    database_url = os.getenv("DATABASE_URL", "sqlite+pysqlite:///./relic_backend.db")
    engine = create_sqlite_engine(database_url)
    session_factory = create_session_factory(engine)
    catalog_repo = CatalogRepository(session_factory=session_factory)

    # 查询未生成图片的文物
    with session_factory() as session:

        stmt = select(RelicProfileRecord).where(
            RelicProfileRecord.life_snapshot_url.is_(None),
            RelicProfileRecord.is_unknown.is_(False),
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
