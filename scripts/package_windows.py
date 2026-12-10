"""Build a portable x64 release from a Python embed ZIP and installed dependencies."""

import argparse
from importlib.metadata import distribution
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

ROOT = Path(__file__).resolve().parents[1]
RUNTIME_DEPS = ("fastapi", "uvicorn", "langgraph", "langgraph-checkpoint-sqlite", "httpx", "python-dotenv")
ROOT_FILES = (
    ".env.example", ".gitignore", "AGENTS.md", "DESIGN.md", "README.md",
    "requirements.txt", "run.bat", "run-mac.sh",
)


def copy_dependencies(target):
    remaining = list(RUNTIME_DEPS)
    handled = set()
    while remaining:
        name = remaining.pop()
        key = canonicalize_name(name)
        if key in handled:
            continue
        package = distribution(name)
        handled.add(key)
        for declared in package.requires or []:
            dependency = Requirement(declared)
            if dependency.marker is None or dependency.marker.evaluate({"extra": ""}):
                remaining.append(dependency.name)
        for file in package.files or []:
            if ".." in file.parts or "__pycache__" in file.parts or file.suffix == ".pyc":
                continue
            source = package.locate_file(file)
            if source.is_file():
                output = target / file
                output.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, output)


def copy_sources(destination):
    for name in ROOT_FILES:
        shutil.copy2(ROOT / name, destination / name)
    ignore = shutil.ignore_patterns(
        "node_modules", "__pycache__", "*.pyc", ".vite", ".pytest_cache", ".ruff_cache",
        ".mypy_cache", ".env", "*.sqlite*", "*.log", "Thumbs.db", ".DS_Store",
    )
    for folder in ("backend", "frontend", "scripts", "tests", "docs", ".groot"):
        shutil.copytree(ROOT / folder, destination / folder, ignore=ignore)
    (destination / "data").mkdir()


def install_runtime(source, runtime):
    if source.is_dir():
        runtime.mkdir()
        for name in ("python.exe", "python312.dll", "python3.dll", "vcruntime140.dll",
                     "vcruntime140_1.dll", "LICENSE.txt"):
            shutil.copy2(source / name, runtime / name)
        ignore = shutil.ignore_patterns("site-packages", "__pycache__", "test", "tests", "idlelib", "tkinter", "turtledemo")
        for folder in ("Lib", "DLLs"):
            shutil.copytree(source / folder, runtime / folder, ignore=ignore)
        paths = "Lib\nDLLs\n"
    else:
        with ZipFile(source) as archive:
            archive.extractall(runtime)
        if not (runtime / "python312._pth").is_file():
            raise SystemExit("Use the Windows x64 Python 3.12 embeddable package.")
        paths = "python312.zip\n"
    (runtime / "python312._pth").write_text(paths + ".\nLib/site-packages\n..\n", encoding="ascii")


def build(runtime_source, output, include_env=False):
    if not (ROOT / "frontend" / "dist" / "index.html").is_file():
        raise SystemExit("Run npm --prefix frontend run build before packaging.")
    with TemporaryDirectory(prefix="srds-package-") as folder:
        destination = Path(folder) / "SRDS Studio"
        destination.mkdir()
        copy_sources(destination)
        if include_env:
            if not (ROOT / ".env").is_file():
                raise SystemExit("The workspace .env file is missing.")
            shutil.copy2(ROOT / ".env", destination / ".env")
        runtime = destination / "runtime"
        install_runtime(runtime_source, runtime)
        copy_dependencies(runtime / "Lib" / "site-packages")
        output.parent.mkdir(parents=True, exist_ok=True)
        with ZipFile(output, "w", ZIP_DEFLATED, compresslevel=6) as archive:
            archive.write(destination / "data", "SRDS Studio/data/")
            for file in sorted(destination.rglob("*")):
                if file.is_file():
                    archive.write(file, f"SRDS Studio/{file.relative_to(destination).as_posix()}")
    with ZipFile(output) as archive:
        if archive.testzip() is not None:
            raise RuntimeError("Release archive failed its integrity check.")
    print(f"Built {output.name} ({output.stat().st_size / 1024**2:.1f} MB)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime_source", type=Path, help="Python 3.12 x64 install directory or embedded ZIP")
    parser.add_argument("output", type=Path)
    parser.add_argument("--include-env", action="store_true", help="Include the private local .env in the archive")
    args = parser.parse_args()
    build(args.runtime_source, args.output, include_env=args.include_env)
