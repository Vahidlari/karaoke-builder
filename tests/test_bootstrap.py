import json
import os
import zipfile

import pytest

from karaoke.engine import colab_bootstrap


def test_bootstrap_runs_bundle_and_returns_error(tmp_path):
    """A doctor-less job with an unknown stage: the engine fails, and error.json comes back."""
    from karaoke.engine import bundle

    job = tmp_path / "j1"
    (job / "input").mkdir(parents=True)
    (job / "input" / "job.json").write_text(json.dumps({"id": "j1", "stages": ["nope"], "language": "en"}))
    code = colab_bootstrap.main(str(bundle.build(job)), root=tmp_path / "work", install=False)
    assert code == 1
    with zipfile.ZipFile(tmp_path / "work" / "j1-result.zip") as zf:
        assert "output/error.json" in zf.namelist()


def test_job_zip_prefers_environment(monkeypatch):
    monkeypatch.setenv("KB_JOB_ZIP", "/content/x.zip")
    assert colab_bootstrap.job_zip_from(["kernel", "-f", "k.json"]) == "/content/x.zip"
    monkeypatch.delenv("KB_JOB_ZIP")
    assert colab_bootstrap.job_zip_from(["prog", "y.zip"]) == "y.zip"


PINS = ["torch>=2.11", "torchaudio==2.11.1", "demucs==4.1.0"]


def test_cuda13_keeps_torch_and_uses_the_pinned_torchaudio():
    commands, note = colab_bootstrap.plan_install(PINS, "2.14.0+cu130", "13.0")
    assert commands == [["torch==2.14.0+cu130", "torchaudio==2.11.1", "demucs==4.1.0"]]
    assert "keeping torch 2.14.0+cu130" in note


INDEX = "https://download.pytorch.org/whl/"
REST = "demucs==4.1.0"


@pytest.mark.parametrize("torch_version, cuda, tag", [("2.11.0+cu126", "12.6", "cu126"),
                                                      ("2.11.0+cu128", "12.8", "cu128"),
                                                      ("2.11.2+cu129", "12.9", "cu129")])
def test_cuda12_torch_211_keeps_torch(torch_version, cuda, tag):
    commands, note = colab_bootstrap.plan_install(PINS, torch_version, cuda)
    assert commands == [
        ["--no-deps", "--index-url", INDEX + tag, f"torchaudio==2.11.0+{tag}"],
        [f"torch=={torch_version}", REST],
    ]
    assert "keeping torch" in note and "no 2.11.1" in note


@pytest.mark.parametrize("torch_version, cuda, tag", [
    ("2.11.0+cu124", "12.4", "cu126"),  # no index for this minor
    ("2.11.0+cu127", "12.7", "cu126"),
    ("2.14.0+cu126", "12.6", "cu126"),  # newer torch than the CPython-specific torchaudio suits
    ("2.8.0+cu126", "12.6", "cu126"),  # older torch
    ("2.12.0+cu129", "12.9", "cu128"),
])
def test_cuda12_otherwise_replaces_torch_and_torchaudio_together(torch_version, cuda, tag):
    commands, note = colab_bootstrap.plan_install(PINS, torch_version, cuda)
    assert commands == [
        ["--index-url", INDEX + tag, f"torch==2.11.0+{tag}", f"torchaudio==2.11.0+{tag}"],
        [f"torch==2.11.0+{tag}", REST],
    ]
    assert "large download" in note and "instead of the pin" in note


@pytest.mark.parametrize("torch_version, cuda", [(None, None), ("2.8.0+cu130", "13.0"), ("2.12.0", None)])
def test_otherwise_the_pins_are_installed_unchanged(torch_version, cuda):
    commands, note = colab_bootstrap.plan_install(PINS, torch_version, cuda)
    assert commands == [PINS] and note


def test_unknown_cuda_major_stops_before_installing():
    with pytest.raises(colab_bootstrap.SetupError, match="CUDA 14.0"):
        colab_bootstrap.plan_install(PINS, "2.20.0+cu140", "14.0")


def fake_stream(calls, fail=()):
    def stream(command, env=None):
        calls.append(command)
        return 1 if any(part in command for part in fail) else 0

    return stream


def test_setup_order_apt_update_first_and_separate_version_imports(monkeypatch):
    calls = []
    monkeypatch.setattr(colab_bootstrap.shutil, "which", lambda name: None)
    monkeypatch.setattr(colab_bootstrap, "stream", fake_stream(calls, fail=("nvidia-smi",)))
    monkeypatch.setattr(colab_bootstrap, "installed_torch", lambda: ("2.14.0+cu130", "13.0"))
    assert colab_bootstrap.setup(PINS) == 0  # a failing nvidia-smi never stops the job
    flat = [" ".join(command) for command in calls]
    assert flat[0] == "nvidia-smi"
    assert flat[1].startswith("apt-get update") and flat[2].startswith("apt-get install")
    assert "pip install" in flat[3]
    reports = flat[4:]
    assert len(reports) == 2 and "torchaudio" not in reports[0] and "import torchaudio" in reports[1]


def test_installed_torch_never_raises(monkeypatch):
    def boom(*args, **kwargs):
        raise OSError("no python")

    monkeypatch.setattr(colab_bootstrap.subprocess, "run", boom)
    assert colab_bootstrap.installed_torch() == (None, None)


def test_pythonpath_is_prepended(tmp_path, monkeypatch):
    seen = {}

    def stream(command, env=None):
        seen.update(env)
        return 0

    job = tmp_path / "j2"
    (job / "input").mkdir(parents=True)
    (job / "input" / "job.json").write_text(json.dumps({"id": "j2"}))
    from karaoke.engine import bundle

    archive = bundle.build(job)
    monkeypatch.setenv("PYTHONPATH", "/already/there")
    monkeypatch.setattr(colab_bootstrap, "stream", stream)
    colab_bootstrap.main(str(archive), root=tmp_path / "work", install=False)
    assert seen["PYTHONPATH"].split(os.pathsep) == [str(tmp_path / "work" / "j2"), "/already/there"]
