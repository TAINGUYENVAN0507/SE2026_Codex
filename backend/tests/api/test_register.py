"""Kiểm thử API tự đăng ký tài khoản: tạo user, vào phiên ngay, công tắc tắt."""

import uuid
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1 import auth as auth_api
from app.core.config import Settings, get_settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.models.user import User
from app.db.session import get_db
from app.main import create_app

URL = "/api/v1/auth/register"
PASSWORD = "MatKhau_123!"


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    """SQLite in-memory chỉ có bảng users, chưa có tài khoản nào."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine, tables=[User.__table__])
    session = sessionmaker(autocommit=False, autoflush=False, bind=engine)()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def _client(db_session: Session, **settings: object) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_settings] = lambda: Settings(**settings)
    return TestClient(app)


@pytest.fixture
def client(db_session: Session) -> Generator[TestClient, None, None]:
    with _client(db_session) as c:
        yield c


def _body(**changes: object) -> dict[str, object]:
    return {
        "email": "ban@example.com",
        "display_name": "Nguyễn Văn Bạn",
        "password": PASSWORD,
        **changes,
    }


def _count(db: Session) -> int:
    return db.execute(select(func.count()).select_from(User)).scalar_one()


def _login(client: TestClient, email: str, password: str = PASSWORD) -> int:
    client.cookies.clear()
    return client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    ).status_code


def test_register_creates_account_and_signs_in(client: TestClient, db_session: Session) -> None:
    """Đăng ký trả 201, đặt cookie HttpOnly và vào thẳng phiên của tài khoản mới."""
    response = client.post(URL, json=_body())
    assert response.status_code == 201
    assert response.json()["user"]["email"] == "ban@example.com"
    assert response.json()["user"]["display_name"] == "Nguyễn Văn Bạn"
    cookie = response.headers["set-cookie"].lower()
    assert "session_token=" in cookie and "httponly" in cookie and "samesite=lax" in cookie
    assert f"max-age={get_settings().JWT_EXPIRE_MINUTES * 60};" in cookie

    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["id"] == response.json()["user"]["id"]

    stored = db_session.execute(select(User)).scalar_one()
    assert PASSWORD not in stored.password_hash
    assert _login(client, "ban@example.com") == 200


def test_register_ignores_email_case_and_outer_spaces(client: TestClient) -> None:
    """Email lưu chữ thường; đăng nhập gõ kiểu nào cũng vào được."""
    response = client.post(URL, json=_body(email="  Ban@Example.COM ", display_name="  Bạn  "))
    assert response.status_code == 201
    assert response.json()["user"]["email"] == "ban@example.com"
    assert response.json()["user"]["display_name"] == "Bạn"
    assert _login(client, "ban@example.com") == 200
    assert _login(client, "BAN@example.com") == 200


def test_register_keeps_password_spaces(client: TestClient) -> None:
    """Khoảng trắng trong mật khẩu được giữ nguyên, không cắt âm thầm."""
    password = "  mật khẩu dài  "
    assert client.post(URL, json=_body(password=password)).status_code == 201
    assert _login(client, "ban@example.com", password) == 200
    assert _login(client, "ban@example.com", password.strip()) == 401


@pytest.mark.parametrize("email", ["ban@example.com", "BAN@example.com"])
def test_register_rejects_taken_email(client: TestClient, db_session: Session, email: str) -> None:
    """Email đã có thì 409, không tạo thêm và không đổi mật khẩu cũ."""
    assert client.post(URL, json=_body()).status_code == 201
    client.cookies.clear()
    response = client.post(URL, json=_body(email=email, password="MatKhau_Khac"))
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "EMAIL_ALREADY_REGISTERED"
    assert "set-cookie" not in response.headers
    assert _count(db_session) == 1
    assert _login(client, "ban@example.com") == 200


def test_register_race_returns_409(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Hai yêu cầu cùng qua bước kiểm tra: ràng buộc unique chặn yêu cầu sau, không trả 500."""
    assert client.post(URL, json=_body()).status_code == 201
    monkeypatch.setattr(auth_api, "_email_taken", lambda db, email: False)
    response = client.post(URL, json=_body())
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "EMAIL_ALREADY_REGISTERED"
    assert _count(db_session) == 1


def test_register_disabled(db_session: Session) -> None:
    """Tắt công tắc: 403, không tạo tài khoản, /config báo cho giao diện biết."""
    with _client(db_session, ALLOW_REGISTRATION=False) as client:
        response = client.post(URL, json=_body())
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "REGISTRATION_DISABLED"
        assert client.get("/api/v1/config").json()["registration_enabled"] is False
    assert _count(db_session) == 0


def test_registration_enabled_by_default(client: TestClient) -> None:
    assert client.get("/api/v1/config").json()["registration_enabled"] is True


@pytest.mark.parametrize(
    "changes",
    [
        {"password": "ngan_7k"},
        {"password": "x" * 129},
        {"email": "khong-phai-email"},
        {"email": "a b@example.com"},
        {"email": "a@" + "b" * 250 + ".com"},
        {"display_name": "   "},
        {"display_name": "x" * 101},
        {"is_admin": True},
    ],
)
def test_register_validation_never_echoes_input(
    client: TestClient, db_session: Session, changes: dict[str, object]
) -> None:
    """Dữ liệu sai: 422, không tạo tài khoản, phản hồi không chứa mật khẩu đã nhập."""
    body = _body(**changes)
    response = client.post(URL, json=body)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert str(body["password"]) not in response.text
    assert _count(db_session) == 0


def test_missing_field_does_not_echo_password(client: TestClient) -> None:
    """Thiếu trường: Pydantic báo lỗi kèm cả body, trong đó có mật khẩu."""
    for url in (URL, "/api/v1/auth/login"):
        response = client.post(url, json={"password": PASSWORD})
        assert response.status_code == 422
        assert PASSWORD not in response.text


def test_login_still_works_for_existing_mixed_case_email(
    client: TestClient, db_session: Session
) -> None:
    """Tài khoản tạo bằng lệnh trước đây có thể có chữ hoa trong email."""
    db_session.add(
        User(
            id=str(uuid.uuid4()),
            email="Cu@Example.com",
            display_name="Tài khoản cũ",
            password_hash=hash_password(PASSWORD),
        )
    )
    db_session.commit()
    assert _login(client, "Cu@Example.com") == 200
    assert client.post(URL, json=_body(email="cu@example.com")).status_code == 409
