"""AD-018, RE-018: giới hạn số request đang xử lý để threadpool và pool DB không chặn nhau.

Đo tải 247 client (docs/evidence/load-247/diagnosis.md): mỗi request giữ một kết nối DB (qua
`get_db`) trong lúc chờ một thread của threadpool, còn các thread lại chờ kết nối. Hai bên chặn nhau
cho tới khi pool timeout (10 s) cắt, nên upload thành công mất ~61 s. Giới hạn số request đang xử lý
nhỏ hơn số thread và số kết nối thì vòng chờ này không xảy ra.
"""

import asyncio
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI

from app.core.admission import AdmissionControlMiddleware
from app.core.config import Settings


def make_app(
    *,
    max_inflight: int,
    queue_timeout_sec: float,
    sleep: float = 0.05,
    gate: asyncio.Event | None = None,
):
    """`gate`: mỗi request giữ chỗ tới khi test mở cổng, không phụ thuộc máy nhanh hay chậm."""
    app = FastAPI()
    state = {"running": 0, "peak": 0}

    @app.get("/work")
    async def work():
        state["running"] += 1
        state["peak"] = max(state["peak"], state["running"])
        try:
            await (gate.wait() if gate else asyncio.sleep(sleep))
        finally:
            state["running"] -= 1
        return {"ok": True}

    @app.get("/api/v1/health")
    async def health():
        return {"status": "ok"}

    app.add_middleware(
        AdmissionControlMiddleware,
        max_inflight=max_inflight,
        queue_timeout_sec=queue_timeout_sec,
    )
    return app, state


async def run_many(app: FastAPI, n: int, path: str = "/work") -> list[httpx.Response]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        return await asyncio.gather(*(c.get(path) for _ in range(n)))


async def occupy(c: httpx.AsyncClient, state: dict) -> asyncio.Task:
    """Gửi một request và chờ tới khi nó thật sự đang chạy."""
    task = asyncio.create_task(c.get("/work"))
    async with asyncio.timeout(10):
        while state["running"] == 0:
            await asyncio.sleep(0.005)
    return task


@pytest.mark.anyio
async def test_never_more_than_max_inflight_run_at_once_and_all_finish():
    app, state = make_app(max_inflight=3, queue_timeout_sec=5)
    responses = await run_many(app, 12)
    assert [r.status_code for r in responses] == [200] * 12
    assert state["peak"] == 3


@pytest.mark.anyio
async def test_waiting_longer_than_queue_timeout_returns_503_with_retry_after():
    gate = asyncio.Event()
    app, state = make_app(max_inflight=1, queue_timeout_sec=0.05, gate=gate)
    transport = httpx.ASGITransport(app=app)
    async with (
        asyncio.timeout(10),
        httpx.AsyncClient(transport=transport, base_url="http://t") as c,
    ):
        slow = await occupy(c, state)
        rejected, other = await asyncio.gather(c.get("/work"), c.get("/work"))
        gate.set()
        assert (await slow).status_code == 200
    assert (rejected.status_code, other.status_code) == (503, 503)
    assert rejected.json()["error"]["code"] == "SERVICE_UNAVAILABLE"
    assert rejected.headers["Retry-After"].isdigit()


@pytest.mark.anyio
async def test_health_is_not_queued_behind_busy_requests():
    app, _ = make_app(max_inflight=1, queue_timeout_sec=5, sleep=0.3)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        slow = asyncio.create_task(c.get("/work"))
        await asyncio.sleep(0.05)
        health = await asyncio.wait_for(c.get("/api/v1/health"), timeout=0.2)
        assert health.status_code == 200
        assert (await slow).status_code == 200


@pytest.mark.anyio
async def test_zero_disables_the_limit():
    app, state = make_app(max_inflight=0, queue_timeout_sec=1)
    await run_many(app, 8)
    assert state["peak"] == 8


def test_default_max_inflight_fits_threadpool_and_db_pool():
    s = Settings()
    assert 0 < s.API_MAX_INFLIGHT <= 40, "mặc định threadpool của AnyIO là 40 thread"
    assert s.API_MAX_INFLIGHT <= s.DB_POOL_SIZE + s.DB_MAX_OVERFLOW


def test_inflight_above_db_pool_is_rejected_at_startup():
    with pytest.raises(ValueError, match="API_MAX_INFLIGHT"):
        Settings(API_MAX_INFLIGHT=100, DB_POOL_SIZE=5, DB_MAX_OVERFLOW=10)


def sample(name: str) -> float:
    from prometheus_client import REGISTRY

    value = REGISTRY.get_sample_value(name)
    return 0.0 if value is None else value


