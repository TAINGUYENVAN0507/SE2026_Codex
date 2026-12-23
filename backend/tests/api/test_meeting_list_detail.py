"""Kiểm thử API đọc danh sách và chi tiết cuộc họp từ DB (BE-05).

Bao gồm:
- Phân trang page, page_size, total
- Lọc theo status
- Tìm kiếm theo từ khóa q
- Owner scoping: chỉ thấy cuộc họp của chính mình
- Lấy chi tiết meeting kèm latest_job và speakers
- 404 khi meeting không tồn tại hoặc thuộc user khác (PRIV-12)
"""

import json
import uuid
from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_current_user
from app.core.security import create_access_token
from app.db.base import Base
from app.db.models.action_item import ActionItem
from app.db.models.ai_output import AIOutput
from app.db.models.group import Group, GroupMember
from app.db.models.idempotency import IdempotencyKey
from app.db.models.job import Job
from app.db.models.meeting import Meeting
from app.db.models.meeting_share import MeetingShare
from app.db.models.summary import Summary
from app.db.models.transcript import Segment, Speaker
from app.db.models.user import User
from app.db.session import get_db
from app.main import create_app
from app.worker.persister import persist_transcript


@pytest.fixture
def test_db() -> Generator[Session, None, None]:
    """Tạo database SQLite in-memory dùng chung cho test."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    tables = [
        User.__table__,
        Group.__table__,
        GroupMember.__table__,
        Meeting.__table__,
        MeetingShare.__table__,
        Summary.__table__,
        Job.__table__,
        AIOutput.__table__,
        ActionItem.__table__,
        IdempotencyKey.__table__,
        Speaker.__table__,
        Segment.__table__,
    ]
    Base.metadata.create_all(bind=engine, tables=tables)
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = session_factory()

    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine, tables=tables)
        engine.dispose()


@pytest.fixture
def user_a(test_db: Session) -> User:
    """Tạo User A."""
    user = User(
        id=str(uuid.uuid4()),
        email="user_a@example.com",
        display_name="User A",
        password_hash="mock_hash_a",
    )
    test_db.add(user)
    test_db.commit()
    return user


@pytest.fixture
def user_b(test_db: Session) -> User:
    """Tạo User B."""
    user = User(
        id=str(uuid.uuid4()),
        email="user_b@example.com",
        display_name="User B",
        password_hash="mock_hash_b",
    )
    test_db.add(user)
    test_db.commit()
    return user


@pytest.fixture
def client_a(test_db: Session, user_a: User) -> Generator[TestClient, None, None]:
    """TestClient xác thực với User A."""
    app = create_app()

    def _override_get_db() -> Generator[Session, None, None]:
        yield test_db

    def _override_current_user() -> User:
        return user_a

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_current_user] = _override_current_user

    token = create_access_token(user_a.id)
    with TestClient(app, cookies={"session_token": token}) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def client_b(test_db: Session, user_b: User) -> Generator[TestClient, None, None]:
    """TestClient xác thực với User B."""
    app = create_app()

    def _override_get_db() -> Generator[Session, None, None]:
        yield test_db

    def _override_current_user() -> User:
        return user_b

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_current_user] = _override_current_user

    token = create_access_token(user_b.id)
    with TestClient(app, cookies={"session_token": token}) as c:
        yield c
    app.dependency_overrides.clear()


def test_list_meetings_pagination(client_a: TestClient, test_db: Session, user_a: User) -> None:
    """Kiểm tra phân trang danh sách cuộc họp page, page_size và total."""
    # Tạo 15 cuộc họp cho user_a
    for i in range(15):
        m = Meeting(
            id=str(uuid.uuid4()),
            owner_id=user_a.id,
            title=f"Cuộc họp số {i:02d}",
            source="upload",
            status="queued",
            version=1,
        )
        test_db.add(m)
    test_db.commit()

    # Trang 1: lấy 10 mục
    res_p1 = client_a.get("/api/v1/meetings?page=1&page_size=10")
    assert res_p1.status_code == 200
    data_p1 = res_p1.json()
    assert data_p1["page"] == 1
    assert data_p1["page_size"] == 10
    assert data_p1["total"] == 15
    assert len(data_p1["items"]) == 10

    # Trang 2: lấy 5 mục còn lại
    res_p2 = client_a.get("/api/v1/meetings?page=2&page_size=10")
    assert res_p2.status_code == 200
    data_p2 = res_p2.json()
    assert data_p2["page"] == 2
    assert data_p2["page_size"] == 10
    assert data_p2["total"] == 15
    assert len(data_p2["items"]) == 5


def test_list_meetings_filter_status_and_search(
    client_a: TestClient,
    test_db: Session,
    user_a: User,
) -> None:
    """Kiểm tra lọc theo trạng thái status và tìm kiếm từ khóa q."""
    m1 = Meeting(
        id=str(uuid.uuid4()),
        owner_id=user_a.id,
        title="Họp thảo luận kiến trúc vi dịch vụ",
        source="upload",
        status="ready",
        version=1,
    )
    m2 = Meeting(
        id=str(uuid.uuid4()),
        owner_id=user_a.id,
        title="Họp đánh giá hiệu năng pipeline",
        source="upload",
        status="processing",
        version=1,
    )
    m3 = Meeting(
        id=str(uuid.uuid4()),
        owner_id=user_a.id,
        title="Họp sprint planning kiến trúc mới",
        source="upload",
        status="queued",
        version=1,
    )
    test_db.add_all([m1, m2, m3])
    test_db.commit()

    # Lọc theo status=ready
    res_ready = client_a.get("/api/v1/meetings?status=ready")
    assert res_ready.status_code == 200
    assert res_ready.json()["total"] == 1
    assert res_ready.json()["items"][0]["id"] == m1.id

    # Tìm kiếm theo từ khóa "kiến trúc" -> khớp m1 và m3
    res_search = client_a.get("/api/v1/meetings?q=kiến trúc")
    assert res_search.status_code == 200
    assert res_search.json()["total"] == 2
    titles = [item["title"] for item in res_search.json()["items"]]
    assert "Họp thảo luận kiến trúc vi dịch vụ" in titles
    assert "Họp sprint planning kiến trúc mới" in titles


def test_list_meetings_search_wildcard_literals_and_bounds(
    client_a: TestClient,
    test_db: Session,
    user_a: User,
) -> None:
    """Kiểm tra tìm kiếm khớp chính xác ký tự %, _, \\ và giới hạn độ dài q (BE-05, FE-04)."""
    m1 = Meeting(
        id=str(uuid.uuid4()),
        owner_id=user_a.id,
        title="Giảm 100% chi phí",
        source="upload",
        status="ready",
        version=1,
    )
    m2 = Meeting(
        id=str(uuid.uuid4()),
        owner_id=user_a.id,
        title="Họp_nhóm",
        source="upload",
        status="ready",
        version=1,
    )
    m3 = Meeting(
        id=str(uuid.uuid4()),
        owner_id=user_a.id,
        title="Họp nhóm",
        source="upload",
        status="ready",
        version=1,
    )
    m4 = Meeting(
        id=str(uuid.uuid4()),
        owner_id=user_a.id,
        title="Họp 100 người",
        source="upload",
        status="ready",
        version=1,
    )
    test_db.add_all([m1, m2, m3, m4])
    test_db.commit()

    # q=% -> chỉ ra 'Giảm 100% chi phí' (1)
    res_pct = client_a.get("/api/v1/meetings?q=%")
    assert res_pct.status_code == 200
    assert res_pct.json()["total"] == 1
    assert res_pct.json()["items"][0]["title"] == "Giảm 100% chi phí"

    # q=_ -> chỉ ra 'Họp_nhóm' (1)
    res_us = client_a.get("/api/v1/meetings?q=_")
    assert res_us.status_code == 200
    assert res_us.json()["total"] == 1
    assert res_us.json()["items"][0]["title"] == "Họp_nhóm"

    # q=100% -> chỉ ra 'Giảm 100% chi phí' (1)
    res_100pct = client_a.get("/api/v1/meetings?q=100%")
    assert res_100pct.status_code == 200
    assert res_100pct.json()["total"] == 1
    assert res_100pct.json()["items"][0]["title"] == "Giảm 100% chi phí"

    # q=\ -> 0
    res_bs = client_a.get("/api/v1/meetings?q=\\")
    assert res_bs.status_code == 200
    assert res_bs.json()["total"] == 0

    # q=100 -> 2 ('Giảm 100% chi phí' và 'Họp 100 người')
    res_100 = client_a.get("/api/v1/meetings?q=100")
    assert res_100.status_code == 200
    assert res_100.json()["total"] == 2

    # q > 200 ký tự -> 422
    res_long = client_a.get(f"/api/v1/meetings?q={'a' * 201}")
    assert res_long.status_code == 422


def test_list_meetings_combined_query_and_status_pagination(
    client_a: TestClient,
    test_db: Session,
    user_a: User,
    user_b: User,
) -> None:
    """Kiểm tra kết hợp q, status và phân trang: total và các trang khớp nhau (BE-05)."""
    # 25 cuộc họp của user_a:
    # 12 cuộc họp khớp từ khóa "Chiến lược" (5 failed, 7 ready)
    # 13 cuộc họp không khớp (status queued)
    meetings_a: list[Meeting] = []
    for i in range(5):
        meetings_a.append(
            Meeting(
                id=str(uuid.uuid4()),
                owner_id=user_a.id,
                title=f"Họp Chiến lược Q{i + 1} Thất bại",
                source="upload",
                status="failed",
                version=1,
            )
        )
    for i in range(7):
        meetings_a.append(
            Meeting(
                id=str(uuid.uuid4()),
                owner_id=user_a.id,
                title=f"Họp Chiến lược Sản phẩm Đợt {i + 1}",
                source="upload",
                status="ready",
                version=1,
            )
        )
    for i in range(13):
        meetings_a.append(
            Meeting(
                id=str(uuid.uuid4()),
                owner_id=user_a.id,
                title=f"Đồng bộ Kỹ thuật Định kỳ Tuần {i + 1}",
                source="upload",
                status="queued",
                version=1,
            )
        )

    # Thêm 5 cuộc họp của user_b cũng chứa "Chiến lược" và có status="failed"
    meetings_b: list[Meeting] = [
        Meeting(
            id=str(uuid.uuid4()),
            owner_id=user_b.id,
            title=f"Chiến lược Bí mật User B {i + 1}",
            source="upload",
            status="failed",
            version=1,
        )
        for i in range(5)
    ]

    test_db.add_all(meetings_a + meetings_b)
    test_db.commit()

    # 1. q + status=failed -> total = 5 (không lọt cuộc họp của user_b)
    res_failed = client_a.get("/api/v1/meetings?q=Chiến lược&status=failed")
    assert res_failed.status_code == 200
    data_failed = res_failed.json()
    assert data_failed["total"] == 5
    assert len(data_failed["items"]) == 5
    for item in data_failed["items"]:
        assert item["status"] == "failed"
        assert "Chiến lược" in item["title"]

    # 2. Phân trang q=Chiến lược với page_size=5 -> trang 1: 5, trang 2: 5, trang 3: 2
    res_p1 = client_a.get("/api/v1/meetings?q=Chiến lược&page=1&page_size=5")
    assert res_p1.status_code == 200
    data_p1 = res_p1.json()
    assert data_p1["total"] == 12
    assert len(data_p1["items"]) == 5

    res_p2 = client_a.get("/api/v1/meetings?q=Chiến lược&page=2&page_size=5")
    assert res_p2.status_code == 200
    data_p2 = res_p2.json()
    assert data_p2["total"] == 12
    assert len(data_p2["items"]) == 5

    res_p3 = client_a.get("/api/v1/meetings?q=Chiến lược&page=3&page_size=5")
    assert res_p3.status_code == 200
    data_p3 = res_p3.json()
    assert data_p3["total"] == 12
    assert len(data_p3["items"]) == 2

    # Không trùng, không sót
    ids_p1 = [item["id"] for item in data_p1["items"]]
    ids_p2 = [item["id"] for item in data_p2["items"]]
    ids_p3 = [item["id"] for item in data_p3["items"]]

    assert set(ids_p1).isdisjoint(set(ids_p2))
    assert set(ids_p2).isdisjoint(set(ids_p3))
    assert set(ids_p1).isdisjoint(set(ids_p3))

    all_ids = set(ids_p1 + ids_p2 + ids_p3)
    assert len(all_ids) == 12
    expected_ids = {m.id for m in meetings_a[:12]}
    assert all_ids == expected_ids


def test_list_meetings_owner_scoping(
    client_a: TestClient,
    client_b: TestClient,
    test_db: Session,
    user_a: User,
    user_b: User,
) -> None:
    """Mỗi người dùng chỉ thấy danh sách cuộc họp do chính mình sở hữu."""
    m_a = Meeting(
        id=str(uuid.uuid4()),
        owner_id=user_a.id,
        title="Cuộc họp riêng của User A",
        source="upload",
        status="queued",
        version=1,
    )
    m_b = Meeting(
        id=str(uuid.uuid4()),
        owner_id=user_b.id,
        title="Cuộc họp riêng của User B",
        source="upload",
        status="queued",
        version=1,
    )
    test_db.add_all([m_a, m_b])
    test_db.commit()

    # User A chỉ thấy meeting của mình
    res_a = client_a.get("/api/v1/meetings")
    assert res_a.status_code == 200
    assert res_a.json()["total"] == 1
    assert res_a.json()["items"][0]["id"] == m_a.id

    # User B chỉ thấy meeting của mình
    res_b = client_b.get("/api/v1/meetings")
    assert res_b.status_code == 200
    assert res_b.json()["total"] == 1
    assert res_b.json()["items"][0]["id"] == m_b.id


def test_get_meeting_detail_with_job_and_speakers(
    client_a: TestClient,
    test_db: Session,
    user_a: User,
) -> None:
    """Lấy chi tiết cuộc họp trả về đúng latest_job và danh sách speakers."""
    meeting_id = str(uuid.uuid4())
    job_id = str(uuid.uuid4())
    speaker_id = str(uuid.uuid4())

    meeting = Meeting(
        id=meeting_id,
        owner_id=user_a.id,
        title="Họp nghiệm thu module M1",
        source="upload",
        status="ready",
        duration_sec=3600.0,
        meeting_date="2026-10-23",
        num_speakers_hint=2,
        version=1,
    )
    job = Job(
        id=job_id,
        meeting_id=meeting_id,
        status="succeeded",
        stage="summarize",
        progress=1.0,
        stage_status={
            "preprocess": "succeeded",
            "vad": "succeeded",
            "asr": "succeeded",
            "diarize": "succeeded",
            "merge": "succeeded",
            "summarize": "succeeded",
        },
        attempt=1,
        max_attempts=3,
    )
    speaker = Speaker(
        id=speaker_id,
        meeting_id=meeting_id,
        label="SPEAKER_00",
        default_name="Speaker 1",
        display_name="Trần Thị B",
        version=1,
    )
    test_db.add_all([meeting, job, speaker])
    test_db.commit()

    response = client_a.get(f"/api/v1/meetings/{meeting_id}")
    assert response.status_code == 200
    data = response.json()

    assert data["id"] == meeting_id
    assert data["title"] == "Họp nghiệm thu module M1"
    assert data["status"] == "ready"
    assert data["latest_job_id"] == job_id

    # Kiểm tra latest_job
    assert data["latest_job"] is not None
    assert data["latest_job"]["id"] == job_id
    assert data["latest_job"]["status"] == "succeeded"
    assert data["latest_job"]["progress"] == 1.0

    # Kiểm tra speakers
    assert len(data["speakers"]) == 1
    spk_out = data["speakers"][0]
    assert spk_out["id"] == speaker_id
    assert spk_out["label"] == "SPEAKER_00"
    assert spk_out["display_name"] == "Trần Thị B"
    assert spk_out["is_edited"] is True


def test_get_meeting_detail_not_found_and_scoping_404(
    client_a: TestClient,
    client_b: TestClient,
    test_db: Session,
    user_a: User,
) -> None:
    """Truy cập meeting không tồn tại hoặc của user khác phải nhận 404 (PRIV-12)."""
    # 1. ID ngẫu nhiên không tồn tại -> 404
    non_existent = str(uuid.uuid4())
    res_404 = client_a.get(f"/api/v1/meetings/{non_existent}")
    assert res_404.status_code == 404
    assert res_404.json()["error"]["code"] == "MEETING_NOT_FOUND"

    # 2. Meeting của User A nhưng User B truy cập -> 404 MEETING_NOT_FOUND (không trả 403)
    meeting_a = Meeting(
        id=str(uuid.uuid4()),
        owner_id=user_a.id,
        title="Dữ liệu nhạy cảm của User A",
        source="upload",
        status="ready",
        version=1,
    )
    test_db.add(meeting_a)
    test_db.commit()

    res_forbidden_as_404 = client_b.get(f"/api/v1/meetings/{meeting_a.id}")
    assert res_forbidden_as_404.status_code == 404
    assert res_forbidden_as_404.status_code != 403
    assert res_forbidden_as_404.json()["error"]["code"] == "MEETING_NOT_FOUND"


def test_job_serialization_consistent_between_meeting_and_job_routes(
    client_a: TestClient,
    test_db: Session,
    user_a: User,
) -> None:
    """Đối chiếu job trong GET /meetings/{id} và GET /jobs/{id} trên cùng job (BE-12)."""
    meeting_id = str(uuid.uuid4())
    job_id = str(uuid.uuid4())

    meeting = Meeting(
        id=meeting_id,
        owner_id=user_a.id,
        title="Cuộc họp kiểm tra tính nhất quán serializer",
        source="upload",
        status="processing",
        version=1,
    )
    job = Job(
        id=job_id,
        meeting_id=meeting_id,
        status="running",
        stage="asr",
        from_stage="preprocess",
        progress=0.45,
        stage_status={
            "preprocess": "succeeded",
            "vad": "succeeded",
            "asr": "running",
            "diarize": "queued",
            "merge": "queued",
            "summarize": "queued",
        },
        attempt=1,
        max_attempts=3,
        error_code=None,
    )
    test_db.add_all([meeting, job])
    test_db.commit()

    meeting_res = client_a.get(f"/api/v1/meetings/{meeting_id}")
    assert meeting_res.status_code == 200
    meeting_job_data = meeting_res.json()["latest_job"]

    job_res = client_a.get(f"/api/v1/jobs/{job_id}")
    assert job_res.status_code == 200
    standalone_job_data = job_res.json()

    assert meeting_job_data is not None
    assert meeting_job_data == standalone_job_data


def test_get_meeting_detail_partial_status_reports_failed_summary(
    client_a: TestClient,
    test_db: Session,
    user_a: User,
) -> None:
    """Meeting partial có transcript_status ready nhưng summary_status failed (BE-05)."""
    meeting_id = str(uuid.uuid4())
    meeting = Meeting(
        id=meeting_id,
        owner_id=user_a.id,
        title="Cuộc họp lỗi tóm tắt (partial)",
        source="upload",
        status="partial",
        version=1,
    )
    test_db.add(meeting)
    test_db.commit()

    res = client_a.get(f"/api/v1/meetings/{meeting_id}")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "partial"
    assert data["artifacts"]["transcript"] == "ready"
    assert data["artifacts"]["summary"] == "failed"


@pytest.mark.parametrize("summary_status", ["disabled", "insufficient_content"])
def test_read_routes_report_persisted_summary_status(
    client_a: TestClient, test_db: Session, user_a: User, summary_status: str
) -> None:
    """List, detail và summary báo cùng trạng thái đã lưu, kể cả khi đang tạo lại."""
    meeting = Meeting(owner_id=user_a.id, title="Tóm tắt", source="upload", status="ready")
    test_db.add(meeting)
    test_db.flush()
    test_db.add_all(
        [
            Summary(meeting_id=meeting.id, status=summary_status),
            Job(meeting_id=meeting.id, status="running", stage="summarize"),
        ]
    )
    test_db.commit()

    url = f"/api/v1/meetings/{meeting.id}"
    listing = client_a.get("/api/v1/meetings").json()["items"][0]
    detail = client_a.get(url).json()
    summary = client_a.get(f"{url}/summary").json()

    assert listing["artifacts"]["summary"] == detail["artifacts"]["summary"] == summary_status
    assert summary["status"] == summary_status


@pytest.mark.parametrize("status", ["processing", "ready"])
def test_read_routes_use_fallback_from_latest_persisted_merge(
    client_a: TestClient, test_db: Session, user_a: User, status: str
) -> None:
    """Artifact merge fallback tiếp tục được đọc khi có job mới chỉ chạy summary."""
    meeting = Meeting(owner_id=user_a.id, title="Tách người nói", source="upload", status=status)
    test_db.add(meeting)
    test_db.flush()
    merged = Job(meeting_id=meeting.id, status="succeeded", stage="merge")
    test_db.add(merged)
    test_db.commit()
    fixture = (
        Path(__file__).resolve().parents[3] / "contracts/fixtures/pipeline/transcript_fallback.json"
    )
    persist_transcript(test_db, meeting.id, merged.id, fixture)
    test_db.add(Job(meeting_id=meeting.id, status="queued", from_stage="summarize"))
    test_db.commit()

    url = f"/api/v1/meetings/{meeting.id}"
    listing = client_a.get("/api/v1/meetings").json()["items"][0]
    detail = client_a.get(url).json()
    transcript = client_a.get(f"{url}/transcript").json()

    assert listing["artifacts"]["diarization"] == detail["artifacts"]["diarization"] == "fallback"
    assert listing["artifacts"]["transcript"] == detail["artifacts"]["transcript"] == "ready"
    assert transcript["status"] == "ready"
    assert transcript["diarization_status"] == "fallback"
    assert len(transcript["speakers"]) == 1
    assert transcript["segments"]


def test_transcript_decodes_flags_from_merge_and_legacy_rows(
    client_a: TestClient, test_db: Session, user_a: User, tmp_path: Path
) -> None:
    """Cờ đi qua persister và giữ đúng giá trị khi đọc dữ liệu từ các phiên bản cũ."""
    meeting = Meeting(owner_id=user_a.id, title="Cờ đoạn thoại", source="upload", status="ready")
    test_db.add(meeting)
    test_db.flush()
    job = Job(meeting_id=meeting.id, status="succeeded")
    test_db.add(job)
    test_db.commit()
    fixture = (
        Path(__file__).resolve().parents[3] / "contracts/fixtures/pipeline/transcript_fallback.json"
    )
    payload = json.loads(fixture.read_text(encoding="utf-8"))
    payload["segments"][0]["flags"] = ["low_confidence", "overlap"]
    artifact = tmp_path / "transcript.json"
    artifact.write_text(json.dumps(payload), encoding="utf-8")
    persist_transcript(test_db, meeting.id, job.id, artifact)
    segment = test_db.query(Segment).filter_by(meeting_id=meeting.id, idx=0).one()
    url = f"/api/v1/meetings/{meeting.id}/transcript"

    assert client_a.get(url).json()["segments"][0]["flags"] == ["low_confidence", "overlap"]
    for legacy_flags in (["overlap"], {"overlap": True}):
        segment.flags = legacy_flags
        test_db.commit()
        assert client_a.get(url).json()["segments"][0]["flags"] == ["overlap"]


def test_paginated_meetings_agree_with_detail_for_mixed_artifact_states(
    client_a: TestClient, test_db: Session, user_a: User
) -> None:
    """Mỗi cuộc họp trong hai trang trả trạng thái riêng, khớp với detail và summary."""
    start = datetime(2026, 12, 11, tzinfo=UTC)
    scenarios = [
        ("ready", "succeeded", "disabled", "ready", "disabled"),
        ("partial", "retry_scheduled", None, "ready", "pending"),
        ("partial", "failed", None, "ready", "failed"),
        ("queued", "queued", None, "pending", "pending"),
    ]
    expected = {}
    for index, scenario in enumerate(scenarios):
        meeting_status, job_status, stored_summary, transcript, summary = scenario
        meeting = Meeting(
            owner_id=user_a.id,
            title=f"Cuộc họp {index}",
            source="upload",
            status=meeting_status,
            created_at=start - timedelta(minutes=index),
        )
        test_db.add(meeting)
        test_db.flush()
        test_db.add(Job(meeting_id=meeting.id, status=job_status))
        if stored_summary is not None:
            test_db.add(Summary(meeting_id=meeting.id, status=stored_summary))
        expected[meeting.id] = (transcript, summary, job_status)
    test_db.commit()

    seen = []
    for page in (1, 2):
        listing = client_a.get(f"/api/v1/meetings?page={page}&page_size=2").json()
        assert listing["total"] == 4
        assert len(listing["items"]) == 2
        for item in listing["items"]:
            meeting_id = item["id"]
            seen.append(meeting_id)
            transcript, summary, job_status = expected[meeting_id]
            url = f"/api/v1/meetings/{meeting_id}"
            detail = client_a.get(url).json()
            artifacts = item["artifacts"]
            assert artifacts == detail["artifacts"]
            assert artifacts["transcript"] == transcript
            assert (
                artifacts["summary"] == client_a.get(f"{url}/summary").json()["status"] == summary
            )
            assert item["latest_job_status"] == detail["latest_job_status"] == job_status
    assert seen == list(expected)


def test_legacy_merge_without_optional_fields_remains_readable(
    client_a: TestClient, test_db: Session, user_a: User
) -> None:
    """Đọc transcript đã lưu khi artifact cũ chưa có diarization_status và warnings."""
    meeting = Meeting(owner_id=user_a.id, title="Cuộc họp cũ", source="upload", status="ready")
    test_db.add(meeting)
    test_db.flush()
    job = Job(meeting_id=meeting.id, status="succeeded")
    speaker = Speaker(
        meeting_id=meeting.id,
        label="SPEAKER_00",
        default_name="Speaker 1",
        display_name="Speaker 1",
    )
    test_db.add_all([job, speaker])
    test_db.flush()
    test_db.add_all(
        [
            AIOutput(
                meeting_id=meeting.id,
                job_id=job.id,
                stage="merge",
                payload={
                    "schema_version": "1.0",
                    "segments": [{"text": "Đoạn thoại mẫu"}],
                },
            ),
            Segment(
                meeting_id=meeting.id,
                idx=0,
                start_sec=0,
                end_sec=1,
                speaker_id=speaker.id,
                ai_speaker_id=speaker.id,
                text="Đoạn thoại mẫu",
                ai_text="Đoạn thoại mẫu",
            ),
        ]
    )
    test_db.commit()

    url = f"/api/v1/meetings/{meeting.id}"
    transcript = client_a.get(f"{url}/transcript").json()
    detail = client_a.get(url).json()
    assert detail["artifacts"] == {"transcript": "ready", "diarization": "ok", "summary": "pending"}
    assert transcript["status"] == "ready"
    assert transcript["diarization_status"] == "ok"
    assert transcript["speakers"][0]["id"] == speaker.id
    assert (
        transcript["segments"][0]["text"]
        == transcript["segments"][0]["ai_text"]
        == "Đoạn thoại mẫu"
    )
    assert transcript["segments"][0]["flags"] == []


def test_meeting_list_past_last_page_returns_no_items_with_right_total(
    client_a: TestClient,
    test_db: Session,
    user_a: User,
) -> None:
    """Kiểm tra trang vượt quá trang cuối, page=0, page_size > 100 và kết hợp q (BE-05).

    - 11 cuộc họp, page_size=10:
      page=3 -> 200, items: [], total: 11
    - page=0 -> 422
    - page_size=101 -> 422
    - Kết hợp q: trang quá trang cuối vẫn trả đúng total của q.
    """
    meetings: list[Meeting] = []
    # 6 cuộc họp chứa "Chiến lược"
    for i in range(6):
        meetings.append(
            Meeting(
                id=str(uuid.uuid4()),
                owner_id=user_a.id,
                title=f"Họp Chiến lược Phát triển Đợt {i + 1}",
                source="upload",
                status="ready",
                version=1,
            )
        )
    # 5 cuộc họp khác
    for i in range(5):
        meetings.append(
            Meeting(
                id=str(uuid.uuid4()),
                owner_id=user_a.id,
                title=f"Đồng bộ Hạ tầng Kỹ thuật Số {i + 1}",
                source="upload",
                status="ready",
                version=1,
            )
        )
    test_db.add_all(meetings)
    test_db.commit()

    # 1. 11 cuộc họp, page_size=10 -> page=3 trả 200, items: [], total: 11
    res_page3 = client_a.get("/api/v1/meetings?page=3&page_size=10")
    assert res_page3.status_code == 200
    data_page3 = res_page3.json()
    assert data_page3["items"] == []
    assert data_page3["total"] == 11
    assert data_page3["page"] == 3
    assert data_page3["page_size"] == 10

    # 2. Ràng buộc tham số: page=0 -> 422, page_size=101 -> 422, page_size=0 -> 422
    res_p0 = client_a.get("/api/v1/meetings?page=0")
    assert res_p0.status_code == 422
    err_p0 = res_p0.json()
    assert err_p0["error"]["code"] == "VALIDATION_ERROR"

    res_ps101 = client_a.get("/api/v1/meetings?page_size=101")
    assert res_ps101.status_code == 422
    err_ps101 = res_ps101.json()
    assert err_ps101["error"]["code"] == "VALIDATION_ERROR"

    res_ps0 = client_a.get("/api/v1/meetings?page_size=0")
    assert res_ps0.status_code == 422

    # 3. Kết hợp q: có 6 cuộc họp khớp "Chiến lược"
    # Với page_size=5, trang cuối là 2 (5 + 1). Gọi page=3 (quá trang cuối):
    res_q_page3 = client_a.get("/api/v1/meetings?q=Chiến lược&page=3&page_size=5")
    assert res_q_page3.status_code == 200
    data_q_page3 = res_q_page3.json()
    assert data_q_page3["items"] == []
    assert data_q_page3["total"] == 6
    assert data_q_page3["page"] == 3
    assert data_q_page3["page_size"] == 5


def _meeting_with_speakers(
    db: Session, owner: User, status: str, speakers: int, summary_status: str | None
) -> str:
    meeting_id = str(uuid.uuid4())
    db.add(
        Meeting(
            id=meeting_id,
            owner_id=owner.id,
            title=f"Cuộc họp {status} {summary_status}",
            source="upload",
            status=status,
            version=1,
        )
    )
    for idx in range(speakers):
        db.add(
            Speaker(
                id=str(uuid.uuid4()),
                meeting_id=meeting_id,
                label=f"SPEAKER_{idx:02d}",
                default_name=f"Người nói {idx + 1}",
                display_name=f"Người nói {idx + 1}",
                version=1,
            )
        )
    if summary_status is not None:
        db.add(Summary(meeting_id=meeting_id, status=summary_status))
    db.commit()
    return meeting_id


@pytest.mark.parametrize("stored", ["disabled", "insufficient_content", "ready"])
def test_ready_meeting_reports_detected_speakers_and_stored_summary_status(
    client_a: TestClient, test_db: Session, user_a: User, stored: str
) -> None:
    """Danh sách và chi tiết báo số người nói phát hiện được và trạng thái tóm tắt đã lưu.

    Trước đây cột "Người nói" của danh sách chỉ có số gợi ý (thường trống) và mọi cuộc họp ready
    đều báo `artifacts.summary=ready`, kể cả khi tóm tắt bị tắt (`disabled`).
    """
    meeting_id = _meeting_with_speakers(test_db, user_a, "ready", 3, stored)

    detail = client_a.get(f"/api/v1/meetings/{meeting_id}").json()
    [listed] = client_a.get("/api/v1/meetings").json()["items"]
    for body in (detail, listed):
        assert body["speaker_count"] == 3
        assert body["num_speakers_hint"] is None
        assert body["artifacts"]["summary"] == stored


def test_partial_meeting_counts_speakers_and_reports_the_missing_summary_as_failed(
    client_a: TestClient, test_db: Session, user_a: User
) -> None:
    """Cuộc họp partial vẫn có transcript nên vẫn đếm người nói; tóm tắt chưa lưu báo failed."""
    partial_id = _meeting_with_speakers(test_db, user_a, "partial", 2, None)

    detail = client_a.get(f"/api/v1/meetings/{partial_id}").json()
    [listed] = client_a.get("/api/v1/meetings").json()["items"]
    for body in (detail, listed):
        assert body["artifacts"]["summary"] == "failed"
        assert body["speaker_count"] == 2


def test_speaker_count_is_null_before_the_transcript_is_ready(
    client_a: TestClient, test_db: Session, user_a: User
) -> None:
    meeting_id = _meeting_with_speakers(test_db, user_a, "processing", 0, None)

    detail = client_a.get(f"/api/v1/meetings/{meeting_id}").json()
    [listed] = client_a.get("/api/v1/meetings").json()["items"]
    for body in (detail, listed):
        assert body["speaker_count"] is None
        assert body["artifacts"]["summary"] == "pending"


def test_list_counts_speakers_per_meeting_without_mixing_rows(
    client_a: TestClient, test_db: Session, user_a: User
) -> None:
    """Cột con tương quan theo từng Meeting: mỗi cuộc họp có số riêng, kể cả cuộc họp 0 speaker."""
    counts = {_meeting_with_speakers(test_db, user_a, "ready", n, "ready"): n for n in (0, 1, 4)}
    items = client_a.get("/api/v1/meetings").json()["items"]
    assert {m["id"]: m["speaker_count"] for m in items} == counts
