import os
import sys
import unittest
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import evo
from evo_evolution import EvolutionStore
from evo_memory import MemoryStore
from evo_plugins import PluginRegistry


class ConfigTests(unittest.TestCase):
    def test_default_config(self):
        with patch.dict(
            os.environ,
            {"EVO_API_KEY": "test-key"},
            clear=True,
        ):
            config = evo.Config.from_environment()

        self.assertEqual(config.api_key, "test-key")
        self.assertEqual(config.api_url, evo.DEFAULT_API_URL)
        self.assertEqual(config.model, evo.DEFAULT_MODEL)
        self.assertEqual(config.system_prompt, evo.DEFAULT_SYSTEM_PROMPT)

    def test_missing_api_key(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(evo.EVOError):
                evo.Config.from_environment()

    def test_invalid_timeout(self):
        with patch.dict(
            os.environ,
            {"EVO_API_KEY": "test-key", "EVO_TIMEOUT": "0"},
            clear=True,
        ):
            with self.assertRaises(evo.EVOError):
                evo.Config.from_environment()


class EVOClientTests(unittest.TestCase):
    def setUp(self):
        self.config = evo.Config(
            api_key="test-key",
            api_url="https://example.com/v1",
            model="test-model",
            system_prompt="Будь кратким",
            timeout=10,
        )
        self.client = evo.EVOClient(self.config)

    def test_clear_history_keeps_system_prompt(self):
        self.client.messages.append({"role": "user", "content": "Привет"})
        self.client.clear_history()
        self.assertEqual(
            self.client.messages,
            [{"role": "system", "content": "Будь кратким"}],
        )

    def test_empty_message_is_rejected(self):
        with self.assertRaises(evo.EVOError):
            self.client.chat("  ")
        self.assertEqual(len(self.client.messages), 1)

    def test_chat_sends_request_and_updates_history(self):
        response_body = json.dumps(
            {"choices": [{"message": {"content": "Привет!"}}]}
        ).encode("utf-8")

        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return response_body

        with patch("urllib.request.urlopen", return_value=Response()):
            answer = self.client.chat("Скажи привет")

        self.assertEqual(answer, "Привет!")
        self.assertEqual(self.client.messages[-2]["role"], "user")
        self.assertEqual(self.client.messages[-1]["role"], "assistant")


class EvolutionTests(unittest.TestCase):
    def test_memory_round_trip(self):
        with TemporaryDirectory() as directory:
            store = MemoryStore(Path(directory) / "memory.json")
            self.assertTrue(store.add("Пользователь предпочитает краткие ответы"))
            self.assertFalse(store.add("Пользователь предпочитает краткие ответы"))
            self.assertEqual(len(store.list()), 1)
            self.assertTrue(store.remove("Пользователь предпочитает краткие ответы"))
            self.assertEqual(store.list(), [])

    def test_plugin_discovery_and_execution(self):
        with TemporaryDirectory() as directory:
            plugin_dir = Path(directory)
            (plugin_dir / "echo.py").write_text(
                "PLUGIN_NAME = 'echo'\n"
                "def execute(arguments=None):\n"
                "    return {'echo': arguments}\n",
                encoding="utf-8",
            )
            registry = PluginRegistry(plugin_dir)
            self.assertIn("echo", registry.names())
            self.assertEqual(registry.execute("echo", "тест"), {"echo": "тест"})

    def test_evolution_creates_reviewable_proposal(self):
        with TemporaryDirectory() as directory:
            store = EvolutionStore(Path(directory))
            proposal = store.propose("Новый модуль", "Добавить поддержку RSS")
            self.assertTrue(proposal.exists())
            self.assertIn(
                "Изменения не применены автоматически",
                proposal.read_text(encoding="utf-8"),
            )


if __name__ == "__main__":
    unittest.main()
