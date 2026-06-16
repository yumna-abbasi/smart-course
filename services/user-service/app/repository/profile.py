from uuid import UUID

from sqlalchemy.orm import Session

from app.models import AdminProfile, BaseProfile, InstructorProfile, StudentProfile


def get_by_id(db: Session, user_id: UUID) -> BaseProfile | None:
    return db.get(BaseProfile, user_id)


def create(db: Session, user_id: UUID, email: str, role: str) -> BaseProfile:
    profile = BaseProfile(user_id=user_id, email=email, full_name="")
    db.add(profile)

    if role == "student":
        db.add(StudentProfile(user_id=user_id))
    elif role == "instructor":
        db.add(InstructorProfile(user_id=user_id))
    elif role == "admin":
        db.add(AdminProfile(user_id=user_id))

    db.commit()
    db.refresh(profile)
    return profile


def update_base(db: Session, profile: BaseProfile, changes: dict) -> BaseProfile:
    for field, value in changes.items():
        setattr(profile, field, value)
    db.commit()
    db.refresh(profile)
    return profile


def update_role_profile(db: Session, profile: BaseProfile, role_fields: dict) -> BaseProfile:
    if not role_fields:
        return profile

    if profile.role == "student":
        if profile.student_profile is None:
            profile.student_profile = StudentProfile(user_id=profile.user_id)
            db.add(profile.student_profile)
        for field, value in role_fields.items():
            setattr(profile.student_profile, field, value)
    elif profile.role == "instructor":
        if profile.instructor_profile is None:
            profile.instructor_profile = InstructorProfile(user_id=profile.user_id)
            db.add(profile.instructor_profile)
        for field, value in role_fields.items():
            setattr(profile.instructor_profile, field, value)
    elif profile.role == "admin":
        if profile.admin_profile is None:
            profile.admin_profile = AdminProfile(user_id=profile.user_id)
            db.add(profile.admin_profile)
        for field, value in role_fields.items():
            setattr(profile.admin_profile, field, value)

    db.commit()
    db.refresh(profile)
    return profile


def delete(db: Session, profile: BaseProfile) -> None:
    db.delete(profile)
    db.commit()
