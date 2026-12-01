from fastapi import FastAPI

from app.api.ask import router as ask_router
from app.api.health import router as health_router
from app.core.config import Settings
from app.services.answer import AskService
from app.services.chat_model import ChatModel


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        docs_url="/docs",
        redoc_url=None,
    )
    model = ChatModel(settings) if settings.llm_mode == "llm" else None
    app.state.ask_service = AskService(settings.chroma_path, model, reference_dir=settings.reference_path)
    app.include_router(health_router)
    app.include_router(ask_router)
    return app


app = create_app()
