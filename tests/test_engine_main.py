import json

from karaoke.engine import main


def setup(tmp_path, stages=("separate", "align")):
    (tmp_path / "input").mkdir()
    (tmp_path / "input" / "job.json").write_text(json.dumps({"stages": list(stages), "language": "en"}))
    return tmp_path


def stubs(calls, fail=None):
    def make(name):
        def stage(ctx):
            calls.append(name)
            if name == fail:
                raise RuntimeError("stub failure")
            for out in main.OUTPUTS[name]:
                (ctx.output_dir / out).write_text("x")

        return stage

    return {name: make(name) for name in main.OUTPUTS}


def test_stages_run_in_order_and_done_ones_are_skipped(tmp_path):
    work = setup(tmp_path)
    calls = []
    assert main.run(work, stubs(calls)) == 0
    assert calls == ["separate", "align"]
    metrics = json.loads((work / "output" / "metrics.json").read_text())
    assert {"separate", "align", "total"} <= set(metrics)
    assert all(isinstance(metrics[k], float) for k in ("separate", "align", "total"))
    calls.clear()
    assert main.run(work, stubs(calls)) == 0
    assert calls == []
    assert "separate" in json.loads((work / "output" / "metrics.json").read_text())


def test_failing_stage_writes_error_and_keeps_earlier_outputs(tmp_path):
    work = setup(tmp_path)
    assert main.run(work, stubs([], fail="align")) == 1
    error = json.loads((work / "output" / "error.json").read_text())
    assert error["stage"] == "align" and "stub failure" in error["traceback"]
    assert (work / "output" / "vocals.flac").exists()
    calls = []
    assert main.run(work, stubs(calls)) == 0
    assert calls == ["align"]
    assert not (work / "output" / "error.json").exists()


def test_doctor_is_never_skipped(tmp_path):
    work = setup(tmp_path, stages=("doctor",))
    calls = []
    assert main.run(work, stubs(calls)) == 0
    assert main.run(work, stubs(calls)) == 0
    assert calls == ["doctor", "doctor"]
