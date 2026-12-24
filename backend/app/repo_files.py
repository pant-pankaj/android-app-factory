"""Read-only view of an app repository's text files, from a GitHub archive, a folder or memory."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path, PurePosixPath

MAX_TEXT_FILE = 1024 * 1024
SKIPPED_PARTS = {".git", "build", "bin", "obj", ".dart_tool", "node_modules", ".gradle", "dist"}
TEXT_SUFFIXES = {
    ".md", ".gradle", ".kts", ".toml", ".xml", ".json", ".yaml", ".yml", ".properties", ".csproj",
    ".kt", ".java", ".dart", ".cs", ".xaml", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".html", ".css",
    ".scss", ".vue", ".svelte",
}


def _wanted(path: PurePosixPath) -> bool:
    return not SKIPPED_PARTS & set(path.parts[:-1])


class RepoFiles:
    """`paths` lists every file; `text` holds the content of the readable ones."""

    def __init__(self, paths: list[str], text: dict[str, str]) -> None:
        self.paths = paths
        self.text = text

    @classmethod
    def from_mapping(cls, files: dict[str, str]) -> RepoFiles:
        return cls(list(files), dict(files))

    @classmethod
    def from_zip(cls, data: bytes) -> RepoFiles:
        paths, text = [], {}
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            for info in archive.infolist():
                parts = PurePosixPath(info.filename).parts[1:]  # GitHub adds one top folder
                if info.is_dir() or not parts:
                    continue
                path = PurePosixPath(*parts)
                if not _wanted(path):
                    continue
                paths.append(str(path))
                if path.suffix.lower() in TEXT_SUFFIXES and info.file_size <= MAX_TEXT_FILE:
                    text[str(path)] = archive.read(info).decode("utf-8", errors="replace")
        return cls(paths, text)

    @classmethod
    def from_folder(cls, root: Path) -> RepoFiles:
        paths, text = [], {}
        for file in sorted(root.rglob("*")):
            path = PurePosixPath(file.relative_to(root).as_posix())
            if file.is_symlink() or not file.is_file() or not _wanted(path):
                continue
            paths.append(str(path))
            if path.suffix.lower() in TEXT_SUFFIXES and file.stat().st_size <= MAX_TEXT_FILE:
                text[str(path)] = file.read_text(encoding="utf-8", errors="replace")
        return cls(paths, text)
