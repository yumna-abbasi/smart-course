import io
import logging

import boto3
import pypdf
from docx import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.clients.course_client import create_chunks, get_content_version, mark_content_processed
from app.core.config import settings
from app.worker.celery_app import celery_app

logger = logging.getLogger(__name__)

_PDF_MIME_TYPE = "application/pdf"
_DOCX_MIME_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _s3_client():
    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint_url,
        aws_access_key_id=settings.s3_access_key_id,
        aws_secret_access_key=settings.s3_secret_access_key,
        region_name=settings.s3_region,
    )


def _download_bytes(s3_bucket: str, s3_key: str) -> bytes:
    obj = _s3_client().get_object(Bucket=s3_bucket, Key=s3_key)
    return obj["Body"].read()


def _extract_text(content_bytes: bytes, mime_type: str | None) -> str:
    mime = (mime_type or "").lower()
    if mime == _PDF_MIME_TYPE:
        reader = pypdf.PdfReader(io.BytesIO(content_bytes))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    if mime == _DOCX_MIME_TYPE:
        doc = Document(io.BytesIO(content_bytes))
        return "\n".join(para.text for para in doc.paragraphs)
    return content_bytes.decode("utf-8", errors="replace")


def _split_into_chunks(text: str) -> list[str]:
    splitter = RecursiveCharacterTextSplitter(chunk_size=1500, chunk_overlap=150)
    return splitter.split_text(text)


def _process_asset(
    course_id: str,
    lesson_id: str,
    module_id: str,
    asset_id: str,
    s3_bucket: str,
    s3_key: str,
    mime_type: str | None,
) -> int:
    """Extract, chunk, and persist one asset's content. Returns chunks indexed.

    create_chunks() replaces any existing chunks for this asset_id, so calling
    this again for the same asset (retry, or a post-publish content edit) is safe.
    """
    raw_bytes = _download_bytes(s3_bucket, s3_key)
    text = _extract_text(raw_bytes, mime_type)
    chunk_texts = _split_into_chunks(text)
    if not chunk_texts:
        return 0

    chunks_payload = [
        {
            "asset_id": asset_id,
            "chunk_index": idx,
            "chunk_text": chunk,
            "chunk_metadata": {
                "lesson_id": lesson_id,
                "module_id": module_id,
                "course_id": course_id,
            },
        }
        for idx, chunk in enumerate(chunk_texts)
    ]
    create_chunks(course_id, chunks_payload)
    return len(chunk_texts)


@celery_app.task(name="process_course_content", bind=True, max_retries=3, default_retry_delay=30)
def process_course_content(self, course_id: str, content_version_id: str) -> dict:
    try:
        version = get_content_version(content_version_id)
        snapshot = version.get("content_snapshot", {})

        for module in snapshot.get("modules", []):
            for lesson in module.get("lessons", []):
                lesson_id = lesson["id"]
                for content_item in lesson.get("contents", []):
                    asset_id = content_item["id"]
                    try:
                        count = _process_asset(
                            course_id,
                            lesson_id,
                            module["id"],
                            asset_id,
                            content_item["s3_bucket"],
                            content_item["s3_key"],
                            content_item.get("mime_type"),
                        )
                    except Exception:
                        logger.exception(
                            "Text extraction failed: asset_id=%s s3_key=%s",
                            asset_id,
                            content_item["s3_key"],
                        )
                        continue
                    logger.info("Indexed %d chunks for asset_id=%s", count, asset_id)

        result = mark_content_processed(content_version_id)
        logger.info(
            "Content processing complete: course_id=%s version=%s",
            course_id,
            content_version_id,
        )
        return result
    except Exception as exc:
        logger.exception("Content processing failed for course_id=%s", course_id)
        raise self.retry(exc=exc)


@celery_app.task(name="reprocess_asset", bind=True, max_retries=3, default_retry_delay=30)
def reprocess_asset(
    self,
    course_id: str,
    lesson_id: str,
    module_id: str,
    asset_id: str,
    s3_bucket: str,
    s3_key: str,
    mime_type: str | None,
) -> dict:
    try:
        count = _process_asset(course_id, lesson_id, module_id, asset_id, s3_bucket, s3_key, mime_type)
        logger.info("Reprocessed asset_id=%s: %d chunks", asset_id, count)
        return {"asset_id": asset_id, "chunks_indexed": count}
    except Exception as exc:
        logger.exception("Reprocessing failed for asset_id=%s", asset_id)
        raise self.retry(exc=exc)
