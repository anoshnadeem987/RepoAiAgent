from __future__ import annotations

import logging
import os
import shutil
import stat
import time
from typing import Any, Iterable

logger = logging.getLogger(__name__)

SAFE_DELETE_RETRIES = 3
SAFE_DELETE_RETRY_DELAY = 0.5


def _make_writable(func: Any, path: Any, exc_info: Any) -> None:
    """onerror handler: clear read-only and retry the failed operation (func(path))."""
    if not os.path.exists(path):
        return
    try:
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)
        func(path)
    except Exception as e:
        logger.debug("safe_delete onerror for %s: %s", path, e)


def safe_delete(path: str | os.PathLike[str]) -> None:
    """
    Windows-compatible recursive delete: make files writable, retry up to 3 times,
    use onerror to clear read-only. Never raises; logs and continues on failure.
    Silently handles locked .git pack files and similar.
    """
    path = os.fspath(path)
    if not os.path.exists(path):
        return
    last_error: Exception | None = None
    for attempt in range(SAFE_DELETE_RETRIES):
        try:
            shutil.rmtree(path, onerror=_make_writable)
            return
        except PermissionError as e:
            last_error = e
            # Likely locked .git pack or index
            if ".git" in path or "pack" in path or "index" in path:
                logger.debug("safe_delete: skipping locked path %s: %s", path, e)
                return
            try:
                for root, dirs, files in os.walk(path, topdown=False):
                    for name in files:
                        p = os.path.join(root, name)
                        try:
                            os.chmod(p, stat.S_IWRITE)
                            os.remove(p)
                        except Exception:
                            pass
                    for name in dirs:
                        try:
                            os.chmod(os.path.join(root, name), stat.S_IWRITE)
                        except Exception:
                            pass
                os.rmdir(path)
                return
            except Exception as inner:
                last_error = inner
        except OSError as e:
            last_error = e
        except Exception as e:
            last_error = e
        if attempt < SAFE_DELETE_RETRIES - 1:
            time.sleep(SAFE_DELETE_RETRY_DELAY)
    logger.warning("safe_delete: could not remove %s after %d attempts: %s", path, SAFE_DELETE_RETRIES, last_error)


# Text chunking --------------------------------------------------------------

DEFAULT_CHUNK_SIZE = 800
DEFAULT_CHUNK_OVERLAP = 150


def chunk_text(
    text: str,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> list[str]:
    """Simple sliding-window text chunking."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be > 0")
    if overlap >= chunk_size:
        raise ValueError("overlap must be smaller than chunk_size")

    chunks: list[str] = []
    start = 0
    n = len(text)
    while start < n:
        end = min(start + chunk_size, n)
        chunks.append(text[start:end])
        start += chunk_size - overlap
    return chunks


# Error formatting -----------------------------------------------------------


def error_detail(message: str, code: str = "error") -> dict[str, Any]:
    return {"error": code, "detail": message}


# Repo helpers ---------------------------------------------------------------


def repo_name_from_url(repo_url: str) -> str:
    """Infer a repo name from a GitHub URL."""
    repo_url = repo_url.rstrip("/")
    name = repo_url.split("/")[-1]
    if name.endswith(".git"):
        name = name[:-4]
    return name or "repo"


def github_owner_repo(repo_url: str) -> tuple[str, str] | tuple[None, None]:
    """
    Very small helper to extract (owner, repo) from a GitHub URL.

    Returns (None, None) if it cannot be parsed.
    """
    try:
        parts = repo_url.split("github.com/", 1)[1].split("/")
        owner, repo = parts[0], parts[1]
        if repo.endswith(".git"):
            repo = repo[:-4]
        return owner, repo
    except Exception:
        return None, None


def is_large_file(path: str, max_bytes: int) -> bool:
    try:
        return os.path.getsize(path) > max_bytes
    except OSError:
        return True


def iter_with_limit(iterable: Iterable[Any], limit: int) -> Iterable[Any]:
    """Yield at most `limit` items from an iterable."""
    if limit <= 0:
        return []
    count = 0
    for item in iterable:
        if count >= limit:
            break
        yield item
        count += 1

