import ast
import zipfile
from pathlib import Path

import pytest

from karaoke.engine import bundle

ENGINE = Path(__file__).resolve().parents[1] / "karaoke" / "engine"


def test_bundle_contents(tmp_path):
    job = tmp_path / "j1"
    (job / "input").mkdir(parents=True)
    (job / "input" / "job.json").write_text("{}")
    (job / "output").mkdir()
    (job / "output" / "old.txt").write_text("x")
    (job / "log.txt").write_text("x")
    names = zipfile.ZipFile(bundle.build(job)).namelist()
    expected = {"input/job.json", "karaoke/__init__.py"}
    expected |= {f"karaoke/engine/{p.name}" for p in ENGINE.glob("*.py")}
    assert sorted(names) == sorted(expected)


def test_result_unpacks_into_output(tmp_path):
    result = tmp_path / "result.zip"
    with zipfile.ZipFile(result, "w") as zf:
        zf.writestr("output/timings.json", "{}")
    bundle.unpack_result(result, tmp_path / "output")
    assert (tmp_path / "output" / "timings.json").read_text() == "{}"


@pytest.mark.parametrize("name", ["../evil", "output/../../evil", "other/file"])
def test_result_rejects_outside_paths(tmp_path, name):
    result = tmp_path / "result.zip"
    with zipfile.ZipFile(result, "w") as zf:
        zf.writestr(name, "x")
    with pytest.raises(ValueError):
        bundle.unpack_result(result, tmp_path / "a" / "output")


def test_engine_parses_as_python_310():
    for path in ENGINE.glob("*.py"):
        ast.parse(path.read_text(encoding="utf-8"), feature_version=(3, 10))


def test_engine_imports_nothing_else_from_karaoke():
    for path in ENGINE.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom):
                assert node.level <= 1, path
                names = [node.module or ""] if node.level == 0 else []
                if node.level == 0 and node.module == "karaoke":
                    names = [f"karaoke.{a.name}" for a in node.names]
            elif isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            else:
                continue
            for name in names:
                if name.split(".")[0] == "karaoke":
                    assert name.startswith("karaoke.engine"), (path, name)
