"""The two things an AI service does here: turn text into numbers, and write an answer."""
import json
import math
import re
import zlib
from collections.abc import Iterator
from dataclasses import dataclass

import httpx

from .config import Config


class ModelDown(Exception):
    pass


@dataclass
class Usage:
    tokens: int = 0


class OpenAiFormat:
    """Works with every service that copies OpenAI's API, such as Ollama, vLLM and many hosted ones."""

    def __init__(self, config: Config):
        self.config = config
        headers = {"Authorization": f"Bearer {config.llm_key}"} if config.llm_key else {}
        self.http = httpx.Client(base_url=config.llm_url, headers=headers, timeout=httpx.Timeout(60, connect=5))

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors = []
        try:
            for i in range(0, len(texts), 64):
                answer = self.http.post("/embeddings", json={"model": self.config.embed_model, "input": texts[i:i + 64]})
                answer.raise_for_status()
                vectors += [row["embedding"] for row in sorted(answer.json()["data"], key=lambda row: row["index"])]
        except (httpx.HTTPError, KeyError, ValueError) as error:
            raise ModelDown from error
        return vectors

    def write(self, messages: list[dict], usage: Usage) -> Iterator[str]:
        body = {"model": self.config.chat_model, "messages": messages, "stream": True, "max_tokens": 600, "temperature": 0,
                "stream_options": {"include_usage": True}}
        written = 0
        try:
            with self.http.stream("POST", "/chat/completions", json=body) as answer:
                answer.raise_for_status()
                for line in answer.iter_lines():
                    if not line.startswith("data: ") or line == "data: [DONE]":
                        continue
                    part = json.loads(line[6:])
                    if part.get("usage"):
                        usage.tokens = part["usage"]["total_tokens"]
                    if part.get("choices") and (text := part["choices"][0]["delta"].get("content")):
                        written += len(text)
                        yield text
        except (httpx.HTTPError, KeyError, ValueError) as error:
            raise ModelDown from error
        finally:
            # Also counts an answer that stopped halfway, or a service that does not report its usage.
            usage.tokens = usage.tokens or (sum(len(m["content"]) for m in messages) + written) // 3


class Demo:
    """No AI at all. Compares letters instead of meaning, and "answers" by quoting the best source."""

    def __init__(self, config: Config):
        self.size = config.embed_size

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(text) for text in texts]

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * self.size
        for word in set(re.findall(r"\w+", text)):
            for i in range(max(1, len(word) - 2)):
                vector[zlib.crc32(word[i:i + 3].encode()) % self.size] += 1
        length = math.sqrt(sum(x * x for x in vector)) or 1
        return [x / length for x in vector]

    def write(self, messages: list[dict], usage: Usage) -> Iterator[str]:
        first = re.search(r'<source id="1">\n(.*?)\n</source>', messages[-1]["content"], re.S)
        for word in (first[1] if first else "NO_ANSWER").split(" "):
            yield word + " "


def open_model(config: Config):
    return OpenAiFormat(config) if config.llm_url else Demo(config)
