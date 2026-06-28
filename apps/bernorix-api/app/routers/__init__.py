from .analysis import router as analysis_router
from .health import router as health_router
from .models import router as models_router

__all__ = ["analysis_router", "health_router", "models_router"]
