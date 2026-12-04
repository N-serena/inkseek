# pyright: reportUnknownMemberType=false
import io
from collections.abc import Iterator
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from inkseek.api.app import create_app
from inkseek.config import Settings
from inkseek.store import Store


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    settings = Settings(data_dir=tmp_path / "data", render_dpi=36)
    settings.ensure_dirs()
    return settings


@pytest.fixture
def store(settings: Settings) -> Store:
    return Store(settings.db_path)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    # The context manager runs the lifespan, which starts the processing thread.
    with TestClient(create_app(settings)) as client:
        yield client


PDF_BYTES = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF\n"
PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xff\xff?\x00"
    b"\x05\xfe\x02\xfe\xa7V\xbd\xfa\x00\x00\x00\x00IEND\xaeB`\x82"
)


def make_pdf(texts: list[str]) -> bytes:
    """A real PDF with one page per entry, each showing its text."""
    pdf = pymupdf.open()
    for text in texts:
        page = pdf.new_page(width=200, height=300)
        page.insert_text((20, 40), text)
    data = pdf.tobytes()
    pdf.close()
    return data


def make_png(width: int = 40, height: int = 60, color: str = "white") -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buffer, format="PNG")
    return buffer.getvalue()
