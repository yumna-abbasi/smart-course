from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Certificate


def get_by_number(db: Session, certificate_number: str) -> Certificate | None:
    return db.scalar(select(Certificate).where(Certificate.certificate_number == certificate_number))


def create(
    db: Session,
    enrollment_id: UUID,
    user_id: UUID,
    course_id: UUID,
    certificate_number: str,
    s3_key: str,
    s3_url: str,
) -> Certificate:
    cert = Certificate(
        enrollment_id=enrollment_id,
        user_id=user_id,
        course_id=course_id,
        certificate_number=certificate_number,
        s3_key=s3_key,
        s3_url=s3_url,
    )
    db.add(cert)
    db.commit()
    return cert
