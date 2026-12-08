"""Kiểm thử có nhiều luồng PostgreSQL phải tự khai báo hạn giờ SQL."""

import ast
from pathlib import Path


def test_threaded_postgres_test_modules_have_the_deadline_marker() -> None:
    tests_dir = Path(__file__).resolve().parents[1]
    unmarked = []
    for path in sorted(tests_dir.rglob("test_*.py")):
        module = ast.parse(path.read_text(encoding="utf-8-sig"))
        nodes = list(ast.walk(module))
        names = {node.id for node in nodes if isinstance(node, ast.Name)}
        members = {node.attr for node in nodes if isinstance(node, ast.Attribute)}
        if not {"ThreadPoolExecutor", "Thread"} & (names | members):
            continue
        arguments = {node.arg for node in nodes if isinstance(node, ast.arg)}
        local_fixtures = {node.name for node in module.body if isinstance(node, ast.FunctionDef)}
        uses_postgres = bool(
            {"require_postgres", "check_postgres_or_skip"} & (names | members | arguments)
            or ("db_session" in arguments and "db_session" not in local_fixtures)
            or any(
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and node.value.startswith(("postgresql://", "postgresql+"))
                for node in nodes
            )
        )
        if uses_postgres and not any(
            isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Name) and target.id == "pytestmark"
                for target in node.targets
            )
            and any(
                isinstance(value, ast.Attribute)
                and value.attr == "pg_concurrent"
                and ast.unparse(value.value) == "pytest.mark"
                for value in ast.walk(node.value)
            )
            for node in module.body
        ):
            unmarked.append(path.relative_to(tests_dir).as_posix())
    assert not unmarked, f"Thiếu pytestmark = pytest.mark.pg_concurrent: {unmarked}"
