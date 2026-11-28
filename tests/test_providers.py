import json

import pytest
from pydantic import BaseModel

from kyc_assistant.errors import TruncatedOutput
from kyc_assistant.providers.ollama_provider import OllamaLLM


class Result(BaseModel):
    value: str


def test_ollama_uses_context_token_limits_and_supported_thinking_flag():
    client = OllamaLLM("qwen3:1.7b")
    payloads = []
    client._send = lambda payload: payloads.append(payload) or {"done_reason":"stop", "message":{"content":"{\"value\":\"ok\"}"}}
    assert client.generate("Return JSON", Result).value == "ok"
    options = payloads[0]["options"]
    assert options["num_ctx"] == 4096 and options["num_predict"] == 2048
    assert options["repeat_penalty"] == 1.05 and payloads[0]["think"] is False
    standard = OllamaLLM("qwen2.5:3b")
    standard._send = lambda payload: payloads.append(payload) or {"done_reason":"stop", "message":{"content":"{\"value\":\"ok\"}"}}
    standard.generate("Return JSON", Result)
    assert "think" not in payloads[-1]


def test_ollama_truncation_is_typed_and_retried_with_shorter_prompt():
    client = OllamaLLM("qwen2.5:3b")
    client._send = lambda payload: {"done_reason":"length", "message":{"content":"{}"}}
    with pytest.raises(TruncatedOutput):
        client.generate("Long request", Result)

    from kyc_assistant.agents import generate_validated
    class RetryLLM:
        def __init__(self): self.prompts = []
        def generate(self, prompt, schema):
            self.prompts.append(prompt)
            if len(self.prompts) == 1: raise TruncatedOutput("cut off")
            return schema(value="short")
    fake = RetryLLM()
    assert generate_validated(fake, "Write a long response", Result).value == "short"
    assert "Return shorter JSON" in fake.prompts[1]


def test_ollama_latest_alias_only_applies_when_no_model_tag(monkeypatch):
    from kyc_assistant.providers import ollama_provider
    class FakeResponse:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def read(self): return json.dumps({"models":[{"name":"qwen2.5:latest"}]}).encode()
    monkeypatch.setattr(ollama_provider, "urlopen", lambda *a, **k: FakeResponse())
    assert ollama_provider.ollama_model_available("qwen2.5")[0]
    assert not ollama_provider.ollama_model_available("qwen2.5:3b")[0]


def test_openai_requests_strict_json_schema_and_detects_length():
    from types import SimpleNamespace
    from kyc_assistant.providers.openai_provider import OpenAILLM
    llm = OpenAILLM("test-model", "test-key")
    captured = {}
    class Completions:
        def create(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(choices=[SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content='{"value":"ok"}'))])
    llm.client = SimpleNamespace(chat=SimpleNamespace(completions=Completions()))
    assert llm.generate("Give value", Result).value == "ok"
    assert captured["response_format"]["type"] == "json_schema"
    assert "Return JSON matching this schema exactly" in captured["messages"][0]["content"]
    assert "properties" in captured["messages"][0]["content"]
    class TruncatedCompletions:
        def create(self, **kwargs): return SimpleNamespace(choices=[SimpleNamespace(finish_reason="length", message=SimpleNamespace(content="{}"))])
    llm.client.chat.completions = TruncatedCompletions()
    with pytest.raises(TruncatedOutput):
        llm.generate("Give value", Result)
