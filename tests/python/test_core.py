from pathlib import Path

from orchestrator.core import get_active_workstream, planning_dir, planning_paths, to_posix_path


def test_planning_dir_returns_hidden_planning_folder(tmp_path: Path) -> None:
    assert planning_dir(tmp_path) == tmp_path / ".planning"


def test_planning_paths_uses_root_for_shared_files_and_ws_for_scoped_files(tmp_path: Path) -> None:
    paths = planning_paths(tmp_path, "alpha")

    assert paths["planning"] == tmp_path / ".planning" / "workstreams" / "alpha"
    assert paths["state"] == tmp_path / ".planning" / "workstreams" / "alpha" / "STATE.md"
    assert paths["project"] == tmp_path / ".planning" / "PROJECT.md"


def test_get_active_workstream_reads_valid_active_marker(tmp_path: Path) -> None:
    workstream_dir = tmp_path / ".planning" / "workstreams" / "alpha"
    workstream_dir.mkdir(parents=True)
    (tmp_path / ".planning" / "active-workstream").write_text("alpha\n", encoding="utf-8")

    assert get_active_workstream(tmp_path) == "alpha"


def test_to_posix_path_normalizes_separators() -> None:
    assert to_posix_path(Path("a") / "b" / "c.txt") == "a/b/c.txt"
