"""Job bundle in, result bundle out."""

import zipfile
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1]


def build(job_dir):
    """Zip the job input together with the engine code."""
    job_dir = Path(job_dir)
    target = job_dir / f"bundle-{job_dir.name}.zip"
    with zipfile.ZipFile(target, "w") as zf:
        for path in sorted((job_dir / "input").rglob("*")):
            if path.is_file():
                zf.write(path, path.relative_to(job_dir).as_posix())
        zf.write(PACKAGE / "__init__.py", "karaoke/__init__.py")
        for path in sorted((PACKAGE / "engine").glob("*.py")):
            zf.write(path, f"karaoke/engine/{path.name}")
    return target


def unpack_result(zip_path, output_dir):
    """Unpack `output/<name>` members of a result zip into `output_dir`."""
    output_dir = Path(output_dir)
    with zipfile.ZipFile(zip_path) as zf:
        members = [m for m in zf.infolist() if not m.is_dir()]
        for member in members:
            parts = member.filename.split("/")
            if len(parts) != 2 or parts[0] != "output" or parts[1] in ("", ".", "..") or "\\" in parts[1]:
                raise ValueError(f"unexpected file in result zip: {member.filename}")
        if not members:
            raise ValueError("the result zip is empty")
        output_dir.mkdir(parents=True, exist_ok=True)
        for member in members:
            (output_dir / member.filename.split("/")[1]).write_bytes(zf.read(member))
