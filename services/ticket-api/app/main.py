"""티켓 예매 API: 좌석 조회, 선점, 결제."""

import os
import time
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from opentelemetry import metrics
from psycopg_pool import PoolTimeout

from app import db, demo, telemetry
from app.telemetry import logger

SLOW_PAYMENT_SECONDS = 1.0

payment_client = httpx.Client(base_url=os.environ["PAYMENT_URL"], timeout=10)
payment_duration = metrics.get_meter("ticket-api").create_histogram(
    "payment_duration",
    unit="s",
    description="결제사 응답 시간",
    explicit_bucket_boundaries_advisory=[0.05, 0.1, 0.15, 0.2, 0.3, 0.5, 1, 2, 3, 5, 10],
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    demo.start()
    db.pool.open(wait=True, timeout=15)
    logger.info("서비스 시작", extra={"feature": "startup"})
    yield
    demo.stop()
    db.pool.close()
    payment_client.close()
    telemetry.shutdown()


app = FastAPI(title="ticket-api", lifespan=lifespan)
telemetry.setup(app)


@app.exception_handler(PoolTimeout)
def pool_timeout(request: Request, exc: PoolTimeout):
    feature = getattr(request.scope.get("route"), "name", "unknown")
    logger.error("DB 연결을 얻지 못함: %s", exc, extra={"feature": feature})
    return JSONResponse({"detail": "일시적으로 처리할 수 없습니다"}, status_code=503)


@app.get("/healthz")
async def healthz():
    return {"ok": True}


@app.get("/seats")
def list_seats(offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100)):
    with db.connection() as conn:
        rows = conn.execute(
            "SELECT id, seat_no, status FROM seats WHERE id > %s ORDER BY id LIMIT %s", (offset, limit)
        ).fetchall()
    return [{"id": r[0], "seat_no": r[1], "status": r[2]} for r in rows]


@app.post("/seats/{seat_id}/hold", status_code=201)
def hold_seat(seat_id: int):
    conn = db.acquire()
    leaked = False
    try:
        held = conn.execute(
            "UPDATE seats SET status = 'held' WHERE id = %s AND status = 'available' RETURNING id", (seat_id,)
        ).fetchone()
        if held:
            reservation_id = conn.execute(
                "INSERT INTO reservations (seat_id) VALUES (%s) RETURNING id", (seat_id,)
            ).fetchone()[0]
            return {"reservation_id": reservation_id, "seat_id": seat_id}

        logger.info("이미 선점된 좌석 요청: seat_id=%s", seat_id, extra={"feature": "hold_seat"})
        if demo.current().scenario == 1:
            # 장애 1: 새 버전의 이 경로는 빌린 연결을 돌려주지 않는다
            leaked = True
        raise HTTPException(409, "이미 선점된 좌석입니다")
    finally:
        if not leaked:
            db.release(conn)


@app.post("/reservations/{reservation_id}/pay")
def pay(reservation_id: int):
    with db.connection() as conn:
        row = conn.execute(
            "SELECT seat_id FROM reservations WHERE id = %s AND status = 'pending'", (reservation_id,)
        ).fetchone()
    if not row:
        raise HTTPException(404, "결제할 예매가 없습니다")

    # 결제사를 기다리는 동안에는 DB 연결을 잡고 있지 않는다
    approved = _charge(reservation_id)

    with db.connection() as conn, conn.transaction():
        conn.execute(
            "UPDATE reservations SET status = %s WHERE id = %s", ("paid" if approved else "failed", reservation_id)
        )
        conn.execute(
            "UPDATE seats SET status = %s WHERE id = %s", ("sold" if approved else "available", row[0])
        )
    if not approved:
        raise HTTPException(502, "결제에 실패했습니다")
    return {"reservation_id": reservation_id, "status": "paid"}


def _charge(reservation_id: int) -> bool:
    started = time.monotonic()
    outcome = "error"
    try:
        response = payment_client.post("/v1/charges", json={"reservation_id": reservation_id})
        outcome = str(response.status_code)
        response.raise_for_status()
        return True
    except httpx.HTTPError as exc:
        logger.error("결제 실패: %s", exc, extra={"feature": "pay"})
        return False
    finally:
        elapsed = time.monotonic() - started
        payment_duration.record(elapsed, {"outcome": outcome})
        if elapsed > SLOW_PAYMENT_SECONDS:
            logger.warning("결제사 응답 지연: %.2f초", elapsed, extra={"feature": "pay"})
