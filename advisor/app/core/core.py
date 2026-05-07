from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from app.core.config import settings


engine = create_async_engine(settings.DATABASE_URL, pool_pre_ping=True, echo=False)
# engine = create_async_engine(settings.DATABASE_URL, pool_pre_ping=True, echo=settings.ECHO_SQL)
AsyncSessionLocal = async_sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

async def get_db() -> AsyncSession:
    async with AsyncSessionLocal() as db:
        try:
            yield db
        finally:
            await db.close()

