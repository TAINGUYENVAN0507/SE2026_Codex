"""Thu số liệu container của project thử nghiệm, không lưu biến môi trường hoặc log."""

import json
import subprocess
import time


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True, timeout=12)


def resources(project):
    ids = docker("ps", "--filter", f"label=com.docker.compose.project={project}", "-q").split()
    if not ids:
        return {}
    descriptor = '{{index .Config.Labels "com.docker.compose.service"}} '
    descriptor += "{{.Id}} {{.Image}} {{.RestartCount}}"
    info = docker("inspect", "--format", descriptor, *ids)
    stats = docker("stats", "--no-stream", "--no-trunc", "--format", "{{json .}}", *ids)
    values = {s["ID"]: s for s in map(json.loads, stats.splitlines())}
    result = {}
    for line in info.splitlines():
        service, cid, image, restarts = line.split()
        item = values.get(cid)
        if item and item["CPUPerc"] != "--":
            result[service] = dict(
                instance=cid,
                image=image,
                restarts=int(restarts),
                cpu_pct=float(item["CPUPerc"].rstrip("%")),
                memory=item["MemUsage"].split("/")[0].strip(),
            )
    return result


def sample(project, previous):
    try:
        data = resources(project)
    except (subprocess.SubprocessError, ValueError, KeyError):
        data = {}
    missing = sorted({"api", "worker", "db"} - data.keys())
    changed = [
        s
        for s in data.keys() & previous.keys()
        if any(data[s][k] != previous[s][k] for k in ("instance", "restarts"))
    ]
    return dict(time=time.time(), services=data, missing=missing, restarted=sorted(changed))


def connections(conn, run_id):
    """Một kết nối quan sát riêng, loại chính nó khỏi số đếm."""
    count, active, limit = conn.execute("""
        SELECT count(*),count(*) FILTER (WHERE state='active'),
               current_setting('max_connections')::int
        FROM pg_stat_activity WHERE backend_type='client backend' AND pid<>pg_backend_pid()
    """).fetchone()
    return dict(
        run_id=run_id,
        time=time.time(),
        connections=count,
        active=active,
        remaining=limit - count - 1,
    )
