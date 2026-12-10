import os
import sys
from pathlib import Path

import pytest

from inkseek import cli
from inkseek.config import CLAUDE_MODEL_ENV, RENDER_DPI_ENV


@pytest.fixture
def env_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A .env in the working directory; both variables are restored after the test."""
    (tmp_path / ".env").write_text(
        f"{CLAUDE_MODEL_ENV}=from-file\n{RENDER_DPI_ENV}=99\n", encoding="utf-8"
    )
    monkeypatch.chdir(tmp_path)
    for name in (CLAUDE_MODEL_ENV, RENDER_DPI_ENV):
        monkeypatch.setenv(name, "")
        monkeypatch.delenv(name)
    monkeypatch.setattr(sys, "argv", ["inkseek"])
    return tmp_path / ".env"


def test_run_reads_env_file_and_keeps_variables_set_in_the_shell(
    env_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(RENDER_DPI_ENV, "120")

    assert cli.run() == 0

    assert os.environ[CLAUDE_MODEL_ENV] == "from-file"
    assert os.environ[RENDER_DPI_ENV] == "120"


def test_main_ignores_env_file(env_file: Path) -> None:
    assert cli.main([]) == 0

    assert CLAUDE_MODEL_ENV not in os.environ
