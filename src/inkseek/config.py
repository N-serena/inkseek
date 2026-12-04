"""Runtime settings. Everything the app persists lives under one data directory."""

import os
from dataclasses import dataclass
from pathlib import Path

DATA_DIR_ENV = "INKSEEK_DATA_DIR"
RENDER_DPI_ENV = "INKSEEK_RENDER_DPI"
DEFAULT_RENDER_DPI = 150  # a letter page comes out at 1275 x 1650 px


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    render_dpi: int = DEFAULT_RENDER_DPI

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            data_dir=Path(os.environ.get(DATA_DIR_ENV, "data")).resolve(),
            render_dpi=int(os.environ.get(RENDER_DPI_ENV, DEFAULT_RENDER_DPI)),
        )

    @property
    def db_path(self) -> Path:
        return self.data_dir / "inkseek.db"

    @property
    def originals_dir(self) -> Path:
        return self.data_dir / "originals"

    @property
    def renders_dir(self) -> Path:
        return self.data_dir / "renders"

    @property
    def cache_dir(self) -> Path:
        return self.data_dir / "cache"

    def ensure_dirs(self) -> None:
        for path in (self.data_dir, self.originals_dir, self.renders_dir, self.cache_dir):
            path.mkdir(parents=True, exist_ok=True)
