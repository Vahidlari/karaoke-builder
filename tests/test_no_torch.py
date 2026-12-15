import subprocess
import sys
import textwrap


def test_imports_work_without_ml_packages():
    code = textwrap.dedent("""
        import importlib, pkgutil, sys

        class Block:
            def find_spec(self, name, path=None, target=None):
                if name.split(".")[0] in {"torch", "torchaudio", "demucs", "whisper", "librosa"}:
                    raise ImportError("blocked: " + name)

        sys.meta_path.insert(0, Block())
        import karaoke
        names = ["karaoke.cli", "karaoke.library", "karaoke.lyrics.normalize"]
        for package in ("karaoke.runners", "karaoke.engine"):
            module = importlib.import_module(package)
            names += [m.name for m in pkgutil.iter_modules(module.__path__, package + ".")]
        for name in names:
            importlib.import_module(name)
        print(len(names))
    """)
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert int(done.stdout) >= 17
