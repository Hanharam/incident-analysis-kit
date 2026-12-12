"""가상 관객. 서버 응답 속도와 상관없이 일정한 속도로 요청을 보낸다.

기본은 초당 좌석 조회 8건, 선점 2건이다. 선점의 10%는 이미 잡힌 좌석을 고르고, 6%는 두 명이 같은 좌석을
동시에 고른다. 성공하면 바로 결제한다. 좌석 5,000개로 약 45분 동안 매진되지 않는다.
"""

import asyncio
import os
import random
import time
from collections import Counter

import httpx

VIEWS_PER_SECOND = float(os.environ.get("VIEWS_PER_SECOND", 8))
HOLDS_PER_SECOND = float(os.environ.get("HOLDS_PER_SECOND", 2))
TAKEN_SEAT_RATIO = 0.10
RIVAL_RATIO = 0.06
TOTAL_SEATS = 5000

available: set[int] = set()
taken: list[int] = []
results: Counter[str] = Counter()


async def view(client: httpx.AsyncClient) -> None:
    response = await client.get("/seats", params={"offset": random.randrange(TOTAL_SEATS - 50)})
    results[f"view {response.status_code}"] += 1
    if response.status_code == 200:
        seats = response.json()
        available.update(s["id"] for s in seats if s["status"] == "available")
        if not taken:
            taken.extend(s["id"] for s in seats if s["status"] != "available")


async def book(client: httpx.AsyncClient) -> None:
    if taken and (not available or random.random() < TAKEN_SEAT_RATIO):
        await hold_and_pay(client, random.choice(taken))
    elif available:
        seat_id = available.pop()
        people = 2 if random.random() < RIVAL_RATIO else 1
        await asyncio.gather(*(hold_and_pay(client, seat_id) for _ in range(people)))


async def hold_and_pay(client: httpx.AsyncClient, seat_id: int) -> None:
    response = await client.post(f"/seats/{seat_id}/hold")
    results[f"hold {response.status_code}"] += 1
    if response.status_code != 201:
        return
    taken.append(seat_id)
    response = await client.post(f"/reservations/{response.json()['reservation_id']}/pay")
    results[f"pay {response.status_code}"] += 1


async def repeat(action, client: httpx.AsyncClient, per_second: float, tasks: set) -> None:
    async def run() -> None:
        try:
            await action(client)
        except httpx.HTTPError as exc:
            results[f"{action.__name__} {type(exc).__name__}"] += 1

    next_at = time.monotonic()
    while True:
        task = asyncio.create_task(run())
        tasks.add(task)
        task.add_done_callback(tasks.discard)
        next_at += random.uniform(0.7, 1.3) / per_second
        await asyncio.sleep(max(0, next_at - time.monotonic()))


async def report() -> None:
    while True:
        await asyncio.sleep(10)
        print(dict(sorted(results.items())), flush=True)
        results.clear()


async def main() -> None:
    limits = httpx.Limits(max_connections=1000)
    tasks: set = set()
    async with httpx.AsyncClient(base_url=os.environ["API_URL"], timeout=15, limits=limits) as client:
        await asyncio.gather(
            repeat(view, client, VIEWS_PER_SECOND, tasks),
            repeat(book, client, HOLDS_PER_SECOND, tasks),
            report(),
        )


asyncio.run(main())
