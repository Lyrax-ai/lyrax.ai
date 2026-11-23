from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Index, Integer, JSON, String

from database import Base


class VerificationEvidence(Base):
    __tablename__ = "verification_evidence"

    id = Column(Integer, primary_key=True, index=True)

    # Deliberately no foreign key: evidence must survive agent deletion.
    evaluation_id = Column(String(100), nullable=False, unique=True, index=True)
    agent_id = Column(Integer, nullable=False, index=True)

    evaluated_at = Column(String(50), nullable=False)
    status = Column(String(30), nullable=False)

    agent_snapshot = Column(JSON, nullable=False)
    report = Column(JSON, nullable=False)

    evaluator_version = Column(String(30), nullable=False)
    test_suite_version = Column(String(50), nullable=False)
    evidence_hash = Column(String(64), nullable=False, unique=True)

    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (
        Index("ix_evidence_agent_evaluated", "agent_id", "evaluated_at"),
    )
