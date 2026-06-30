import logging
from collections.abc import AsyncGenerator

from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage

from app.clients.course_client import get_chunks_by_course
from app.core.config import settings

logger = logging.getLogger(__name__)

_PROMPTS: dict[str, str] = {
    "summary": (
        "You are an expert course content writer. "
        "Based on the provided course material, write a clear, concise summary "
        "that captures the key concepts and learning outcomes. "
        "Use plain language suitable for students."
    ),
    "quiz": (
        "You are an expert educator. Based on the provided course material, "
        "generate {num_questions} multiple-choice quiz questions. "
        "For each question provide 4 options (A-D) and mark the correct answer. "
        "Cover a range of topics from the material."
    ),
    "objectives": (
        "You are an expert instructional designer. Based on the provided course material, "
        "write clear, measurable learning objectives using Bloom's taxonomy action verbs. "
        "Format each objective on a new line starting with a bullet point."
    ),
}


def _llm() -> ChatOpenAI:
    return ChatOpenAI(
        model=settings.llm_model,
        openai_api_key=settings.openai_api_key,
        temperature=0.7,
        streaming=True,
    )


def _build_content_context(chunks: list[dict], module_id: str | None) -> str:
    filtered = [
        c for c in chunks
        if module_id is None or (c.get("chunk_metadata") or {}).get("module_id") == module_id
    ]
    if not filtered:
        filtered = chunks
    return "\n\n---\n\n".join(
        f"[Section {i + 1}]: {c['chunk_text']}" for i, c in enumerate(filtered[:20])
    )


async def stream_generation(
    course_id: str,
    generation_type: str,
    module_id: str | None = None,
    num_questions: int = 5,
) -> AsyncGenerator[str, None]:
    chunks = get_chunks_by_course(course_id)
    if not chunks:
        yield "No course content available to generate from."
        return

    context = _build_content_context(chunks, module_id)
    system_prompt = _PROMPTS.get(generation_type, _PROMPTS["summary"]).format(
        num_questions=num_questions
    )

    llm = _llm()
    async for token in llm.astream([
        SystemMessage(content=system_prompt),
        HumanMessage(content=f"Course material:\n\n{context}"),
    ]):
        yield token.content
