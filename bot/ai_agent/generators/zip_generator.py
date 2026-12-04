# ╔══════════════════════════════════════════════════════════════════╗
# ║   Xypher AI V3 — Hardened ZIP Archive Creation & Extraction      ║
# ║   © 2026 ShadowGamerIND — MIT License                            ║
# ╚══════════════════════════════════════════════════════════════════╝

from __future__ import annotations

import io
import posixpath
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from ..models import GeneratedAttachment
from .file_generator import GeneratedFile, normalize_safe_relpath

_TEXT_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".py", ".js", ".ts", ".jsx", ".tsx", ".html", ".css", ".scss",
        ".json", ".yaml", ".yml", ".txt", ".md", ".csv", ".xml", ".sql",
        ".sh", ".bat", ".java", ".kt", ".go", ".rs", ".c", ".cpp", ".h",
        ".hpp", ".php", ".rb", ".toml", ".ini", ".cfg", ".conf",
        ".properties", ".gradle", ".env.example", ".gitignore", ".dockerfile",
    }
)


@dataclass
class ZipPackageResult:
    archive_name: str
    zip_bytes: bytes
    file_count: int
    total_uncompressed_bytes: int
    file_paths: List[str] = field(default_factory=list)

    @property
    def compressed_bytes(self) -> int:
        return len(self.zip_bytes)

    def to_attachment(self, description: str = "") -> GeneratedAttachment:
        return GeneratedAttachment(
            filename=self.archive_name,
            content=self.zip_bytes,
            description=description or f"ZIP archive ({self.file_count} files)",
            content_type="application/zip",
        )


@dataclass
class ZipInspectionResult:
    file_list: List[str]
    extracted_text_files: Dict[str, str]
    total_files: int
    total_uncompressed_bytes: int
    skipped_binary_or_large: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


