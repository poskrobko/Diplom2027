"""Версионированные промпты: файл `<имя>_v<N>.md`, версия в ответе — `<имя>@<N>`."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

PROMPTS_DIR = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Prompt:
    name: str
    version: int
    template: str

    @property
    def version_id(self) -> str:
        return f"{self.name}@{self.version}"

    def render(self, **values: str) -> str:
        # Подстановка {{ключ}} — фигурные скобки JSON в тексте промпта не мешают.
        text = self.template
        for key, value in values.items():
            text = text.replace("{{" + key + "}}", value)
        return text


@lru_cache
def load_prompt(name: str, version: int) -> Prompt:
    path = PROMPTS_DIR / f"{name}_v{version}.md"
    return Prompt(name=name, version=version, template=path.read_text(encoding="utf-8"))
