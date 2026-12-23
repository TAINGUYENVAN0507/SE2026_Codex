"""Quét mã nguồn để chặn phép so owner_id ngoài access.py (BE-20, PRIV-12)."""

import ast
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[2] / "app"

# Đường dẫn tương đối từ backend/app/ được miễn kiểm tra phép so owner_id.
EXEMPT_FILES = {
    "services/meetings/access.py",
    "services/meetings/upload.py",
    "services/audio_validator.py",
    "scripts/seed.py",
}

# Các thư mục được miễn theo phạm vi (định nghĩa model, dọn file hết hạn).
EXEMPT_PREFIXES = (
    "db/models/",
    "services/retention/",
)

# Trong erasure/service.py chỉ miễn hàm xóa tài khoản; erase_meeting phải đi qua access.py.
EXEMPT_FUNCTIONS = {
    ("services/erasure/service.py", "erase_user"),
    ("services/erasure/service.py", "_erase_postgres_batch"),
}


def _has_meeting_owner_id_attr(node: ast.AST, rel_path: str) -> bool:
    for child in ast.walk(node):
        if isinstance(child, ast.Attribute) and child.attr == "owner_id":
            # Chỉ cho phép so Group.owner_id / group.owner_id trong groups_service.py.
            if (
                rel_path == "services/groups_service.py"
                and isinstance(child.value, ast.Name)
                and child.value.id in {"Group", "group"}
            ):
                continue
            return True
    return False


def find_owner_id_comparisons(source: str, rel_path: str) -> list[tuple[str, int, str]]:
    """Tìm mọi phép so sánh (==, !=, in, is...) có đụng tới .owner_id trong source."""
    if rel_path in EXEMPT_FILES or rel_path.startswith(EXEMPT_PREFIXES):
        return []

    tree = ast.parse(source, filename=rel_path)
    violations: list[tuple[str, int, str]] = []

    def visit(node: ast.AST, current_func: str | None) -> None:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            func_name = node.name
            if (rel_path, func_name) in EXEMPT_FUNCTIONS:
                return
            for child in ast.iter_child_nodes(node):
                visit(child, func_name)
            return

        if isinstance(node, ast.Compare) and _has_meeting_owner_id_attr(node, rel_path):
            segment = ast.get_source_segment(source, node) or "<compare>"
            violations.append((rel_path, node.lineno, segment.strip()))
            return

        for child in ast.iter_child_nodes(node):
            visit(child, current_func)

    visit(tree, None)
    return violations


def test_no_owner_id_comparison_outside_meeting_access() -> None:
    """Mọi phép so owner_id kiểm quyền cuộc họp phải nằm trong services/meetings/access.py."""
    all_violations: list[tuple[str, int, str]] = []
    for py_file in sorted(APP_ROOT.rglob("*.py")):
        rel_path = py_file.relative_to(APP_ROOT).as_posix()
        source = py_file.read_text(encoding="utf-8")
        all_violations.extend(find_owner_id_comparisons(source, rel_path))

    assert all_violations == [], "Phát hiện phép so sánh owner_id ngoài access.py: " + "; ".join(
        f"{path}:{line}: {expr}" for path, line, expr in all_violations
    )


def test_owner_id_guard_catches_rogue_comparison() -> None:
    """Tự kiểm tra bộ quét: phép so owner_id ngoài danh sách miễn phải bị phát hiện."""
    rogue_code = (
        "def bad_endpoint(meeting, current_user):\n"
        "    if meeting.owner_id != current_user.id:\n"
        "        return None\n"
    )
    hits = find_owner_id_comparisons(rogue_code, "api/v1/rogue.py")
    assert len(hits) == 1
    assert hits[0][0] == "api/v1/rogue.py"
    assert hits[0][1] == 2

    # Trong erasure/service.py, erase_meeting KHÔNG được miễn.
    rogue_erasure = (
        "def erase_meeting(meeting, current_user_id):\n"
        "    return meeting.owner_id == current_user_id\n"
    )
    erasure_hits = find_owner_id_comparisons(rogue_erasure, "services/erasure/service.py")
    assert len(erasure_hits) == 1