def sanitize_archive_name(project_name: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", (project_name or "xypher-project").strip()).strip("-.")
    if not slug:
        slug = "xypher-project"
    slug = slug[:60]
    return slug if slug.lower().endswith(".zip") else f"{slug}.zip"


def create_zip_bytes(
    files: List[GeneratedFile],
    project_name: str = "xypher-project",
    max_zip_bytes: int = 8 * 1024 * 1024,
    wrap_root_dir: bool = True,
) -> ZipPackageResult:
    """Package validated GeneratedFile entries into an in-memory ZIP archive with size guards."""
    if not files:
        raise ValueError("Cannot create ZIP archive with zero files.")

    archive_name = sanitize_archive_name(project_name)
    root_folder = archive_name[:-4]

    buf = io.BytesIO()
    total_uncompressed = 0
    stored_paths: List[str] = []

    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for f in sorted(files, key=lambda x: x.path):
            rel = normalize_safe_relpath(f.path)
            arcname = f"{root_folder}/{rel}" if wrap_root_dir else rel
            raw = f.content.encode("utf-8")
            total_uncompressed += len(raw)

            info = zipfile.ZipInfo(filename=arcname)
            info.compress_type = zipfile.ZIP_DEFLATED
            # Preserve executable permission bit for shell scripts
            if rel.endswith(".sh"):
                info.external_attr = 0o755 << 16
            else:
                info.external_attr = 0o644 << 16
            zf.writestr(info, raw)
            stored_paths.append(rel)

    zip_bytes = buf.getvalue()
    if len(zip_bytes) > max_zip_bytes:
        raise ValueError(
            f"Generated ZIP archive ({len(zip_bytes) / (1024 * 1024):.2f} MB) exceeds "
            f"Discord attachment limit ({max_zip_bytes / (1024 * 1024):.2f} MB)."
        )

    return ZipPackageResult(
        archive_name=archive_name,
        zip_bytes=zip_bytes,
        file_count=len(stored_paths),
        total_uncompressed_bytes=total_uncompressed,
        file_paths=stored_paths,
    )


def _is_symlink_info(info: zipfile.ZipInfo) -> bool:
    # Unix symlink mode bits in upper 16 bits of external_attr
    mode = (info.external_attr >> 16) & 0o170000
    return mode == 0o120000


def inspect_zip_bytes(
    raw_zip: bytes,
    max_files: int = 200,
    max_total_uncompressed: int = 20 * 1024 * 1024,
    max_single_file_bytes: int = 512 * 1024,
    max_text_files: int = 35,
    max_compression_ratio: float = 100.0,
) -> ZipInspectionResult:
    """
    Safely inspect an uploaded ZIP archive in memory.
    Protects against Zip-Slip traversal, symlinks, zip bombs, and huge binary payloads.
    """
    if not raw_zip:
        raise ValueError("Uploaded ZIP file is empty.")

    try:
        zf = zipfile.ZipFile(io.BytesIO(raw_zip), mode="r")
    except zipfile.BadZipFile as exc:
        raise ValueError(f"Invalid or corrupted ZIP archive: {exc}") from exc

    file_list: List[str] = []
    extracted: Dict[str, str] = {}
    skipped: List[str] = []
    warnings: List[str] = []
    total_uncompressed = 0

    with zf:
        infos = zf.infolist()
        if len(infos) > max_files:
            raise ValueError(f"ZIP contains too many entries ({len(infos)} > {max_files}).")

        for info in infos:
            if info.is_dir():
                continue
            if _is_symlink_info(info):
                warnings.append(f"Rejected symlink entry: {info.filename}")
                continue
            try:
                safe_name = normalize_safe_relpath(info.filename)
            except ValueError as exc:
                raise ValueError(f"Unsafe ZIP entry rejected (Zip-Slip guard): {exc}") from exc

            # Zip-bomb checks
            if info.file_size < 0 or info.file_size > max_total_uncompressed:
                raise ValueError(f"ZIP entry `{safe_name}` exceeds safe size limit.")
            if info.compress_size > 0 and (info.file_size / info.compress_size) > max_compression_ratio:
                raise ValueError(f"Suspicious compression ratio (possible zip bomb) in `{safe_name}`.")

            total_uncompressed += info.file_size
            if total_uncompressed > max_total_uncompressed:
                raise ValueError("Total uncompressed ZIP size exceeds safe 20 MB limit.")

            file_list.append(safe_name)

            low_name = safe_name.lower()
            base_name = posixpath.basename(low_name)
            ext = Path(low_name).suffix
            is_readable = (
                ext in _TEXT_EXTENSIONS
                or base_name in ("dockerfile", "makefile", "readme", "license", "procfile")
                or low_name.endswith(".env.example")
            )

            if not is_readable or info.file_size > max_single_file_bytes:
                skipped.append(safe_name)
                continue

            if len(extracted) >= max_text_files:
                skipped.append(safe_name)
                continue

            # Read capped bytes (never trust header size alone!)
            with zf.open(info, "r") as stream:
                data = stream.read(max_single_file_bytes + 1)
            if len(data) > max_single_file_bytes:
                skipped.append(safe_name)
                continue
            if b"\x00" in data:
                skipped.append(safe_name)
                continue

            extracted[safe_name] = data.decode("utf-8", errors="replace")

    return ZipInspectionResult(
        file_list=file_list,
        extracted_text_files=extracted,
        total_files=len(file_list),
        total_uncompressed_bytes=total_uncompressed,
        skipped_binary_or_large=skipped,
        warnings=warnings,
    )


def safe_extract_zip(
    raw_zip: bytes,
    dest_dir: Path,
    max_files: int = 200,
    max_total_uncompressed: int = 20 * 1024 * 1024,
) -> List[Path]:
    """Safely extract validated ZIP contents into `dest_dir` with Zip-Slip & zip-bomb guards."""
    inspection = inspect_zip_bytes(
        raw_zip,
        max_files=max_files,
        max_total_uncompressed=max_total_uncompressed,
        max_text_files=0,
    )
    dest_resolved = dest_dir.resolve()
    dest_resolved.mkdir(parents=True, exist_ok=True)
    written: List[Path] = []

    with zipfile.ZipFile(io.BytesIO(raw_zip), mode="r") as zf:
        allowed_set = set(inspection.file_list)
        total_written = 0
        for info in zf.infolist():
            if info.is_dir() or _is_symlink_info(info):
                continue
            safe_name = normalize_safe_relpath(info.filename)
            if safe_name not in allowed_set:
                continue
            target = (dest_resolved / safe_name).resolve()
            if dest_resolved not in target.parents:
                raise ValueError(f"Extraction target escaped destination: {safe_name}")
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src:
                chunk = src.read(max_total_uncompressed - total_written + 1)
            total_written += len(chunk)
            if total_written > max_total_uncompressed:
                raise ValueError("Extracted bytes exceeded maximum safe limit.")
            target.write_bytes(chunk)
            written.append(target)
    return written
