import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from starlette.concurrency import run_in_threadpool
from uvicorn.logging import AccessFormatter, DefaultFormatter

from app.api import analyses, market, watchlist
from app.config import database_url
from app.jobs.executor import AnalysisExecutor
from app.repositories.analysis import ResearchRepository
from app.web import routes as web


def configure_logging() -> None:
    """앱과 uvicorn의 모든 로그에 출력 시각을 붙인다."""
    logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("app").setLevel(logging.INFO)
    # uvicorn은 자체 핸들러를 쓰므로 basicConfig의 형식이 적용되지 않는다.
    formatters = {
        "uvicorn": DefaultFormatter("%(asctime)s %(levelprefix)s %(message)s"),
        "uvicorn.access": AccessFormatter(
            '%(asctime)s %(levelprefix)s %(client_addr)s - "%(request_line)s" %(status_code)s'
        ),
    }
    for name, formatter in formatters.items():
        for handler in logging.getLogger(name).handlers:
            handler.setFormatter(formatter)


configure_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    engine = create_engine(database_url(), pool_pre_ping=True)
    try:
        repository = ResearchRepository(sessionmaker(engine))
        await run_in_threadpool(repository.fail_interrupted)
        app.state.repository = repository
        app.state.executor = AnalysisExecutor(repository)
        yield
    finally:
        await run_in_threadpool(engine.dispose)


app = FastAPI(lifespan=lifespan)
app.include_router(analyses.router)
app.include_router(market.router)
app.include_router(watchlist.router)
app.include_router(web.router)
app.mount("/static", StaticFiles(directory=web.STATIC_DIR), name="static")
