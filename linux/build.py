"""Build the Linux user installer with python3 linux/build.py on either platform."""
import gzip
import hashlib
import io
from pathlib import Path
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from release_files import MODULES, WEB


def main():
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    archive = dist / "py-cuff-linux-source.tar.gz"
    names = [*(m + ".py" for m in MODULES), *("web/" + f for f in WEB),
             "README.md", "README.en.md", "RESEARCH.md", "english.txt"]
    with archive.open("wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as gz:
        with tarfile.open(fileobj=gz, mode="w") as bundle:
            for name in sorted(names):
                source = ROOT / name
                if source.resolve() != source or not source.is_file():
                    raise ValueError(name)
                content = source.read_bytes().replace(b"\r\n", b"\n")
                entry = tarfile.TarInfo("py-cuff/" + name)
                entry.size = len(content)
                entry.mode = 0o644
                bundle.addfile(entry, io.BytesIO(content))
    sha = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix(".gz.sha256").write_bytes(f"{sha}  {archive.name}\n".encode("ascii"))
    print(archive.name, archive.stat().st_size, sha)


if __name__ == "__main__":
    main()
