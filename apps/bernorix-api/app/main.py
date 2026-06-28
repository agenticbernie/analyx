from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers import analysis_router, health_router, models_router, papers_router

app = FastAPI(
    title="Bernorix Agent API",
    version="0.1.0",
    description="AI-native statistical analysis engine. "
    "All math is executed natively via numpy/scipy — never by an LLM.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(analysis_router)
app.include_router(health_router, prefix="/api/v1")
app.include_router(models_router)
app.include_router(papers_router)
