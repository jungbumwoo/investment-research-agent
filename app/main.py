import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from starlette.concurrency import run_in_threadpool

from app.api import analyses, market, watchlist
from app.config import database_url
from app.jobs.executor import SampleExecutor
from app.repositories.analysis import ResearchRepository


@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.basicConfig()
    logging.getLogger("app.jobs").setLevel(logging.INFO)
    engine = create_engine(database_url(), pool_pre_ping=True)
    try:
        repository = ResearchRepository(sessionmaker(engine))
        await run_in_threadpool(repository.fail_interrupted)
        app.state.repository = repository
        app.state.executor = SampleExecutor(repository)
        yield
    finally:
        await run_in_threadpool(engine.dispose)


app = FastAPI(lifespan=lifespan)
app.include_router(analyses.router)
app.include_router(market.router)
app.include_router(watchlist.router)
