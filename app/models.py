"""Database tables. See data-model.md in specs/001-user-accounts."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Index, LargeBinary, Text, func, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    type_annotation_map = {
        str: Text,
        bytes: LargeBinary,
        datetime: DateTime(timezone=True),
    }


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    username: Mapped[str]
    email: Mapped[str]
    display_name: Mapped[str]
    password_hash: Mapped[str]
    is_admin: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    created_at: Mapped[datetime]

    __table_args__ = (
        Index("uq_accounts_username_lower", text("lower(username)"), unique=True),
        Index("uq_accounts_email_lower", text("lower(email)"), unique=True),
        # Only admin rows are in this index, so there can be at most one.
        Index(
            "uq_accounts_single_admin", "is_admin", unique=True, postgresql_where=text("is_admin")
        ),
    )


class AccountCreationToken(Base):
    __tablename__ = "account_creation_tokens"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    token_hash: Mapped[bytes] = mapped_column(unique=True)
    created_at: Mapped[datetime]
    # Empty until the token is used.
    used_by_account_id: Mapped[UUID | None] = mapped_column(ForeignKey("accounts.id"), unique=True)


class Login(Base):
    """One account being logged in on one device."""

    __tablename__ = "logins"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    account_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"), index=True)
    token_hash: Mapped[bytes] = mapped_column(unique=True)
    last_used_at: Mapped[datetime]


class LoginFailures(Base):
    """Failed logins in a row for one username, which may not belong to any account."""

    __tablename__ = "login_failures"

    username_hash: Mapped[bytes] = mapped_column(primary_key=True)
    failure_count: Mapped[int] = mapped_column(default=0, server_default=text("0"))
    blocked_until: Mapped[datetime | None]
