import copy
import os

import pytest

from karaoke import library


def project():
    return library.new_project("T", "A", "en", [["one", "two"], ["three"]], "queued")


def timed():
    return [
        {"flagged": False, "words": [{"text": "one", "start": 1.0, "end": 1.5, "score": 0.9},
                                     {"text": "two", "start": 1.6, "end": 2.0, "score": 0.8}]},
        {"flagged": True, "words": [{"text": "three", "start": 3.0, "end": 3.5, "score": 0.1}]},
    ]


def test_round_trip(tmp_path):
    path = tmp_path / "project.json"
    library.write(path, project())
    assert library.read(path) == project()


@pytest.mark.parametrize("change", [
    lambda p: p.update(language="xx"),
    lambda p: p.update(status="nope"),
    lambda p: p["lines"][0]["words"][0].update(start=-1.0),
    lambda p: p["lines"][0]["words"][0].update(start=2.0, end=1.0),
    lambda p: p["lines"][0].update(start=2.0, end=1.0),
])
def test_validate_reports_problems(change):
    bad = project()
    change(bad)
    assert library.validate(bad)


def test_unknown_top_level_keys_kept(tmp_path):
    data = project() | {"extra": {"a": 1}}
    library.write(tmp_path / "p.json", data)
    assert library.read(tmp_path / "p.json")["extra"] == {"a": 1}


def test_read_invalid_raises(tmp_path):
    (tmp_path / "p.json").write_text("{}", encoding="utf-8")
    with pytest.raises(library.ProjectError):
        library.read(tmp_path / "p.json")


def test_update_timings():
    out = library.update_timings(project(), timed())
    assert (out["lines"][0]["start"], out["lines"][0]["end"]) == (1.0, 2.0)
    assert out["lines"][1]["flagged"] is True
    assert out["lines"][0]["words"][1] == {"text": "two", "start": 1.6, "end": 2.0, "score": 0.8}


def test_update_timings_rejects_mismatch():
    fewer = timed()
    fewer[0]["words"].pop()
    other = copy.deepcopy(timed())
    other[0]["words"][0]["text"] = "uno"
    for bad in (fewer, other, timed()[:1]):
        with pytest.raises(library.ProjectError):
            library.update_timings(project(), bad)


def test_update_timings_refuses_reviewed_unless_forced():
    reviewed = project() | {"reviewed": True}
    with pytest.raises(library.ProjectError):
        library.update_timings(reviewed, timed())
    assert library.update_timings(reviewed, timed(), force=True)["lines"][0]["start"] == 1.0


def test_write_is_atomic(tmp_path, monkeypatch):
    path = tmp_path / "project.json"
    library.write(path, project())
    before = path.read_bytes()

    def boom(*args):
        raise OSError("injected")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        library.write(path, project() | {"title": "changed"})
    assert path.read_bytes() == before
    assert list(tmp_path.iterdir()) == [path]


def test_new_song_id_is_ascii_and_unique():
    first = library.new_song_id("سلام")
    assert first.isascii() and first.endswith("song")
    assert library.new_song_id("My Song!").endswith("my-song")
    assert library.new_song_id("x") != library.new_song_id("x")


def test_data_root_env(tmp_path, monkeypatch):
    monkeypatch.setenv("KARAOKE_HOME", str(tmp_path))
    assert library.songs_dir() == tmp_path / "songs"
    assert library.jobs_dir() == tmp_path / "jobs"
