"""Kiểm thử tranh chấp khi chia sẻ cuộc họp đồng thời trên PostgreSQL thật (BE-20)."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import create_access_token
from app.db.models.group import Group, GroupMember
from app.db.models.meeting import Meeting
from app.db.models.meeting_share import MeetingShare
from app.db.models.user import User
from app.db.session import get_db
from app.main import create_app

pytestmark = pytest.mark.pg_concurrent


def _create_user(db: Session, name: str) -> User:
    user = User(
        id=str(uuid.uuid4()),
        email=f"{name}-{uuid.uuid4().hex[:8]}@example.com",
        display_name=name,
        password_hash="x",
    )
    db.add(user)
    db.flush()
    return user


def test_concurrent_group_share_creates_single_row_without_500_postgres(
    db_session: Session,
) -> None:
    """Hai request song song chia sẻ cùng cuộc họp cho cùng nhóm: 0 lỗi 500, đúng 1 bản ghi."""
    owner = _create_user(db_session, "owner")
    member = _create_user(db_session, "member")
    meeting = Meeting(
        id=str(uuid.uuid4()),
        owner_id=owner.id,
        title="Họp chia sẻ song song",
        source="upload",
        status="ready",
    )
    group = Group(id=str(uuid.uuid4()), name="Nhóm tranh chấp", owner_id=owner.id)
    db_session.add_all([meeting, group])
    db_session.flush()
    db_session.add_all(
        [
            GroupMember(group_id=group.id, user_id=owner.id),
            GroupMember(group_id=group.id, user_id=member.id),
        ]
    )
    db_session.commit()

    owner_id = owner.id
    meeting_id = meeting.id
    group_id = group.id
    engine = db_session.get_bind()
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    barrier = Barrier(2)

    def send_share() -> tuple[int, str]:
        app = create_app()

        def _override_db():
            s = session_factory()
            try:
                yield s
            finally:
                s.close()

        app.dependency_overrides[get_db] = _override_db
        with TestClient(
            app,
            cookies={"session_token": create_access_token(owner_id)},
            raise_server_exceptions=False,
        ) as client:
            barrier.wait(timeout=10)
            res = client.post(
                f"/api/v1/meetings/{meeting_id}/shares",
                json={"group_id": group_id},
            )
            share_id = res.json().get("id", "") if res.status_code in (200, 201) else res.text
            return res.status_code, share_id

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(send_share) for _ in range(2)]
        results = [f.result(timeout=15) for f in futures]

    statuses = sorted(code for code, _ in results)
    assert 500 not in statuses
    assert statuses == [200, 201], results
    share_ids = {sid for _, sid in results}
    assert len(share_ids) == 1

    db_session.expire_all()
    count = db_session.scalar(
        select(func.count())
        .select_from(MeetingShare)
        .where(MeetingShare.meeting_id == meeting_id, MeetingShare.group_id == group_id)
    )
    assert count == 1


def test_concurrent_direct_share_creates_single_row_without_500_postgres(
    db_session: Session,
) -> None:
    """Hai request song song chia sẻ cùng cuộc họp cho cùng một email: 0 lỗi 500, đúng 1 bản ghi."""
    owner = _create_user(db_session, "owner-direct")
    target = _create_user(db_session, "target-direct")
    meeting = Meeting(
        id=str(uuid.uuid4()),
        owner_id=owner.id,
        title="Họp chia sẻ trực tiếp song song",
        source="upload",
        status="ready",
    )
    db_session.add(meeting)
    db_session.commit()

    owner_id = owner.id
    meeting_id = meeting.id
    target_email = target.email
    target_id = target.id
    engine = db_session.get_bind()
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    barrier = Barrier(2)

    def send_share() -> tuple[int, str]:
        app = create_app()

        def _override_db():
            s = session_factory()
            try:
                yield s
            finally:
                s.close()

        app.dependency_overrides[get_db] = _override_db
        with TestClient(
            app,
            cookies={"session_token": create_access_token(owner_id)},
            raise_server_exceptions=False,
        ) as client:
            barrier.wait(timeout=10)
            res = client.post(
                f"/api/v1/meetings/{meeting_id}/shares",
                json={"email": target_email},
            )
            share_id = res.json().get("id", "") if res.status_code in (200, 201) else res.text
            return res.status_code, share_id

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(send_share) for _ in range(2)]
        results = [f.result(timeout=15) for f in futures]

    statuses = sorted(code for code, _ in results)
    assert 500 not in statuses
    assert statuses == [200, 201], results
    assert len({sid for _, sid in results}) == 1

    db_session.expire_all()
    count = db_session.scalar(
        select(func.count())
        .select_from(MeetingShare)
        .where(MeetingShare.meeting_id == meeting_id, MeetingShare.user_id == target_id)
    )
    assert count == 1
