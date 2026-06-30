import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv(
        "DATABASE_URL", "postgresql://smartcourse:smartcourse@postgres-ai:5432/ai_db"
    )
    kafka_bootstrap_servers: str = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:29092")
    kafka_ai_group_id: str = os.getenv("KAFKA_AI_GROUP_ID", "ai-service")
    redis_url: str = os.getenv("REDIS_URL", "redis://redis:6379/4")
    qdrant_url: str = os.getenv("QDRANT_URL", "http://qdrant:6333")
    qdrant_collection: str = os.getenv("QDRANT_COLLECTION", "course_chunks")
    qdrant_vector_size: int = int(os.getenv("QDRANT_VECTOR_SIZE", "1536"))
    course_service_url: str = os.getenv("COURSE_SERVICE_URL", "http://course-service:8002")
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    embedding_model: str = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")
    llm_model: str = os.getenv("LLM_MODEL", "gpt-4o-mini")
    retrieval_top_k: int = int(os.getenv("RETRIEVAL_TOP_K", "5"))


settings = Settings()
