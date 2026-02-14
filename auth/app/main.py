from contextlib import asynccontextmanager

from fastapi import FastAPI

from auth.app.db.database import engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await engine.dispose()


app = FastAPI(title="Auth Service", version="0.1.0", lifespan=lifespan)


@app.get("/health")
async def health_check():
    return {"status": "healthy"}
