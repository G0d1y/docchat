"""The conversation with a real AI service, with the service itself replaced by a small function."""
import json

import httpx
import pytest

from docchat.config import Config
from docchat.model import ModelDown, OpenAiFormat, Usage

CONFIG = Config(database_url="", admin_key="", llm_url="http://ai.test/v1", llm_key="secret", chat_model="chat", embed_model="embed")
MESSAGES = [{"role": "user", "content": "x" * 30}]


def service(answer):
    model = OpenAiFormat(CONFIG)
    model.http = httpx.Client(base_url=CONFIG.llm_url, headers=model.http.headers, transport=httpx.MockTransport(answer))
    return model


def stream(*parts):
    return httpx.Response(200, text="".join(f"data: {p if isinstance(p, str) else json.dumps(p)}\n\n" for p in parts))


def word(text):
    return {"choices": [{"delta": {"content": text}}]}


def test_reads_the_stream_and_the_usage():
    def answer(request):
        assert request.url.path == "/v1/chat/completions" and request.headers["authorization"] == "Bearer secret"
        return stream({"choices": [{"delta": {"role": "assistant"}}]}, word("سلام "), word("علی"), {"choices": [], "usage": {"total_tokens": 42}}, "[DONE]")

    usage = Usage()
    assert "".join(service(answer).write(MESSAGES, usage)) == "سلام علی"
    assert usage.tokens == 42


def test_estimates_the_usage_when_the_service_is_silent_about_it():
    usage = Usage()
    list(service(lambda _: stream(word("y" * 30), "[DONE]")).write(MESSAGES, usage))
    assert usage.tokens == 20


def test_embeddings_keep_their_order_over_several_requests():
    def answer(request):
        texts = json.loads(request.content)["input"]
        return httpx.Response(200, json={"data": [{"index": i, "embedding": [float(t)]} for i, t in enumerate(texts)][::-1]})

    assert service(answer).embed([str(i) for i in range(100)]) == [[float(i)] for i in range(100)]


@pytest.mark.parametrize("status", [401, 429, 500])
def test_errors_become_one_kind(status):
    model = service(lambda _: httpx.Response(status))
    with pytest.raises(ModelDown):
        model.embed(["a"])
    with pytest.raises(ModelDown):
        list(model.write(MESSAGES, Usage()))
