"""Turn dropped mime data into Blueprint text, or an error message (never raises)."""
from pathlib import Path

MAX_BYTES = 5 * 1024 * 1024


def decode(data: bytes):
    """-> (text, error)."""
    if b"\x00" in data[:8192] and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return None, "dropped file looks binary (not Blueprint text)"
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace"), None
    return data.decode("utf-8", errors="replace").lstrip("\ufeff"), None


def read_mime(mime):
    """-> (text, error); exactly one is None."""
    try:
        if mime.hasUrls():
            urls = [u for u in mime.urls() if u.isLocalFile()]
            if not urls:
                return None, "only local files can be dropped"
            path = Path(urls[0].toLocalFile())
            if not path.is_file():
                return None, f"not a file: {path.name}"
            with open(path, "rb") as f:
                data = f.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                return None, f"{path.name} is larger than 5 MB"
            text, err = decode(data)
            return (None, f"{path.name}: {err}") if err else (text, None)
        if mime.hasText():
            return mime.text()[:MAX_BYTES], None
    except OSError as exc:
        return None, f"could not read dropped file: {exc}"
    return None, "unsupported drop (need text or a text file)"
