# AI Assistant — Ubiquitous Language

Shared vocabulary for `ai-service` (RAG Q&A, content generation, semantic search). Use these terms consistently in code, tickets, and conversation — if a new concept doesn't fit a term below, add it here rather than inventing a synonym.

## Core concepts

| Term | Meaning |
|---|---|
| **Asset** | A single piece of lesson content (e.g. one uploaded file/text block) owned by `course-service`. Identified by `asset_id`. Source of truth for what gets chunked and indexed. |
| **Content Chunk** | A fixed-size slice of an Asset's text, produced by `course-service` when a course is published (`ContentChunk` model, `chunk.py`). Has a `chunk_index` (position within the asset) and `chunk_text`. This is the unit that gets embedded. |
| **Embedding** | A numeric vector representation of a chunk of text or a question, produced by the embedding model (`text-embedding-3-small` by default). Embeddings are compared by cosine distance to find semantically similar content. |
| **Embedding Model** | The OpenAI model used to turn text into embeddings (`settings.embedding_model`). Distinct from the **LLM** used for answering/generating. |
| **LLM (Large Language Model)** | The chat/completion model used to classify relevance, answer questions, and generate content (`settings.llm_model`, e.g. `gpt-4o-mini`). Accessed via `ChatOpenAI`. |
| **Vector Store** | The persistence layer for chunk embeddings, queried by similarity. Currently Postgres + `pgvector` (table `ai.chunk_embeddings`); previously Qdrant. Always refer to it by this role name in docs/diagrams, not by the backing technology, since the technology is swappable. |
| **Indexing** | The process of turning a course's Content Chunks into embeddings and writing them to the Vector Store (`service/indexing.py`, `index_course()`). Triggered automatically on `course.published`, or manually via the internal indexing endpoint. |
| **Retrieval** | The process of embedding a student's question and querying the Vector Store for the most similar chunks, scoped to one course (`vector_store.search_similar`). The "R" in RAG. |
| **RAG (Retrieval-Augmented Generation)** | The overall pattern used for Q&A: retrieve relevant chunks, then ask the LLM to answer using only that retrieved context. Implemented as a LangGraph state machine in `service/qa.py`. |
| **Relevance Classification** | The LLM step that decides whether a student's question is on-topic for the course before spending a retrieval + generation call on it (`classify_question` node in `qa.py`). |
| **Source Chunk** | A chunk of course content returned alongside an answer as citation/evidence (`SourceChunk` schema) — the chunk text, lesson/module it came from, and its similarity score. |
| **Top-K** | The number of most-similar chunks retrieved for a given query (`settings.retrieval_top_k`, default 5). |
| **Generation Type** | The kind of instructor-facing content the generation endpoint produces: `summary`, `quiz`, or `objectives` (`_VALID_TYPES` in `api/generate.py`). Each maps to its own system prompt in `service/generate.py`. |
| **AI Interaction** | A logged record of a student's use of the assistant — currently only `interaction_type="qa"` — persisted to `ai.ai_interactions` and used for analytics (`models/interaction.py`, `AIInteraction`). |

## Indexing pipeline (course → searchable chunks)

1. **Course Published** — `course-service` publishes a course and emits the `course.published` event (constant `COURSE_PUBLISHED`) after chunking its content into Content Chunks.
2. **Indexing Consumer** — `ai-service` consumes `course.published` (`clients/indexing_consumer.py`) and calls **Indexing** for that course.
3. **Fetch Chunks** — `course_client.get_chunks_by_course()` pulls the course's Content Chunks from `course-service`'s internal API.
4. **Embed** — the Embedding Model turns each chunk's text into an Embedding, in batches (`_BATCH_SIZE`).
5. **Upsert** — embeddings are written to the Vector Store keyed by a deterministic id (`uuid5(asset_id:chunk_index)`), so re-indexing a course updates rather than duplicates rows.

Manual re-indexing (e.g. for backfills) is available via the internal-only `POST /internal/ai/courses/{course_id}/index` endpoint (`api/internal.py`).

## Q&A pipeline (question → answer)

1. Student calls `POST /ai/courses/{course_id}/ask` (`api/qa.py`) with a question.
2. **Relevance Classification** decides if the question is on-topic.
3. If relevant, **Retrieval** fetches the Top-K most similar chunks for that course.
4. The LLM generates an answer grounded only in the retrieved Source Chunks.
5. The exchange is recorded as an **AI Interaction** and published as `ai.interaction.logged` (constant `AI_INTERACTION_LOGGED`) for analytics.

## Content generation pipeline (instructor tooling)

`POST /ai/courses/{course_id}/generate/{generation_type}` streams LLM output token-by-token over SSE (`stream_generation` in `service/generate.py`). Unlike Q&A, this path does **not** use the Vector Store — it pulls the course's chunks directly and (optionally) filters them to one module before building the prompt context. Restricted to instructor/admin roles (`require_instructor_or_admin`).

## Roles & access

| Term | Meaning |
|---|---|
| **Current User** | The authenticated caller, derived from `X-User-Id`/`X-User-Role` headers set by the gateway (`core/auth.py`, `CurrentUser`). |
| **Role** | One of `student`, `instructor`, `admin` (`UserRole`). Q&A is open to any authenticated user; content generation requires `instructor` or `admin`. |

## Cross-service naming to stay consistent with

- **`asset_id`** — always refers to `course-service`'s `Content` id, never to a chunk or embedding id.
- **`course_id`** — scopes both Retrieval (filter) and indexing (partition key in the Vector Store).
- **`chunk_index`** — position of a chunk within its asset; combined with `asset_id` it forms the stable identity of a chunk across re-indexing.
- **`lesson_id` / `module_id`** — carried through from a chunk's metadata so answers and generated content can be traced back to where in the course they came from.
