"""Build reproducible source archives. The large local snapshot is opt-in."""
import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
LEAN = (
    ".github/workflows/check.yml", ".gitignore", "README.md", "CASES.md",
    "lean-toolchain", "lakefile.toml", "lake-manifest.json", "Offset.lean",
    "Main.lean", "examples.tsv",
)
SOURCE = (
    ".github/workflows/check.yml", ".gitignore", "README.md", "LAB.md",
    "Cargo.toml", "Cargo.lock", "package.json", "package-lock.json",
    "data/*.json", "examples/README.md", "examples/exposure.rs", "examples/replay.json",
    "research/*.py", "research/*.md", "research/*.json", "research/*.csv",
    "src/*.rs", "tests/*.rs", "tests/browser.cjs", "tools/*.py",
    "web/app.js", "web/index.html", "web/style.css",
)
SNAPSHOT = (
    "data/*.bin", "data/pyth_*.csv.gz", "dist/offset.html", "dist/matches.tsv",
    "dist/conditional_cases.csv", "dist/pyth_matches.csv", "dist/reversal_cases.csv",
)


def files(root, patterns):
    for pattern in patterns:
        paths = list(root.glob(pattern))
        if not paths:
            raise FileNotFoundError(pattern)
        for path in paths:
            if not path.is_file() or path.resolve() != path:
                raise ValueError(f"Unexpected source {path}")
            yield path


def package(name, base, paths):
    dest = DIST / f"{name}.zip"
    tmp = dest.with_suffix(".tmp")
    with ZipFile(tmp, "w") as archive:
        for path in sorted(paths):
            item = ZipInfo(f"{name}/{path.relative_to(base).as_posix()}")
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            archive.writestr(item, path.read_bytes(), ZIP_DEFLATED, 9)
    tmp.replace(dest)
    print(f"{dest.name}: {len(paths)} files, {dest.stat().st_size:,} bytes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Also bundle local data and lab outputs")
    args = parser.parse_args()
    DIST.mkdir(exist_ok=True)
    lean = list(files(ROOT / "lean", LEAN))
    source = list(files(ROOT, SOURCE)) + lean
    package("offset-lean", ROOT / "lean", lean)
    package("offset-github", ROOT, source)
    if args.offline:
        package("offset-lab", ROOT, source + list(files(ROOT, SNAPSHOT)))
