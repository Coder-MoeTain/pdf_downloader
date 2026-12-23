"""SQLAlchemy ORM models for the paper library."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.mysql import LONGTEXT as MYSQL_LONGTEXT
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.utils.time import utc_now

# SQLite TEXT is unbounded. MySQL TEXT is 64KB — too small for abstracts / extracted PDFs.
LongText = Text().with_variant(MYSQL_LONGTEXT(), "mysql")


class Base(DeclarativeBase):
    pass


class Provider(Base):
    __tablename__ = "providers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_used: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    request_count: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)


class Author(Base):
    __tablename__ = "authors"
    __table_args__ = (Index("ix_authors_normalized_name", "normalized_name", mysql_length=255),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(LongText, nullable=False)
    normalized_name: Mapped[str] = mapped_column(LongText, default="")
    affiliations: Mapped[str | None] = mapped_column(LongText, nullable=True)
    orcid: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)

    papers: Mapped[list[PaperAuthor]] = relationship(back_populates="author")


class Paper(Base):
    __tablename__ = "papers"
    __table_args__ = (
        Index("ix_papers_doi", "doi"),
        Index("ix_papers_pmid", "pmid"),
        Index("ix_papers_arxiv", "arxiv_id"),
        Index("ix_papers_norm_title", "normalized_title", mysql_length=255),
        Index("ix_papers_status", "status"),
        Index("ix_papers_year", "publication_year"),
        Index("ix_papers_source", "source"),
        Index("ix_papers_relevance_id", "relevance_score", "id"),
        Index("ix_papers_work_type", "work_type"),
        Index("ix_papers_category", "category"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(LongText, nullable=False)
    normalized_title: Mapped[str] = mapped_column(LongText, default="")
    abstract: Mapped[str | None] = mapped_column(LongText, nullable=True)
    doi: Mapped[str | None] = mapped_column(String(255), nullable=True)
    pmid: Mapped[str | None] = mapped_column(String(32), nullable=True)
    pmcid: Mapped[str | None] = mapped_column(String(32), nullable=True)
    arxiv_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    openalex_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    semantic_scholar_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    publication_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    publication_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    journal: Mapped[str | None] = mapped_column(String(512), nullable=True)
    conference: Mapped[str | None] = mapped_column(String(512), nullable=True)
    volume: Mapped[str | None] = mapped_column(String(64), nullable=True)
    issue: Mapped[str | None] = mapped_column(String(64), nullable=True)
    pages: Mapped[str | None] = mapped_column(String(64), nullable=True)
    publisher: Mapped[str | None] = mapped_column(String(255), nullable=True)
    citation_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reference_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    keywords: Mapped[str | None] = mapped_column(LongText, nullable=True)
    research_fields: Mapped[str | None] = mapped_column(LongText, nullable=True)
    url: Mapped[str | None] = mapped_column(LongText, nullable=True)
    pdf_url: Mapped[str | None] = mapped_column(LongText, nullable=True)
    open_access: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    license: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source: Mapped[str | None] = mapped_column(String(64), nullable=True)
    metadata_sources: Mapped[str | None] = mapped_column(LongText, nullable=True)
    relevance_score: Mapped[float] = mapped_column(Float, default=0.0)
    user_rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="FOUND")
    work_type: Mapped[str] = mapped_column(String(16), default="article")
    cover_url: Mapped[str | None] = mapped_column(LongText, nullable=True)
    cover_path: Mapped[str | None] = mapped_column(LongText, nullable=True)
    category: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now)

    authors: Mapped[list[PaperAuthor]] = relationship(back_populates="paper", cascade="all, delete-orphan")
    downloads: Mapped[list[Download]] = relationship(back_populates="paper", cascade="all, delete-orphan")
    identifiers: Mapped[list[PaperIdentifier]] = relationship(back_populates="paper", cascade="all, delete-orphan")


class PaperIdentifier(Base):
    __tablename__ = "paper_identifiers"
    __table_args__ = (UniqueConstraint("scheme", "normalized_value", name="uq_paper_identifier"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    paper_id: Mapped[int] = mapped_column(ForeignKey("papers.id"), nullable=False, index=True)
    scheme: Mapped[str] = mapped_column(String(32), nullable=False)
    value: Mapped[str] = mapped_column(String(512), nullable=False)
    normalized_value: Mapped[str] = mapped_column(String(512), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)

    paper: Mapped[Paper] = relationship(back_populates="identifiers")


class PaperAuthor(Base):
    __tablename__ = "paper_authors"
    __table_args__ = (UniqueConstraint("paper_id", "author_id", "position", name="uq_paper_author_pos"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    paper_id: Mapped[int] = mapped_column(ForeignKey("papers.id"), nullable=False)
    author_id: Mapped[int] = mapped_column(ForeignKey("authors.id"), nullable=False)
    position: Mapped[int] = mapped_column(Integer, default=0)

    paper: Mapped[Paper] = relationship(back_populates="authors")
    author: Mapped[Author] = relationship(back_populates="papers")


class SearchQuery(Base):
    __tablename__ = "search_queries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    original_query: Mapped[str] = mapped_column(Text, nullable=False)
    expanded_queries: Mapped[str | None] = mapped_column(Text, nullable=True)
    filters_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="running")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    user: Mapped[User | None] = relationship()
    results: Mapped[list[SearchResult]] = relationship(back_populates="search", cascade="all, delete-orphan")


class SearchJob(Base):
    __tablename__ = "search_jobs"
    __table_args__ = (Index("ix_search_jobs_user_status", "user_id", "status"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    query: Mapped[str] = mapped_column(Text, nullable=False)
    filters_json: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    search_query_id: Mapped[int | None] = mapped_column(ForeignKey("search_queries.id"), nullable=True)
    papers_found: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pdfs_downloaded: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pdfs_failed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    user: Mapped[User | None] = relationship()
    search_query: Mapped[SearchQuery | None] = relationship()


class CrawlJob(Base):
    __tablename__ = "crawl_jobs"
    __table_args__ = (Index("ix_crawl_jobs_user_status", "user_id", "status"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    filters_json: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    papers_found: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pdfs_downloaded: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pdfs_failed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    records_seen: Mapped[int | None] = mapped_column(Integer, nullable=True)
    skipped_existing: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    user: Mapped[User | None] = relationship()


class SearchResult(Base):
    __tablename__ = "search_results"
    __table_args__ = (UniqueConstraint("search_query_id", "paper_id", name="uq_search_paper"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    search_query_id: Mapped[int] = mapped_column(ForeignKey("search_queries.id"), nullable=False)
    paper_id: Mapped[int] = mapped_column(ForeignKey("papers.id"), nullable=False)
    rank: Mapped[int] = mapped_column(Integer, default=0)
    relevance_score: Mapped[float] = mapped_column(Float, default=0.0)

    search: Mapped[SearchQuery] = relationship(back_populates="results")
    paper: Mapped[Paper] = relationship()


class Download(Base):
    __tablename__ = "downloads"
    __table_args__ = (
        Index("ix_downloads_sha256", "sha256"),
        Index("ix_downloads_paper_status", "paper_id", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    paper_id: Mapped[int] = mapped_column(ForeignKey("papers.id"), nullable=False)
    pdf_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    local_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    file_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="FOUND")
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    downloaded_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    downloaded_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    paper: Mapped[Paper] = relationship(back_populates="downloads")
    downloaded_by: Mapped[User | None] = relationship()


class LmsExport(Base):
    """Tracks papers already copied into the sibling Library Management System."""

    __tablename__ = "lms_exports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    paper_id: Mapped[int] = mapped_column(Integer, unique=True, nullable=False, index=True)
    ebook_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="imported")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    synced_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    google_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), default="")
    picture: Mapped[str | None] = mapped_column(Text, nullable=True)
    password_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    role: Mapped[str] = mapped_column(String(16), default="user")
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    last_login_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, default=utc_now)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class ElibrarySsoTicket(Base):
    """One-time e-library member tickets. A jti can open Cyber Scholar only once."""

    __tablename__ = "elibrary_sso_tickets"

    jti: Mapped[str] = mapped_column(String(64), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)


class UsageEvent(Base):
    __tablename__ = "usage_events"
    __table_args__ = (Index("ix_usage_events_created", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    user_label: Mapped[str] = mapped_column(String(255), default="")
    action: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    detail: Mapped[str] = mapped_column(Text, default="")
    path: Mapped[str] = mapped_column(String(255), default="")
    ip: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)

    user: Mapped[User | None] = relationship()


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_logs_created", "created_at"), Index("ix_audit_logs_action", "action"))

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    target_type: Mapped[str] = mapped_column(String(64), default="")
    target_id: Mapped[str] = mapped_column(String(128), default="")
    ip: Mapped[str] = mapped_column(String(64), default="")
    result: Mapped[str] = mapped_column(String(32), default="success")
    metadata_json: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)

    actor: Mapped[User | None] = relationship()


class PaperFulltext(Base):
    __tablename__ = "paper_fulltext"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    paper_id: Mapped[int] = mapped_column(ForeignKey("papers.id"), unique=True, nullable=False)
    content: Mapped[str] = mapped_column(LongText, default="")
    indexed_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class CfpCall(Base):
    """Cached call-for-papers entries (e.g. WikiCFP)."""

    __tablename__ = "cfp_calls"
    __table_args__ = (
        Index("ix_cfp_calls_deadline", "deadline"),
        Index("ix_cfp_calls_fetched_at", "fetched_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    external_id: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="")
    url: Mapped[str] = mapped_column(Text, nullable=False)
    website_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    image_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    deadline: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    event_start: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    event_end: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    categories: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String(32), default="wikicfp")
    deadline_source: Mapped[str] = mapped_column(String(64), default="wikicfp")
    deadline_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    deadline_confidence: Mapped[str] = mapped_column(String(16), default="estimated")
    official_website: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class GithubRepo(Base):
    """Cached top GitHub repositories for a research category."""

    __tablename__ = "github_repos"
    __table_args__ = (
        UniqueConstraint("category", "full_name", name="uq_github_repo_cat_name"),
        Index("ix_github_repos_category_rank", "category", "rank"),
        Index("ix_github_repos_fetched_at", "fetched_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    html_url: Mapped[str] = mapped_column(Text, nullable=False)
    homepage: Mapped[str | None] = mapped_column(Text, nullable=True)
    language: Mapped[str | None] = mapped_column(String(64), nullable=True)
    stars: Mapped[int] = mapped_column(Integer, default=0)
    forks: Mapped[int] = mapped_column(Integer, default=0)
    rank: Mapped[int] = mapped_column(Integer, default=1)
    topics: Mapped[str | None] = mapped_column(Text, nullable=True)
    owner_login: Mapped[str | None] = mapped_column(String(255), nullable=True)
    owner_avatar_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class UserPaper(Base):
    """Per-user library metadata. Never store private notes globally on Paper."""

    __tablename__ = "user_papers"
    __table_args__ = (UniqueConstraint("user_id", "paper_id", name="uq_user_paper"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    paper_id: Mapped[int] = mapped_column(ForeignKey("papers.id"), nullable=False, index=True)
    rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    tags: Mapped[str | None] = mapped_column(Text, nullable=True)
    reading_status: Mapped[str] = mapped_column(String(16), default="unread")
    bookmarked: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now)


class Collection(Base):
    __tablename__ = "collections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    slug: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)

    papers: Mapped[list[CollectionPaper]] = relationship(back_populates="collection", cascade="all, delete-orphan")


class CollectionPaper(Base):
    __tablename__ = "collection_papers"
    __table_args__ = (UniqueConstraint("collection_id", "paper_id", name="uq_collection_paper"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    collection_id: Mapped[int] = mapped_column(ForeignKey("collections.id"), nullable=False)
    paper_id: Mapped[int] = mapped_column(ForeignKey("papers.id"), nullable=False)
    added_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)

    collection: Mapped[Collection] = relationship(back_populates="papers")


class SavedSearch(Base):
    __tablename__ = "saved_searches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    query: Mapped[str] = mapped_column(Text, nullable=False)
    filters_json: Mapped[str] = mapped_column(Text, default="{}")
    alert_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
