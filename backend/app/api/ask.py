import logging
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.services.answer import AnswerResult, QuizExplanationResult
from app.services.chat_model import ModelError

logger = logging.getLogger(__name__)
router = APIRouter(tags=["教材答疑"])


class AskRequest(BaseModel):
    question: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=300),
        Field(examples=["什么是氨基酸的等电点，等电点时净电荷是多少？"]),
    ]


QuizText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class ExplainRequest(BaseModel):
    question: QuizText
    type: Literal["single", "multiple", "judge"]
    options: dict[QuizText, QuizText] = Field(min_length=2, max_length=26)
    correct: list[QuizText] = Field(min_length=1, max_length=26)

    @model_validator(mode="after")
    def matching_answers(self) -> "ExplainRequest":
        if any(key not in self.options for key in self.correct):
            raise ValueError("题库答案须与选项匹配。")
        return self


@router.post(
    "/ask",
    summary="教材答疑",
    description="从本地教材索引检索依据，根据服务配置返回模拟回答或模型生成的回答及出处。",
    responses={
        502: {"description": "生成模型请求失败或返回格式错误"},
        503: {"description": "教材检索暂不可用"},
        504: {"description": "生成模型响应超时"},
    },
)
def ask(payload: AskRequest, request: Request) -> AnswerResult:
    try:
        return request.app.state.ask_service.answer(payload.question)
    except ModelError as exc:
        logger.warning("教材答疑生成失败。%s", exc)
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from None
    except (OSError, RuntimeError, ValueError):
        logger.exception("教材检索失败")
        raise HTTPException(status_code=503, detail="教材检索暂不可用。") from None


@router.post("/explain", summary="题库 AI 解析")
def explain(payload: ExplainRequest, request: Request) -> QuizExplanationResult:
    try:
        return request.app.state.ask_service.explain_quiz(
            payload.question, payload.options, payload.correct, payload.type
        )
    except ModelError as exc:
        logger.warning("题库解析生成失败。%s", exc)
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from None
    except (OSError, RuntimeError, ValueError):
        logger.exception("题库解析检索失败")
        raise HTTPException(status_code=503, detail="教材检索暂不可用。") from None
