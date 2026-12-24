#!/usr/bin/env python3
"""Console client for OpenAI-compatible chat completion APIs."""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional

from evo_evolution import EvolutionStore
from evo_memory import MemoryStore
from evo_plugins import PluginRegistry


DEFAULT_API_URL = "https://api.openai.com/v1"
DEFAULT_MODEL = "gpt-4o-mini"
DEFAULT_SYSTEM_PROMPT = "Ты полезный ИИ-помощник."


class EVOError(Exception):
    """A user-facing EVO error."""


@dataclass(frozen=True)
class Config:
    api_key: str
    api_url: str
    model: str
    system_prompt: str
    timeout: float

    @classmethod
    def from_environment(cls) -> "Config":
        api_key = os.getenv("EVO_API_KEY", "").strip()
        api_url = os.getenv("EVO_API_URL", DEFAULT_API_URL).strip().rstrip("/")
        model = os.getenv("EVO_MODEL", DEFAULT_MODEL).strip()
        system_prompt = os.getenv("EVO_SYSTEM_PROMPT", DEFAULT_SYSTEM_PROMPT).strip()

        try:
            timeout = float(os.getenv("EVO_TIMEOUT", "60"))
            if timeout <= 0:
                raise ValueError
        except ValueError as exc:
            raise EVOError("EVO_TIMEOUT должен быть положительным числом") from exc

        if not api_key:
            raise EVOError(
                "Не задан EVO_API_KEY. Укажите ключ переменной окружения EVO_API_KEY."
            )
        if not api_url:
            raise EVOError("EVO_API_URL не может быть пустым")
        if not model:
            raise EVOError("EVO_MODEL не может быть пустым")

        return cls(api_key, api_url, model, system_prompt or DEFAULT_SYSTEM_PROMPT, timeout)


