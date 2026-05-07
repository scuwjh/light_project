"""FastAPI application main entry point."""

import sys
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# Import routers
from api.files import router as files_router
from api.rules import router as rules_router
from api.evaluation import router as evaluation_router

# Create FastAPI app
app = FastAPI(
    title="评估管理系统 API",
    description="订单消息评估管理系统 - 后端 API",
    version="1.0.0",
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(files_router)
app.include_router(rules_router)
app.include_router(evaluation_router)


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "message": "评估管理系统 API",
        "version": "1.0.0",
        "docs": "/docs",
    }


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8150)
