from pathlib import Path

from inkseek import render
from tests.conftest import make_pdf, make_png


def test_pdf_renders_one_png_per_page(tmp_path: Path) -> None:
    source = tmp_path / "two.pdf"
    source.write_bytes(make_pdf(["first", "second"]))

    assert render.page_count(source, "application/pdf") == 2
    pages = list(render.render(source, "application/pdf", dpi=72))
    assert [page.page_number for page in pages] == [1, 2]
    for page in pages:
        assert (page.width, page.height) == (200, 300)
        assert page.png.startswith(b"\x89PNG")
    assert pages[0].content_hash != pages[1].content_hash


def test_dpi_scales_the_render(tmp_path: Path) -> None:
    source = tmp_path / "one.pdf"
    source.write_bytes(make_pdf(["x"]))
    (page,) = render.render(source, "application/pdf", dpi=144)
    assert (page.width, page.height) == (400, 600)


def test_same_content_hashes_the_same(tmp_path: Path) -> None:
    a, b = tmp_path / "a.pdf", tmp_path / "b.pdf"
    a.write_bytes(make_pdf(["same"]))
    b.write_bytes(make_pdf(["same"]))
    (page_a,) = render.render(a, "application/pdf", dpi=72)
    (page_b,) = render.render(b, "application/pdf", dpi=72)
    assert page_a.content_hash == page_b.content_hash


def test_image_is_a_single_page(tmp_path: Path) -> None:
    source = tmp_path / "scan.png"
    source.write_bytes(make_png(40, 60))
    assert render.page_count(source, "image/png") == 1
    (page,) = render.render(source, "image/png", dpi=150)
    assert page.page_number == 1
    assert (page.width, page.height) == (40, 60)
