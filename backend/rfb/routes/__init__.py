"""FastAPI route package."""

from .chat import router as chat_router
from .generated import router as generated_router
from .imports import router as imports_router
from .library import router as library_router
from .voice import router as voice_router

__all__ = [
    "chat_router",
    "generated_router",
    "imports_router",
    "library_router",
    "voice_router",
]
