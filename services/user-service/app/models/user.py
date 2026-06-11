import uuid

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

_SCHEMA = "users"


class BaseProfile(Base):
    __tablename__ = "base_profiles"
    __table_args__ = {"schema": _SCHEMA}

    # Cross-service reference to auth.identities.id — intentionally no FK constraint.
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    avatar_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[DateTime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    updated_at: Mapped[DateTime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    student_profile: Mapped["StudentProfile | None"] = relationship(
        back_populates="base", cascade="all, delete-orphan", uselist=False
    )
    instructor_profile: Mapped["InstructorProfile | None"] = relationship(
        back_populates="base", cascade="all, delete-orphan", uselist=False
    )
    admin_profile: Mapped["AdminProfile | None"] = relationship(
        back_populates="base", cascade="all, delete-orphan", uselist=False
    )

    @property
    def role(self) -> str | None:
        if self.student_profile is not None:
            return "student"
        if self.instructor_profile is not None:
            return "instructor"
        if self.admin_profile is not None:
            return "admin"
        return None


class StudentProfile(Base):
    __tablename__ = "student_profiles"
    __table_args__ = {"schema": _SCHEMA}

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{_SCHEMA}.base_profiles.user_id", ondelete="CASCADE"),
        primary_key=True,
    )
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)
    learning_goals: Mapped[str | None] = mapped_column(Text, nullable=True)

    base: Mapped[BaseProfile] = relationship(back_populates="student_profile")


class InstructorProfile(Base):
    __tablename__ = "instructor_profiles"
    __table_args__ = {"schema": _SCHEMA}

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{_SCHEMA}.base_profiles.user_id", ondelete="CASCADE"),
        primary_key=True,
    )
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    expertise_areas: Mapped[str | None] = mapped_column(Text, nullable=True)
    linkedin_url: Mapped[str | None] = mapped_column(String(512), nullable=True)

    base: Mapped[BaseProfile] = relationship(back_populates="instructor_profile")


class AdminProfile(Base):
    __tablename__ = "admin_profiles"
    __table_args__ = {"schema": _SCHEMA}

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(f"{_SCHEMA}.base_profiles.user_id", ondelete="CASCADE"),
        primary_key=True,
    )
    department: Mapped[str | None] = mapped_column(String(255), nullable=True)

    base: Mapped[BaseProfile] = relationship(back_populates="admin_profile")
