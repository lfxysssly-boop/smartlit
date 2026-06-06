import hashlib
from pathlib import Path


def file_sha256(path: Path, chunk_size: int = 8192) -> str:
    """Compute SHA256 hash of a file, streaming for large files."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(chunk_size):
            h.update(chunk)
    return h.hexdigest()


def generate_file_id(path: Path, file_hash: str) -> str:
    """Generate unique ID from file path + content hash."""
    combined = f"{path.resolve()}:{file_hash}"
    return hashlib.md5(combined.encode()).hexdigest()[:12]
