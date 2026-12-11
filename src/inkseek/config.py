"""Runtime settings. Everything the app persists lives under one data directory."""

import os
from dataclasses import dataclass
from pathlib import Path

DATA_DIR_ENV = "INKSEEK_DATA_DIR"
RENDER_DPI_ENV = "INKSEEK_RENDER_DPI"
CLAUDE_MODEL_ENV = "INKSEEK_CLAUDE_MODEL"
ENGINE_ENV = "INKSEEK_ENGINE"
DEFAULT_RENDER_DPI = 150  # a letter page comes out at 1275 x 1650 px
DEFAULT_CLAUDE_MODEL = "claude-opus-5-5"
DEFAULT_ENGINE = "claude"


class EngineSpecError(ValueError):
    """An engine spec names no known engine, or lacks the model it needs."""


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    render_dpi: int = DEFAULT_RENDER_DPI
    claude_model: str = DEFAULT_CLAUDE_MODEL  # the model a bare `claude` engine uses
    engine: str = DEFAULT_ENGINE  # engine spec: claude, claude:<model> or openrouter:<model>

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            data_dir=Path(os.environ.get(DATA_DIR_ENV, "data")).resolve(),
            render_dpi=int(os.environ.get(RENDER_DPI_ENV, DEFAULT_RENDER_DPI)),
            claude_model=os.environ.get(CLAUDE_MODEL_ENV, DEFAULT_CLAUDE_MODEL),
            engine=os.environ.get(ENGINE_ENV, DEFAULT_ENGINE),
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
