"""Recognition results on disk at cache/<engine>/<version>/<page hash>.json.

A page seen before, by the same engine and version, is never sent to the engine again.
"""

import json
import logging
import os
import re
from dataclasses import asdict
from pathlib import Path

from inkseek.recognition import Engine, Span, Transcript

log = logging.getLogger(__name__)

_PATH_SAFE = re.compile(r"^[A-Za-z0-9._-]+$")


class Cache:
    def __init__(self, root: Path) -> None:
        self.root = root

    def get(self, engine: Engine, content_hash: str) -> Transcript | None:
        path = self._path(engine, content_hash)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return Transcript(
                text=data["text"],
                engine=data["engine"],
                engine_version=data["engine_version"],
                spans=tuple(Span(**span) for span in data["spans"]),
            )
        except FileNotFoundError:
            return None
        except (OSError, ValueError, KeyError, TypeError):
            log.warning("ignoring unreadable cache entry %s", path)
            return None

    def put(self, engine: Engine, content_hash: str, transcript: Transcript) -> None:
        path = self._path(engine, content_hash)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(asdict(transcript), ensure_ascii=False, indent=1)
        temp = path.with_name(path.name + ".tmp")
        temp.write_text(payload, encoding="utf-8")
        os.replace(temp, path)

    def _path(self, engine: Engine, content_hash: str) -> Path:
        for part in (engine.id, engine.version, content_hash):
            if not _PATH_SAFE.match(part):
                raise ValueError(f"not usable as a cache path segment: {part!r}")
        return self.root / engine.id / engine.version / f"{content_hash}.json"
