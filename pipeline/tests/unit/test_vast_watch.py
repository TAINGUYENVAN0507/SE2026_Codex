"""`scripts/vast_watch.py`: tìm máy đang thuê trên vast.ai rồi ghi địa chỉ cho worker."""

import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "vast_watch.py"
spec = importlib.util.spec_from_file_location("vast_watch", SCRIPT)
vast_watch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vast_watch)

IMAGE = "docker.io/nhom/meeting-inference:latest"
OLD, NEW = "https://cu-a-b.trycloudflare.com", "https://moi-c-d.trycloudflare.com"


class Vast:
    """vast.ai giả: danh sách máy, log từng máy, và các địa chỉ đang trả lời."""

    def __init__(self, monkeypatch, instances=(), logs=None, alive=()):
        self.instances, self.logs, self.alive, self.calls = list(instances), logs or {}, alive, []
        monkeypatch.setattr(vast_watch, "vastai", self.run)
        monkeypatch.setattr(vast_watch, "ready", lambda url: url in self.alive)

    def run(self, *args):
        self.calls.append(args)
        if args[0] == "show":
            return None if self.instances == [None] else json.dumps(self.instances)
        return self.logs.get(int(args[1]), "")


def machine(id, status="running", image=IMAGE, start=0.0):
    return {"id": id, "actual_status": status, "image_uuid": image, "start_date": start}


def test_rented_machine_is_connected_once_its_models_are_ready(monkeypatch):
    log = f"INFERENCE_URL={OLD}\nTunnel đã đóng, mở lại sau 5 giây\nINFERENCE_URL={NEW}\nChép dòng"
    vast = Vast(monkeypatch, [machine(7)], {7: log})
    assert vast_watch.find_url("") == ""  # còn đang nạp model
    vast.alive = (NEW,)
    assert vast_watch.find_url("") == NEW


def test_a_working_address_is_kept_without_asking_vast_again(monkeypatch):
    vast = Vast(monkeypatch, alive=(OLD,))
    assert vast_watch.find_url(OLD) == OLD
    assert vast.calls == []


def test_destroyed_machine_is_disconnected(monkeypatch):
    Vast(monkeypatch)
    assert vast_watch.find_url(OLD) == ""


def test_replacement_machine_takes_over(monkeypatch):
    machines = [machine(1, start=1.0), machine(2, start=2.0)]
    logs = {1: f"INFERENCE_URL={OLD}", 2: f"INFERENCE_URL={NEW}"}
    Vast(monkeypatch, machines, logs, alive=(OLD, NEW))
    assert vast_watch.find_url("") == NEW  # máy thuê sau cùng


@pytest.mark.parametrize(
    "other",
    [machine(1, status="loading"), machine(1, image="docker.io/ai-do/khac:latest")],
)
def test_other_machines_are_ignored(monkeypatch, other):
    """Âm thanh cuộc họp chỉ được gửi tới máy chạy image của nhóm."""
    Vast(monkeypatch, [other], {1: f"INFERENCE_URL={NEW}"}, alive=(NEW,))
    assert vast_watch.find_url("") == ""


def test_only_tunnel_addresses_are_accepted(monkeypatch):
    bad = "https://ke-xau.example"
    Vast(monkeypatch, [machine(1)], {1: f"INFERENCE_URL={bad}"}, alive=(bad,))
    assert vast_watch.find_url("") == ""


def test_vast_being_unreachable_is_not_an_error(monkeypatch):
    Vast(monkeypatch, [None])
    assert vast_watch.find_url("") == ""


def test_address_file_changes_only_when_the_address_does(monkeypatch, tmp_path, capsys):
    path = tmp_path / "inference_url"
    found = iter([NEW, NEW, ""])
    monkeypatch.setattr(vast_watch, "find_url", lambda current: next(found))
    current = vast_watch.step(path, "")
    assert (current, path.read_text(encoding="utf-8")) == (NEW, NEW)
    vast_watch.step(path, vast_watch.step(path, current))
    assert path.read_text(encoding="utf-8") == ""
    assert len(capsys.readouterr().out.splitlines()) == 2
