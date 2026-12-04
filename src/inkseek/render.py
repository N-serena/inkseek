"""Turn an uploaded document into PNG page images, one per page, each with a content hash."""

# pymupdf ships partial type information; its page and pixmap members come back unknown.
# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false
# pyright: reportUnknownArgumentType=false

import hashlib
import io
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pymupdf
from PIL import Image


@dataclass(frozen=True)
class RenderedPage:
    page_number: int  # 1-based
    width: int
    height: int
    content_hash: str  # sha256 over the raw RGB pixels and the dimensions
    png: bytes


def page_count(path: Path, media_type: str) -> int:
    if media_type == "application/pdf":
        with pymupdf.open(path) as pdf:
            return len(pdf)
    return 1


def render(path: Path, media_type: str, *, dpi: int) -> Iterator[RenderedPage]:
    if media_type == "application/pdf":
        yield from _render_pdf(path, dpi)
    else:
        yield _render_image(path)


def _render_pdf(path: Path, dpi: int) -> Iterator[RenderedPage]:
    with pymupdf.open(path) as pdf:
        for index in range(len(pdf)):
            page = pdf[index]
            pixmap = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB, alpha=False)
            width, height = int(pixmap.width), int(pixmap.height)
            image = Image.frombytes("RGB", (width, height), bytes(pixmap.samples))
            yield _rendered(index + 1, image)


def _render_image(path: Path) -> RenderedPage:
    with Image.open(path) as source:
        return _rendered(1, source.convert("RGB"))


def _rendered(page_number: int, image: Image.Image) -> RenderedPage:
    pixels = image.tobytes()
    digest = hashlib.sha256(f"{image.width}x{image.height}:".encode() + pixels).hexdigest()
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return RenderedPage(
        page_number=page_number,
        width=image.width,
        height=image.height,
        content_hash=digest,
        png=buffer.getvalue(),
    )
