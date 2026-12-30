"""Object stores with compare-and-swap writes, on disk or in Cloud Storage, and their errors."""
from __future__ import annotations

import fcntl
import os
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional


class SnapshotError(RuntimeError):
    """Base exception for snapshot validation and storage failures."""


class SnapshotConflict(SnapshotError):
    """Raised when an immutable object or pointer generation changed."""


class SnapshotNotFound(SnapshotError):
    """Raised when a requested snapshot object does not exist."""


@dataclass(frozen=True)
class StoredObject:
    data: bytes
    generation: int


class LocalSnapshotStore:
    """Filesystem store used for local development and deterministic tests."""

    def __init__(self, root: Path):
        self.root = root.resolve()

    def _path(self, key: str) -> Path:
        candidate = (self.root / key).resolve()
        try:
            candidate.relative_to(self.root)
        except ValueError as exc:
            raise SnapshotError(f"snapshot key escapes store root: {key}") from exc
        return candidate

    @staticmethod
    def _advance_generation(path: Path, previous_generation: int) -> int:
        """Return a generation distinct from the replaced file's generation.

        Some container filesystems assign the same mtime to temporary files
        created in a tight loop. Explicitly advance the replacement mtime so
        compare-and-swap remains deterministic across local and CI runtimes.
        """
        candidate = max(time.time_ns(), previous_generation + 1_000_000)
        for attempt in range(4):
            requested = candidate + (attempt * 1_000_000_000)
            os.utime(path, ns=(requested, requested))
            generation = path.stat().st_mtime_ns
            if generation != previous_generation:
                return generation
        raise SnapshotError(f"could not advance local snapshot generation: {path}")

    def read(self, key: str) -> StoredObject:
        path = self._path(key)
        try:
            data = path.read_bytes()
            generation = path.stat().st_mtime_ns
        except FileNotFoundError as exc:
            raise SnapshotNotFound(f"snapshot object does not exist: {key}") from exc
        return StoredObject(data=data, generation=generation)

    def create(self, key: str, data: bytes) -> int:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path: Optional[Path] = None
        try:
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
                temporary_path = Path(handle.name)
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            try:
                os.link(temporary_path, path)
            except FileExistsError as exc:
                raise SnapshotConflict(f"immutable snapshot already exists: {key}") from exc
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
        return path.stat().st_mtime_ns

    def replace(self, key: str, data: bytes, *, expected_generation: int) -> int:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        lock_path = path.with_suffix(f"{path.suffix}.lock")
        with lock_path.open("a+b") as lock_handle:
            fcntl.flock(lock_handle.fileno(), fcntl.LOCK_EX)
            current_generation = path.stat().st_mtime_ns if path.exists() else 0
            if current_generation != expected_generation:
                raise SnapshotConflict(
                    f"pointer generation changed for {key}: expected {expected_generation}, got {current_generation}"
                )
            temporary_path: Optional[Path] = None
            try:
                with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
                    temporary_path = Path(handle.name)
                    handle.write(data)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(temporary_path, path)
                temporary_path = None
            finally:
                if temporary_path is not None:
                    temporary_path.unlink(missing_ok=True)
            return self._advance_generation(path, current_generation)


class GcsSnapshotStore:
    """Cloud Storage store using ADC and generation preconditions."""

    def __init__(self, *, bucket: str, prefix: str = "", client: Any = None):
        try:
            from google.cloud import storage
        except ImportError as exc:
            raise SnapshotError(
                "google-cloud-storage is required for gs:// provenance snapshots"
            ) from exc
        self.bucket = (client or storage.Client()).bucket(bucket)
        self.prefix = prefix.strip("/")

    def _name(self, key: str) -> str:
        clean_key = key.strip("/")
        if not clean_key or ".." in Path(clean_key).parts:
            raise SnapshotError(f"invalid snapshot key: {key}")
        return f"{self.prefix}/{clean_key}" if self.prefix else clean_key

    @staticmethod
    def _translate_error(exc: Exception, *, key: str) -> SnapshotError:
        try:
            from google.api_core.exceptions import NotFound, PreconditionFailed
        except ImportError:
            return SnapshotError(f"Cloud Storage operation failed for {key}: {exc}")
        if isinstance(exc, NotFound):
            return SnapshotNotFound(f"snapshot object does not exist: {key}")
        if isinstance(exc, PreconditionFailed):
            return SnapshotConflict(f"snapshot generation conflict: {key}")
        return SnapshotError(f"Cloud Storage operation failed for {key}: {exc}")

    def read(self, key: str) -> StoredObject:
        blob = self.bucket.blob(self._name(key))
        try:
            blob.reload()
            generation = int(blob.generation or 0)
            data = blob.download_as_bytes(if_generation_match=generation)
        except Exception as exc:
            raise self._translate_error(exc, key=key) from exc
        return StoredObject(data=data, generation=generation)

    def create(self, key: str, data: bytes) -> int:
        blob = self.bucket.blob(self._name(key))
        try:
            blob.upload_from_string(
                data,
                content_type="application/json",
                if_generation_match=0,
            )
        except Exception as exc:
            raise self._translate_error(exc, key=key) from exc
        return int(blob.generation or 0)

    def replace(self, key: str, data: bytes, *, expected_generation: int) -> int:
        blob = self.bucket.blob(self._name(key))
        try:
            blob.upload_from_string(
                data,
                content_type="application/json",
                if_generation_match=expected_generation,
            )
        except Exception as exc:
            raise self._translate_error(exc, key=key) from exc
        return int(blob.generation or 0)
