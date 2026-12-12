"""가짜 결제사. 외부 서비스 역할이므로 계측하지 않는다."""

import asyncio
import random
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.database import Database
from app.internal import demo


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    demo.start(Database(get_settings()), on_deploy=lambda: None)
    yield
    demo.stop()


app = FastAPI(lifespan=lifespan)


@app.get("/healthz")
async def healthz():
    return {"ok": True}


@app.post("/v1/charges")
async def charge(request: Request):
    scenario = demo.current().scenario
    key = request.headers.get("authorization", "").removeprefix("Bearer ")
    # 장애 5: 결제 키가 만료됐다
    if key != get_settings().payment_api_key or scenario == 5:
        return JSONResponse({"error": "API key is no longer valid"}, status_code=401)
    # 장애 3: 결제사가 느려졌다
    if scenario == 3:
        delay = random.uniform(3, 6)
    # 평소에도 50건 중 1건쯤은 느리다
    elif random.random() < 0.02:
        delay = random.uniform(1.1, 1.6)
    else:
        delay = random.uniform(0.08, 0.15)
    await asyncio.sleep(delay)
    return {"charge_id": uuid.uuid4().hex, "status": "approved"}
