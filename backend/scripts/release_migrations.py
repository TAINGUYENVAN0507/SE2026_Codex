"""Thử nâng cấp bản sao PostgreSQL tạm, chỉ dùng với máy chủ thử nghiệm."""

import os
from uuid import uuid4

import psycopg
from alembic.config import Config
from psycopg import sql
from sqlalchemy import create_engine, inspect, make_url
from sqlalchemy.orm import Session

from alembic import command
from app.db.models import EditEvent, Meeting, Summary, User

OLD = "0007_jobs_started_finished"


def check(url, seed=False):
    engine = create_engine(url)
    cfg = Config("alembic.ini")
    cfg.attributes["skip_logging_config"] = True
    cfg.set_main_option(
        "sqlalchemy.url", url.render_as_string(hide_password=False).replace("%", "%%")
    )
    try:
        command.upgrade(cfg, OLD if seed else "head")
        with Session(engine) as db:
            if seed:
                user = User(
                    email="test@example.invalid", display_name="Test", password_hash=uuid4().hex
                )
                meeting = Meeting(owner=user, title="Test")
                summary = Summary(
                    meeting=meeting,
                    content={"overview": "B"},
                    ai_content={"overview": "A"},
                    version=2,
                    status="ready",
                )
                db.add(summary)
                db.flush()
                db.add(
                    EditEvent(
                        meeting_id=meeting.id,
                        actor_id=user.id,
                        entity_type="summary",
                        entity_id=summary.id,
                        action="update",
                        field="content",
                        before=summary.ai_content,
                        after=summary.content,
                        entity_version_after=2,
                    )
                )
                db.commit()
                return
            assert "claim_id" in {c["name"] for c in inspect(engine).get_columns("jobs")}
            db.query(Meeting).one().title = "Sau nâng cấp"
            db.commit()
        command.downgrade(cfg, OLD)
        assert "claim_id" not in {c["name"] for c in inspect(engine).get_columns("jobs")}
        with Session(engine) as db:
            event = db.query(EditEvent).one()
            summary = db.query(Summary).one()
            assert summary.meeting.title == "Sau nâng cấp"
            assert (
                summary.id == event.entity_id and summary.version == event.entity_version_after == 2
            )
            assert summary.ai_content == event.before == {"overview": "A"}
            assert summary.content == event.after == {"overview": "B"}
    finally:
        engine.dispose()


def main() -> None:
    url = make_url(os.environ["DATABASE_URL"])
    source, copy = ("migration_" + uuid4().hex for _ in range(2))
    dsn = url.set(drivername="postgresql").render_as_string(hide_password=False)
    with psycopg.connect(dsn, autocommit=True) as conn:
        created = []
        try:
            for name, query in [
                (source, "CREATE DATABASE {}"),
                (copy, "CREATE DATABASE {} TEMPLATE {source}"),
            ]:
                conn.execute(
                    sql.SQL(query).format(sql.Identifier(name), source=sql.Identifier(source))
                )
                created.append(name)
                check(url.set(database=name), seed=name == source)
        finally:
            for name in reversed(created):
                conn.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))


if __name__ == "__main__":
    main()