@pytest.mark.anyio
async def test_rejections_and_inflight_are_exposed_as_metrics():
    """RE-018: người vận hành thấy quá tải từ /metrics, không phải đoán từ lỗi 503."""
    before = sample("api_admission_rejected_total")
    gate = asyncio.Event()
    app, state = make_app(max_inflight=1, queue_timeout_sec=0.05, gate=gate)
    transport = httpx.ASGITransport(app=app)
    async with (
        asyncio.timeout(10),
        httpx.AsyncClient(transport=transport, base_url="http://t") as c,
    ):
        slow = await occupy(c, state)
        assert sample("api_inflight_requests") == 1
        assert (await c.get("/work")).status_code == 503
        gate.set()
        assert (await slow).status_code == 200
    assert sample("api_admission_rejected_total") == before + 1
    assert sample("api_inflight_requests") == 0


def bucket(name: str, le: str, **labels: str) -> float | None:
    from prometheus_client import REGISTRY

    return REGISTRY.get_sample_value(name, {**labels, "le": le})


@pytest.mark.anyio
async def test_admission_wait_is_measured_for_admitted_requests(monkeypatch):
    """RE-018, AD-018: tách thời gian chờ ở hàng đợi khỏi thời gian xử lý.

    Ở 247 client, độ trễ upload đo phía client gộp cả hai; không tách thì không biết nên
    tăng số process (chờ nhiều) hay làm nhanh từng request (xử lý lâu).
    """
    count0 = sample("api_admission_wait_seconds_count")
    sum0 = sample("api_admission_wait_seconds_sum")
    fast0 = bucket("api_admission_wait_seconds_bucket", "0.1") or 0.0
    # Điều khiển cả thời điểm vào hàng đợi lẫn lúc nhả semaphore; tải máy không đổi số đo.
    from app.core import admission

    clock = 0.0
    started_tasks = set()
    all_started = asyncio.Event()
    entered = [asyncio.Event() for _ in range(3)]
    release = [asyncio.Event() for _ in range(3)]

    def read_clock():
        started_tasks.add(asyncio.current_task())
        if len(started_tasks) == 3:
            all_started.set()
        return clock

    monkeypatch.setattr(admission, "time", SimpleNamespace(perf_counter=read_clock))
    app = FastAPI()
    current = 0

    @app.get("/work")
    async def work():
        nonlocal current
        index = current
        current += 1
        entered[index].set()
        await release[index].wait()
        return {"ok": True}

    app.add_middleware(AdmissionControlMiddleware, max_inflight=1, queue_timeout_sec=5)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as client:
        tasks = [asyncio.create_task(client.get("/work")) for _ in range(3)]
        try:
            await asyncio.wait_for(all_started.wait(), timeout=3)
            await asyncio.wait_for(entered[0].wait(), timeout=3)
            clock = 0.2
            release[0].set()
            await asyncio.wait_for(entered[1].wait(), timeout=3)
            clock = 0.4
            release[1].set()
            await asyncio.wait_for(entered[2].wait(), timeout=3)
            release[2].set()
            responses = await asyncio.wait_for(asyncio.gather(*tasks), timeout=3)
        finally:
            for event in release:
                event.set()
            await asyncio.gather(*tasks, return_exceptions=True)
    assert [r.status_code for r in responses] == [200] * 3
    assert sample("api_admission_wait_seconds_count") == count0 + 3
    # Một request vào ngay; hai request còn lại chờ chính xác 0,2 s và 0,4 s trên đồng hồ giả.
    assert bucket("api_admission_wait_seconds_bucket", "0.1") == fast0 + 1
    assert sample("api_admission_wait_seconds_sum") - sum0 == pytest.approx(0.6)


def test_latency_targets_are_bucket_bounds():
    """AD-018 (p95 ≤ 2,0 s) và VT-018 (p95 ≤ 1,5 s): tỷ lệ request dưới mốc đọc thẳng từ bucket.

    Trước đây bucket là ..., 1.0, 2.5, ...: không trả lời được "bao nhiêu request ≤ 2,0 s".
    """
    from fastapi.testclient import TestClient

    from app.core.metrics import LATENCY_BUCKETS
    from app.main import create_app

    assert {1.5, 2.0} <= set(LATENCY_BUCKETS)
    with TestClient(create_app()) as c:
        c.get("/api/v1/config")
    for le in ("1.5", "2.0"):
        assert bucket(
            "http_request_duration_seconds_bucket", le, method="GET", route="/api/v1/config"
        )
        assert bucket("api_admission_wait_seconds_bucket", le) is not None
