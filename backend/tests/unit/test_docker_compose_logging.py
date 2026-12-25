"""Kiểm thử giới hạn kích thước log cho toàn bộ services trong docker-compose.yml.

Thuộc AD-018, BE-16.
Mọi container (db, api, worker, web) phải có cấu hình logging:
- driver: "json-file"
- max-size: "10m"
- max-file: "3"

Đảm bảo log container được xoay vòng theo kích thước tệp (30MB tối đa),
không tăng trưởng vô hạn trên đĩa và không phụ thuộc chu kỳ 28 ngày.
"""

from pathlib import Path

import pytest
import yaml

from app.core.config import Settings


def test_compose_api_processes_fit_postgres_connection_limit() -> None:
    """Cấu hình API mặc định đạt số process đã đo mà không vượt giới hạn Postgres."""
    compose_path = Path(__file__).resolve().parents[3] / "docker-compose.yml"
    compose_data = yaml.safe_load(compose_path.read_text(encoding="utf-8"))
    api_env = compose_data["services"]["api"]["environment"]
    settings = Settings(
        _env_file=None,
        DEBUG=False,
        API_WORKERS=int(api_env["API_WORKERS"]),
        API_MAX_INFLIGHT=int(api_env["API_MAX_INFLIGHT"]),
    )
    assert (settings.API_WORKERS, settings.API_MAX_INFLIGHT) == (4, 20)
    assert (
        settings.API_WORKERS * settings.API_MAX_INFLIGHT + settings.DB_RESERVED_CONNECTIONS
        <= settings.POSTGRES_MAX_CONNECTIONS
    )


@pytest.mark.parametrize("name", ["docker-compose.yml", "docker-compose.prod.yml"])
def test_postgres_is_not_the_first_process_of_its_container(name: str) -> None:
    """Máy chậm làm healthcheck quá giờ, `pg_isready` mồ côi thoát với mã 2. Nếu Postgres là PID 1,
    nó nhận tiến trình này về, tưởng một kết nối bị sập và khởi động lại (gặp ngày 2026-12-25)."""
    path = Path(__file__).resolve().parents[3] / name
    assert yaml.safe_load(path.read_text(encoding="utf-8"))["services"]["db"].get("init") is True


def test_all_compose_services_have_bounded_json_logging() -> None:
    """Tất cả service trong docker-compose.yml phải có logging json-file giới hạn dung lượng."""
    compose_path = Path(__file__).resolve().parents[3] / "docker-compose.yml"
    assert compose_path.exists(), f"Không tìm thấy file {compose_path}"

    with compose_path.open("r", encoding="utf-8") as f:
        compose_data = yaml.safe_load(f)

    assert "services" in compose_data, "docker-compose.yml phải chứa khóa 'services'"
    services = compose_data["services"]
    assert len(services) >= 4, (
        "docker-compose.yml phải chứa ít nhất 4 services (db, api, worker, web)"
    )

    for service_name, config in services.items():
        assert "logging" in config, f"Service '{service_name}' thiếu cấu hình 'logging'"
        logging_cfg = config["logging"]
        driver = logging_cfg.get("driver")
        assert driver == "json-file", (
            f"Service '{service_name}' phải dùng logging driver 'json-file', nhận: {driver}"
        )
        options = logging_cfg.get("options", {})
        max_size = options.get("max-size")
        assert max_size == "10m", (
            f"Service '{service_name}' phải có max-size là '10m', nhận: {max_size}"
        )
        max_file = options.get("max-file")
        assert max_file == "3", (
            f"Service '{service_name}' phải có max-file là '3', nhận: {max_file}"
        )