class EVOClient:
    def __init__(
        self,
        config: Config,
        evo_home: Optional[Path] = None,
    ) -> None:
        self.config = config
        self.evo_home = evo_home or Path(os.getenv("EVO_HOME", "~/.evo")).expanduser()
        self.memory = MemoryStore(self.evo_home / "memory.json")
        self.evolution = EvolutionStore(self.evo_home)
        self.plugins = PluginRegistry(
            Path(os.getenv("EVO_PLUGINS_DIR", str(self.evo_home / "plugins"))).expanduser()
        )
        self.messages: list[dict[str, str]] = [
            {"role": "system", "content": config.system_prompt}
        ]
        self._refresh_memory_context()

    def _refresh_memory_context(self) -> None:
        facts = self.memory.list()
        if facts:
            memory_text = "\n".join(f"- {fact}" for fact in facts)
            self.messages[0]["content"] = (
                f"{self.config.system_prompt}\n\n"
                "Долгосрочная память EVO:\n"
                f"{memory_text}"
            )

    def clear_history(self) -> None:
        self.messages = [{"role": "system", "content": self.config.system_prompt}]
        self._refresh_memory_context()

    def chat(self, user_message: str) -> str:
        message = user_message.strip()
        if not message:
            raise EVOError("Сообщение не может быть пустым")

        self.messages.append({"role": "user", "content": message})
        payload = {
            "model": self.config.model,
            "messages": self.messages,
        }

        endpoint = f"{self.config.api_url}/chat/completions"
        request = urllib.request.Request(
            endpoint,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.config.api_key}",
                "Content-Type": "application/json",
                "User-Agent": "EVO/1.0",
            },
            method="POST",
        )

        try:
            with urllib.request.urlopen(request, timeout=self.config.timeout) as response:
                result = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            details = exc.read().decode("utf-8", errors="replace").strip()
            try:
                details_data = json.loads(details)
                details = details_data.get("error", {}).get("message", details)
            except json.JSONDecodeError:
                pass
            self.messages.pop()
            raise EVOError(f"API вернул ошибку {exc.code}: {details or exc.reason}") from exc
        except urllib.error.URLError as exc:
            self.messages.pop()
            raise EVOError(f"Не удалось подключиться к API: {exc.reason}") from exc
        except TimeoutError as exc:
            self.messages.pop()
            raise EVOError("Превышено время ожидания ответа API") from exc

        try:
            answer = result["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, TypeError, AttributeError) as exc:
            self.messages.pop()
            raise EVOError("API вернул ответ в неожиданном формате") from exc

        if not answer:
            self.messages.pop()
            raise EVOError("API вернул пустой ответ")

        self.messages.append({"role": "assistant", "content": answer})
        return answer


def read_initial_prompt(arguments: Iterable[str]) -> Optional[str]:
    argument_prompt = " ".join(arguments).strip()
    if argument_prompt:
        return argument_prompt

    if not sys.stdin.isatty():
        piped_prompt = sys.stdin.read().strip()
        return piped_prompt or None

    return None


def run_interactive(client: EVOClient) -> int:
    print(
        "EVO готов к общению. Команды: /clear, /memory, /remember, "
        "/forget, /memory-clear, /plugins, /tool, /evolve, /exit, /quit"
    )
    while True:
        try:
            prompt = input("Вы: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nДо встречи.")
            return 0

        if not prompt:
            continue
        if prompt.lower() in {"/exit", "/quit"}:
            print("До встречи.")
            return 0
        if prompt.lower() == "/clear":
            client.clear_history()
            print("История диалога очищена.")
            continue
        if prompt.lower() == "/memory":
            facts = client.memory.list()
            print("Память EVO пуста." if not facts else "Память EVO:")
            for fact in facts:
                print(f"- {fact}")
            continue
        if prompt.lower() == "/memory-clear":
            client.memory.clear()
            client.clear_history()
            print("Долгосрочная память очищена.")
            continue
        if prompt.startswith("/remember "):
            fact = prompt[len("/remember ") :].strip()
            if client.memory.add(fact):
                client.clear_history()
                print("Факт сохранён в долгосрочную память.")
            else:
                print("Факт пустой или уже сохранён.")
            continue
        if prompt.startswith("/forget "):
            fact = prompt[len("/forget ") :].strip()
            if client.memory.remove(fact):
                client.clear_history()
                print("Факт удалён из долгосрочной памяти.")
            else:
                print("Такого факта в памяти нет.")
            continue
        if prompt.lower() == "/plugins":
            names = client.plugins.names()
            print("Плагины: " + ", ".join(names) if names else "Плагины не найдены.")
            continue
        if prompt.startswith("/tool "):
            parts = prompt[len("/tool ") :].split(maxsplit=1)
            name = parts[0]
            arguments = parts[1] if len(parts) == 2 else None
            try:
                result = client.plugins.execute(name, arguments)
            except (KeyError, TypeError, RuntimeError) as exc:
                print(f"Ошибка плагина: {exc}", file=sys.stderr)
                continue
            print(json.dumps(result, ensure_ascii=False, indent=2))
            continue
        if prompt.startswith("/evolve "):
            description = prompt[len("/evolve ") :].strip()
            if not description:
                print("Укажите описание предложения для развития.", file=sys.stderr)
                continue
            proposal = client.evolution.propose(description[:80], description)
            print(f"Предложение сохранено: {proposal}")
            continue

        try:
            answer = client.chat(prompt)
        except EVOError as exc:
            print(f"Ошибка: {exc}", file=sys.stderr)
            continue
        print(f"EVO: {answer}")


def main(arguments: Optional[list[str]] = None) -> int:
    arguments = sys.argv[1:] if arguments is None else arguments
    try:
        config = Config.from_environment()
        client = EVOClient(config)

        initial_prompt = read_initial_prompt(arguments)
        if initial_prompt is not None:
            print(client.chat(initial_prompt))
            return 0

        return run_interactive(client)
    except EVOError as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
