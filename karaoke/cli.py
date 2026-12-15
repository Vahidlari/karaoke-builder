"""python -m karaoke.cli: make songs and manage jobs without a UI."""

import argparse
import json
import sys
from pathlib import Path

from karaoke import library
from karaoke.lyrics.normalize import tokenize
from karaoke.runners import base, job

OK, FAILED, USAGE, UNAVAILABLE = 0, 1, 2, 3


class UsageError(Exception):
    pass


def _parser():
    parser = argparse.ArgumentParser(prog="python -m karaoke.cli")
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name, help_text):
        return commands.add_parser(name, help=help_text)

    def runner(sub, required=True):
        sub.add_argument("--runner", choices=base.NAMES, required=required)

    for name, help_text in (("make", "audio and lyrics to a ready song"), ("draft", "draft the lyrics")):
        sub = command(name, help_text)
        sub.add_argument("audio", type=Path)
        if name == "make":
            sub.add_argument("lyrics", type=Path)
        sub.add_argument("--lang", choices=library.LANGUAGES, required=True)
        runner(sub)
        sub.add_argument("--title", default="")
        sub.add_argument("--artist", default="")
    sub = command("rerun", "run a job again")
    sub.add_argument("job_id")
    runner(sub, required=False)
    sub = command("import-result", "bring in a result zip from the notebook")
    sub.add_argument("job_id")
    sub.add_argument("zip", type=Path)
    for name, help_text in (("doctor", "check the runtime"), ("warmup", "prepare the session"),
                            ("stop", "stop the session")):
        runner(command(name, help_text))
    sub = command("show", "print word times")
    sub.add_argument("song_id")
    sub.add_argument("--line", type=int)
    return parser


def _existing(path, what):
    if not path.is_file():
        raise UsageError(f"{what} not found: {path}")
    return path


def _job_dir(job_id):
    folder = library.jobs_dir() / job_id
    if Path(job_id).name != job_id or not (folder / "job.json").is_file():
        raise UsageError(f"no such job: {job_id}")
    return folder


def _report(job_dir):
    state = job.read_job(job_dir)
    print(f"job {state['id']}: {state['state']}" + (f", song {state['song_id']}" if state["song_id"] else ""))


def _run(job_dir, runner_name):
    try:
        job.run_job(job_dir, base.get_runner(runner_name))
    except base.JobFailed as error:
        return _failed(job_dir, error)
    _report(job_dir)
    return OK


def _failed(job_dir, error):
    name = job_dir.name
    print(f"FAILED: job {name}: {error}\nrerun: python -m karaoke.cli rerun {name}")
    return FAILED


def _new(args):
    _existing(args.audio, "audio file")
    lyrics = None
    if args.command == "make":
        try:
            lyrics = _existing(args.lyrics, "lyrics file").read_text(encoding="utf-8-sig")
        except UnicodeDecodeError as error:
            raise UsageError(f"{args.lyrics} is not UTF-8 text") from error
        if not tokenize(lyrics, args.lang):
            raise UsageError(f"{args.lyrics} has no words")
    song = job.create_song(args.audio, lyrics, args.lang, args.title, args.artist)
    return _run(job.create_job(song, args.command, args.runner), args.runner)


def _show(args):
    path = job.project_path(args.song_id)
    if Path(args.song_id).name != args.song_id or not path.is_file():
        raise UsageError(f"no such song: {args.song_id}")
    project = library.read(path)
    lines = project["lines"]
    if args.line is not None and not 1 <= args.line <= len(lines):
        raise UsageError(f"--line must be 1 to {len(lines)}")
    print(f"{project['title']} [{project['language']}] {project['status']}")
    for number, line in enumerate(lines, 1):
        if args.line not in (None, number):
            continue
        flag = "  (check this line)" if line["flagged"] else ""
        print(f"line {number}: {line['start']:.2f} - {line['end']:.2f}{flag}")
        for word in line["words"]:
            print(f"  {word['start']:8.2f} {word['end']:8.2f}  {word['score']:.2f}  {word['text']}")
    return OK


def _dispatch(args):
    if args.command in ("make", "draft"):
        return _new(args)
    if args.command == "show":
        return _show(args)
    if args.command == "rerun":
        job_dir = _job_dir(args.job_id)
        return _run(job_dir, args.runner or job.read_job(job_dir)["runner"])
    if args.command == "import-result":
        job_dir = _job_dir(args.job_id)
        _existing(args.zip, "result zip")
        try:
            job.import_result(job_dir, args.zip)
        except base.JobFailed as error:
            return _failed(job_dir, error)
        _report(job_dir)
        return OK
    if args.command == "doctor":
        job_dir = job.create_job(None, "doctor", args.runner)
        code = _run(job_dir, args.runner)
        report = job_dir / "output" / "doctor.json"
        if report.is_file():
            print(json.dumps(json.loads(report.read_text(encoding="utf-8")), indent=1))
        return code
    runner = base.get_runner(args.runner)
    runner.warm_up() if args.command == "warmup" else runner.stop()
    print(f"{args.command}: done")
    return OK


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
    except SystemExit as exit_:  # argparse: 0 for --help, 2 for a usage error
        return exit_.code
    try:
        return _dispatch(args)
    except UsageError as error:
        print(f"error: {error}", file=sys.stderr)
        return USAGE
    except base.RunnerUnavailable as error:
        print(f"BLOCKED: {error}")
        return UNAVAILABLE


if __name__ == "__main__":
    sys.exit(main())
