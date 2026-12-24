"""Persistent memory for EVO."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable


class MemoryStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def list(self) -> list[str]:
        if not self.path.exists():
            return []
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return []
        facts = data.get("facts", []) if isinstance(data, dict) else []
        return [str(fact) for fact in facts if isinstance(fact, str)]

    def add(self, fact: str) -> bool:
        fact = fact.strip()
        if not fact:
            return False
        facts = self.list()
        if fact in facts:
            return False
        facts.append(fact)
        self._write(facts)
        return True

    def remove(self, fact: str) -> bool:
        facts = self.list()
        if fact not in facts:
            return False
        facts.remove(fact)
        self._write(facts)
        return True

    def clear(self) -> None:
        self._write([])

    def _write(self, facts: Iterable[str]) -> None:
        payload = {"facts": list(facts)}
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        temporary.replace(self.path)
