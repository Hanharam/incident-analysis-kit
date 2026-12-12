"""가짜 결제사. 외부 서비스 역할이므로 계측하지 않는다."""

import asyncio
import random
import uuid

from fastapi import FastAPI

app = FastAPI()


@app.get("/healthz")
async def healthz():
    return {"ok": True}


@app.post("/v1/charges")
async def charge():
    # 평소에도 50건 중 1건쯤은 느리다
    slow = random.random() < 0.02
    await asyncio.sleep(random.uniform(1.1, 1.6) if slow else random.uniform(0.08, 0.15))
    return {"charge_id": uuid.uuid4().hex, "status": "approved"}
