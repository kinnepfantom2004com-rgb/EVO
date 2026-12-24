"""Proposal-based evolution mechanism for EVO."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path


class EvolutionStore:
    def __init__(self, evo_home: Path) -> None:
        self.directory = evo_home / "proposals"
        self.directory.mkdir(parents=True, exist_ok=True)

    def propose(self, title: str, description: str) -> Path:
        title = title.strip() or "Предложение EVO"
        description = description.strip()
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        safe_title = "".join(
            character.lower() if character.isalnum() else "-"
            for character in title
        ).strip("-")[:40] or "proposal"
        path = self.directory / f"{stamp}-{safe_title}.md"
        path.write_text(
            "# " + title + "\n\n"
            "## Описание\n\n"
            + description
            + "\n\n"
            "## Статус\n\n"
            "Предложено для рассмотрения. Изменения не применены автоматически.\n",
            encoding="utf-8",
        )
        return path
