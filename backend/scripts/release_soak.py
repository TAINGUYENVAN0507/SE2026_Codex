"""Đo bộ nhớ theo báo cáo docker stats và vòng đời upload trong một stack không khởi động lại."""

import json
import time
from concurrent.futures import ThreadPoolExecutor

import httpx

from scripts import compose_samples, release_lab
from scripts.release_api import exported, ready
from scripts.release_scenarios import login


def memory_mib(value: str) -> float:
    """Đổi số đo MemUsage của Docker về MiB."""
    for unit, scale in (("GiB", 1024), ("MiB", 1), ("KiB", 1 / 1024), ("B", 1 / 2**20)):
        if value.endswith(unit):
            return round(float(value.removesuffix(unit)) * scale, 3)
    raise ValueError("Không nhận diện được đơn vị bộ nhớ")


def snapshot(project: str, previous: dict) -> dict:
    row = compose_samples.sample(project, previous)
    if row["missing"] or row["restarted"] or any(s["restarts"] for s in row["services"].values()):
        raise RuntimeError("Dịch vụ thiếu hoặc đã khởi động lại trong lúc đo")
    previous.update(row["services"])
    return {name: memory_mib(s["memory"]) for name, s in row["services"].items()}


def run(seconds: int = 180, readers: int = 4) -> dict:
    """Bốn client đọc danh sách trong khi một client gửi và xóa các cuộc họp liên tiếp."""
    if seconds < 30 or not 1 <= readers <= 20:
        raise ValueError("Cần ít nhất 30 giây và 1–20 client đọc")
    with release_lab.stack() as project, httpx.Client(base_url=release_lab.BASE, timeout=30) as c:
        login(c)
        previous = {}
        samples = []
        start = time.monotonic()
        deadline = start + seconds

        def read_lists() -> int:
            total = 0
            with httpx.Client(base_url=release_lab.BASE, timeout=15) as reader:
                login(reader)
                while time.monotonic() < deadline:
                    reader.get("/api/v1/meetings").raise_for_status()
                    total += 1
                    time.sleep(0.25)
            return total

        def write_meetings() -> int:
            completed = 0
            while time.monotonic() < deadline:
                path = ready(c)
                if not exported(c, path)["segments"]:
                    raise RuntimeError("Bản xuất thiếu transcript")
                c.delete(path).raise_for_status()
                completed += 1
            return completed

        with ThreadPoolExecutor(readers + 1) as pool:
            reads = [pool.submit(read_lists) for _ in range(readers)]
            writes = pool.submit(write_meetings)
            try:
                while time.monotonic() < deadline:
                    for future in [*reads, writes]:
                        if future.done():
                            future.result()
                    usage = snapshot(project, previous)
                    samples.append({"seconds": round(time.monotonic() - start, 1), "mib": usage})
                    time.sleep(max(0, min(5, deadline - time.monotonic())))
            finally:
                deadline = time.monotonic()
        completed = writes.result()
        counts = [future.result() for future in reads]
        if (
            not completed
            or not all(counts)
            or c.get("/api/v1/meetings").raise_for_status().json()["total"]
        ):
            raise RuntimeError("Thiếu lượt xử lý hoặc còn cuộc họp chưa dọn")
        final = snapshot(project, previous)
        samples.append({"seconds": round(time.monotonic() - start, 1), "mib": final})
        return {"duration_s": seconds, "reads": counts, "completed": completed, "samples": samples}


if __name__ == "__main__":
    print(json.dumps(run()))
