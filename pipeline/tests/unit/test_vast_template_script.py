"""`scripts/vast_template.sh`: tạo template vast.ai riêng tư chạy entrypoint của image suy luận.

Dùng một `vastai` giả ghi lại tham số, không gọi vast.ai thật.
"""

import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "vast_template.sh"
IMAGE = "docker.io/someone/meeting-inference:latest"


@pytest.fixture
def fake_vastai(tmp_path: Path) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "args.txt"
    fake = bin_dir / "vastai"
    fake.write_text(f'#!/bin/sh\nprintf "%s\\n" "$@" > "{log}"\necho "created id 42"\n')
    fake.chmod(0o755)
    return log


def run(*args: str, path: str, **env: str) -> subprocess.CompletedProcess[str]:
    clean = {k: v for k, v in os.environ.items() if not k.startswith("VAST_")}
    return subprocess.run(
        ["bash", str(SCRIPT), *args],
        capture_output=True,
        text=True,
        env={**clean, "PATH": path, **env},
        check=False,
    )


def with_fake(tmp_path: Path) -> str:
    return f"{tmp_path / 'bin'}:{os.environ['PATH']}"


def option(args: list[str], name: str) -> str:
    return args[args.index(name) + 1]


def test_creates_a_private_entrypoint_template(fake_vastai, tmp_path):
    result = run(IMAGE, path=with_fake(tmp_path))

    assert result.returncode == 0, result.stderr
    args = fake_vastai.read_text().splitlines()
    assert args[:2] == ["create", "template"]
    assert option(args, "--name") == "meeting-inference"
    assert option(args, "--image") == IMAGE
    assert option(args, "--env") == "-e TUNNEL=1"
    assert option(args, "--disk_space") == "40"
    # Không --ssh/--jupyter: vast chạy ENTRYPOINT của image. Không --public: template riêng tư.
    assert not {"--ssh", "--jupyter", "--public", "--direct"} & set(args)
    search = option(args, "--search_params")
    for part in ("num_gpus=1", "gpu_ram>=8", "cuda_vers>=12.6", "datacenter=True"):
        assert part in search.split()
    assert "RTX_5090" in search
    assert "docker ENTRYPOINT" in result.stdout


def test_overrides_and_community_hosts(fake_vastai, tmp_path):
    result = run(
        IMAGE,
        path=with_fake(tmp_path),
        VAST_TEMPLATE_NAME="infer-test",
        VAST_DISK_GB="60",
        VAST_DATACENTER_ONLY="0",
    )

    assert result.returncode == 0, result.stderr
    args = fake_vastai.read_text().splitlines()
    assert option(args, "--name") == "infer-test"
    assert option(args, "--disk_space") == "60"
    assert "datacenter=True" not in option(args, "--search_params")


def test_dry_run_prints_without_calling_vastai(fake_vastai, tmp_path):
    result = run("--dry-run", IMAGE, path=with_fake(tmp_path))

    assert result.returncode == 0, result.stderr
    assert not fake_vastai.exists()
    assert "create template" in result.stdout


@pytest.mark.parametrize(
    "args",
    [(), ("bad image",), ("-e",), (IMAGE, "extra")],
)
def test_rejects_bad_arguments(fake_vastai, tmp_path, args):
    result = run(*args, path=with_fake(tmp_path))

    assert result.returncode == 2
    assert not fake_vastai.exists()


def test_rejects_a_non_numeric_disk_size(fake_vastai, tmp_path):
    result = run(IMAGE, path=with_fake(tmp_path), VAST_DISK_GB="40; rm -rf /")

    assert result.returncode == 2
    assert not fake_vastai.exists()


def test_explains_how_to_install_the_cli(tmp_path):
    result = run(IMAGE, path="/usr/bin:/bin")

    assert result.returncode == 1
    assert "pip install vastai" in result.stderr
