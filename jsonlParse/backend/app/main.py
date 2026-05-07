from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.routers import records_router
from app.routers.badcase_trend import router as badcase_trend_router
from app.routers.field_distribution import router as field_distribution_router
from app.routers.order_check import router as order_check_router
from app.routers.filter_presets import router as filter_presets_router
from app.utils.file_metadata import file_metadata_manager
from app.utils import storage
import os

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="Order Data Analysis System API (File-based Storage)"
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, replace with specific origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(
    records_router,
    prefix=f"{settings.API_V1_STR}/records",
    tags=["records"]
)

app.include_router(
    badcase_trend_router,
    prefix=f"{settings.API_V1_STR}/analytics",
    tags=["analytics"]
)

app.include_router(
    field_distribution_router,
    prefix=f"{settings.API_V1_STR}/analytics",
    tags=["analytics"]
)

app.include_router(
    order_check_router,
    prefix=f"{settings.API_V1_STR}/analytics",
    tags=["analytics"]
)

app.include_router(
    filter_presets_router,
    prefix=f"{settings.API_V1_STR}/filter-presets",
    tags=["filter-presets"]
)


@app.on_event("startup")
async def startup_event():
    """Initialize tasks to run on application startup"""
    # Execute data migration: create metadata for existing files
    migrate_existing_files()


def migrate_existing_files():
    """Migrate existing files: scan uploads directory and create metadata for files without metadata"""
    # Ensure uploads directory exists
    if not os.path.exists(settings.UPLOAD_DIR):
        os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
        print("Created uploads directory")
        return

    # Get existing metadata
    existing_metadata = file_metadata_manager.get_all_metadata()
    existing_filenames = {meta['filename'] for meta in existing_metadata}

    # Scan uploads directory
    uploaded_files = [f for f in os.listdir(settings.UPLOAD_DIR) if os.path.isfile(os.path.join(settings.UPLOAD_DIR, f))]

    # Create metadata for files without metadata
    migrated_count = 0
    for filename in uploaded_files:
        if filename not in existing_filenames:
            file_path = os.path.join(settings.UPLOAD_DIR, filename)
            file_size = os.path.getsize(file_path)

            # Get record count from storage
            file_records = storage.get_records(
                filters={'upload_filename': filename},
                page=1,
                page_size=1,
                sort_by='id',
                sort_order='desc'
            )
            records_count = file_records['total']

            # Create metadata
            file_metadata_manager.add_file_metadata(filename, file_size, records_count)
            migrated_count += 1
            print(f"Migrated metadata for: {filename}")

    if migrated_count > 0:
        print(f"Migration complete: {migrated_count} files migrated")
    else:
        print("No files need migration")


@app.get("/")
def read_root():
    return {
        "message": "Welcome to Order Data Analysis System API",
        "version": settings.VERSION,
        "storage": "file-based",
        "docs": "/docs"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "storage": "file-based"
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=(settings.ENV == "dev")
    )
