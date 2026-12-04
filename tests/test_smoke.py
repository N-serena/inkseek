import pytest

from inkseek import __version__
from inkseek.cli import main


def test_version_is_set() -> None:
    assert __version__


def test_cli_version_flag_exits_zero(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert __version__ in capsys.readouterr().out
