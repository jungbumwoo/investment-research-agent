from datetime import UTC, date, datetime
from typing import Literal
from uuid import UUID, uuid4

from sqlalchemy import JSON, Date, DateTime, FetchedValue, String, select, update
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from app.domain.analysis import (
    AnalysisDetail,
    AnalysisKind,
    Market,
    AnalysisReport,
    WatchlistItem,
)


class Base(DeclarativeBase):
    pass


class AnalysisRow(Base):
    __tablename__ = "analyses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    kind: Mapped[str] = mapped_column(String(10))
    market: Mapped[str] = mapped_column(String(2))
    symbol: Mapped[str | None] = mapped_column(String(32))
    as_of: Mapped[date] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(
        DateTime().with_variant(mysql.DATETIME(fsp=6), "mysql"),
        nullable=False,
        server_default=FetchedValue(),
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime().with_variant(mysql.DATETIME(fsp=6), "mysql")
    )
    status: Mapped[str] = mapped_column(String(10))
    verification_status: Mapped[str] = mapped_column(String(12))
    execution_metadata: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    result: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    error: Mapped[str | None] = mapped_column(String(255))


class WatchlistRow(Base):
    __tablename__ = "watchlist"

    market: Mapped[str] = mapped_column(String(2), primary_key=True)
    symbol: Mapped[str] = mapped_column(String(32), primary_key=True)


class ResearchRepository:
    def __init__(self, sessions: sessionmaker) -> None:
        self.sessions = sessions

    def create(
        self, kind: AnalysisKind, market: Market, symbol: str | None, as_of: date
    ) -> UUID:
        analysis_id = uuid4()
        with self.sessions.begin() as session:
            session.add(
                AnalysisRow(
                    id=str(analysis_id),
                    kind=kind,
                    market=market,
                    symbol=symbol,
                    as_of=as_of,
                    status="queued",
                    verification_status="not_checked",
                )
            )
        return analysis_id

    def get(self, analysis_id: str) -> AnalysisDetail | None:
        with self.sessions() as session:
            row = session.get(AnalysisRow, analysis_id)
            if row is None:
                return None
            return AnalysisDetail.model_validate(row, from_attributes=True)

    def claim(self, analysis_id: UUID) -> AnalysisDetail | None:
        with self.sessions.begin() as session:
            updated = session.execute(
                update(AnalysisRow)
                .where(AnalysisRow.id == str(analysis_id), AnalysisRow.status == "queued")
                .values(status="running")
            )
            if not updated.rowcount:
                return None
            row = session.get(AnalysisRow, str(analysis_id))
            return AnalysisDetail.model_validate(row, from_attributes=True)

    def latest_market(self, market: Market) -> AnalysisDetail | None:
        query = (
            select(AnalysisRow)
            .where(
                AnalysisRow.market == market,
                AnalysisRow.kind == "market",
                AnalysisRow.status == "succeeded",
                AnalysisRow.verification_status != "failed",
            )
            .order_by(AnalysisRow.as_of.desc(), AnalysisRow.completed_at.desc(), AnalysisRow.id.desc())
            .limit(1)
        )
        with self.sessions() as session:
            row = session.scalar(query)
            return AnalysisDetail.model_validate(row, from_attributes=True) if row else None

    def reserve_evaluation(self, analysis_id: UUID, choose) -> dict:
        """실행 중인 분석의 평가 모델을 한 번 선택하고 호출 전에 커밋한다."""
        with self.sessions.begin() as session:
            row = session.scalar(select(AnalysisRow).where(
                AnalysisRow.id == str(analysis_id), AnalysisRow.status == "running"
            ).with_for_update())
            if row is None:
                raise ValueError("Analysis is no longer running")
            if row.execution_metadata is None:
                row.execution_metadata = choose()
            return row.execution_metadata

    def finish(
        self,
        analysis_id: UUID,
        *,
        status: Literal["succeeded", "failed"],
        result: AnalysisReport | None,
        error: str | None,
    ) -> None:
        with self.sessions.begin() as session:
            session.execute(
                update(AnalysisRow)
                .where(AnalysisRow.id == str(analysis_id), AnalysisRow.status == "running")
                .values(
                    status=status,
                    completed_at=datetime.now(UTC).replace(tzinfo=None),
                    result=result.model_dump(mode="json") if result is not None else None,
                    error=error,
                )
            )

    def fail_interrupted(self) -> None:
        with self.sessions.begin() as session:
            session.execute(
                update(AnalysisRow)
                .where(AnalysisRow.status.in_(("queued", "running")))
                .values(
                    status="failed", result=None, error="analysis_interrupted",
                    completed_at=datetime.now(UTC).replace(tzinfo=None),
                )
            )

    def list_watchlist(self) -> list[WatchlistItem]:
        with self.sessions() as session:
            rows = session.scalars(
                select(WatchlistRow).order_by(WatchlistRow.market, WatchlistRow.symbol)
            )
            return [WatchlistItem.model_validate(row, from_attributes=True) for row in rows]
