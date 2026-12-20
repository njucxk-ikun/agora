"""Isolated one-page PDF parser. Receive only bytes, never a path."""

import io
import sys
from pypdf import PdfReader

if __name__ == "__main__":
    reader = PdfReader(io.BytesIO(sys.stdin.buffer.read(12_000_001)))
    if reader.is_encrypted:
        raise SystemExit(1)
    page = reader.pages[int(sys.argv[1]) - 1]
    sys.stdout.buffer.write(page.extract_text()[:2_000_000].encode("utf-8"))
