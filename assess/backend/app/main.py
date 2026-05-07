from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.routers import tasks, annotation, review, judgers, configs, contexts, templates

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="LLM Assessment System API"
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
    tasks.router,
    prefix=f"{settings.API_V1_STR}/tasks",
    tags=["tasks"]
)

app.include_router(
    annotation.router,
    prefix=f"{settings.API_V1_STR}/annotation",
    tags=["annotation"]
)

app.include_router(
    review.router,
    prefix=f"{settings.API_V1_STR}/review",
    tags=["review"]
)

app.include_router(
    judgers.router,
    prefix=f"{settings.API_V1_STR}/judgers",
    tags=["judgers"]
)

app.include_router(
    configs.router,
    prefix=f"{settings.API_V1_STR}/configs",
    tags=["configs"]
)

app.include_router(
    contexts.router,
    prefix=f"{settings.API_V1_STR}/contexts",
    tags=["contexts"]
)

app.include_router(
    templates.router,
    prefix=f"{settings.API_V1_STR}/templates",
    tags=["templates"]
)


@app.get("/")
def read_root():
    return {
        "message": "Welcome to LLM Assessment System API",
        "version": settings.VERSION,
        "docs": "/docs"
    }


@app.get("/health")
def health_check():
    return {"status": "healthy"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=(settings.ENV == "dev")
    )
