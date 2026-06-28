from .agent import router as agent_router
from .analysis import router as analysis_router
from .health import router as health_router
from .models import router as models_router
from .papers import router as papers_router

__all__ = [
    "agent_router",
    "analysis_router",
    "health_router",
    "models_router",
    "papers_router",
]
