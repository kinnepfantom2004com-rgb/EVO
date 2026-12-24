"""Local plugin discovery and execution for EVO."""

from __future__ import annotations

import importlib.util
import inspect
from pathlib import Path
from types import ModuleType
from typing import Any


class PluginRegistry:
    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.directory.mkdir(parents=True, exist_ok=True)

    def discover(self) -> dict[str, ModuleType]:
        plugins: dict[str, ModuleType] = {}
        for path in sorted(self.directory.glob("*.py")):
            if path.name.startswith("_"):
                continue
            try:
                spec = importlib.util.spec_from_file_location(
                    f"evo_plugin_{path.stem}", path
                )
                if spec is None or spec.loader is None:
                    continue
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                name = getattr(module, "PLUGIN_NAME", path.stem)
                if inspect.iscoroutinefunction(getattr(module, "execute", None)):
                    continue
                plugins[str(name)] = module
            except Exception as exc:
                plugins[f"!{path.stem}"] = _ErrorPlugin(str(exc))
        return plugins

    def names(self) -> list[str]:
        return sorted(self.discover())

    def execute(self, name: str, arguments: Any = None) -> Any:
        plugin = self.discover().get(name)
        if plugin is None:
            raise KeyError(f"Плагин '{name}' не найден")
        execute = getattr(plugin, "execute", None)
        if not callable(execute):
            raise TypeError(f"Плагин '{name}' не содержит execute")
        return execute(arguments)


class _ErrorPlugin:
    def __init__(self, error: str) -> None:
        self.error = error

    def execute(self, arguments: Any = None) -> Any:
        raise RuntimeError(self.error)
