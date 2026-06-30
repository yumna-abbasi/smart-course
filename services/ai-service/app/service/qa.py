import logging
from typing import Annotated, TypedDict

from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import StateGraph, END

from app.core.config import settings
from app.core.vector_store import search_similar
from app.schemas.ai import AskResponse, SourceChunk

logger = logging.getLogger(__name__)

_RELEVANCE_SYSTEM = (
    "You are a relevance classifier. Given a student question and a course context, "
    "respond with exactly 'yes' if the question is related to the course material, "
    "or 'no' if it is off-topic. No other output."
)

_ANSWER_SYSTEM = (
    "You are a helpful learning assistant for an online course platform. "
    "Answer the student's question using only the provided course content excerpts. "
    "If the excerpts do not contain enough information, say so honestly. "
    "Be concise and educational."
)


class QAState(TypedDict):
    question: str
    course_id: str
    is_relevant: bool | None
    retrieved_chunks: list[dict]
    answer: str
    sources: list[dict]


def _llm() -> ChatOpenAI:
    return ChatOpenAI(model=settings.llm_model, openai_api_key=settings.openai_api_key, temperature=0)


def _embeddings() -> OpenAIEmbeddings:
    return OpenAIEmbeddings(model=settings.embedding_model, openai_api_key=settings.openai_api_key)


def classify_question(state: QAState) -> dict:
    response = _llm().invoke([
        SystemMessage(content=_RELEVANCE_SYSTEM),
        HumanMessage(content=f"Question: {state['question']}"),
    ])
    is_relevant = "yes" in response.content.strip().lower()
    return {"is_relevant": is_relevant}


def retrieve_chunks(state: QAState) -> dict:
    query_vector = _embeddings().embed_query(state["question"])
    chunks = search_similar(query_vector, state["course_id"])
    return {"retrieved_chunks": chunks}


def generate_answer(state: QAState) -> dict:
    if not state.get("is_relevant"):
        return {
            "answer": (
                "Your question doesn't seem to be related to this course's content. "
                "Please ask something specific to the course material."
            ),
            "sources": [],
        }

    chunks = state.get("retrieved_chunks", [])
    if not chunks:
        return {
            "answer": "I couldn't find relevant content in this course to answer your question.",
            "sources": [],
        }

    context = "\n\n---\n\n".join(
        f"[Excerpt {i + 1}]: {c['chunk_text']}" for i, c in enumerate(chunks)
    )
    response = _llm().invoke([
        SystemMessage(content=_ANSWER_SYSTEM),
        HumanMessage(content=f"Course excerpts:\n{context}\n\nStudent question: {state['question']}"),
    ])
    return {
        "answer": response.content,
        "sources": chunks,
    }


def _route_after_classify(state: QAState) -> str:
    return "retrieve_chunks" if state.get("is_relevant") else "generate_answer"


def _build_qa_graph() -> StateGraph:
    graph = StateGraph(QAState)
    graph.add_node("classify_question", classify_question)
    graph.add_node("retrieve_chunks", retrieve_chunks)
    graph.add_node("generate_answer", generate_answer)

    graph.set_entry_point("classify_question")
    graph.add_conditional_edges("classify_question", _route_after_classify)
    graph.add_edge("retrieve_chunks", "generate_answer")
    graph.add_edge("generate_answer", END)

    return graph.compile()


_qa_graph = _build_qa_graph()


def answer_question(course_id: str, question: str) -> AskResponse:
    result = _qa_graph.invoke({
        "question": question,
        "course_id": course_id,
        "is_relevant": None,
        "retrieved_chunks": [],
        "answer": "",
        "sources": [],
    })
    sources = [
        SourceChunk(
            chunk_text=c["chunk_text"],
            lesson_id=c.get("lesson_id"),
            module_id=c.get("module_id"),
            score=c.get("score", 0.0),
        )
        for c in result.get("sources", [])
    ]
    return AskResponse(answer=result["answer"], sources=sources)
