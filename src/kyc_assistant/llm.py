from typing import Any, Protocol

class LLM(Protocol):
    def generate(self, prompt: str, schema: type[Any]) -> Any:
        """Generate a schema-constrained result from a prompt."""

class LLMConfigurationError(RuntimeError):
    pass

def create_llm(provider: str, model: str, api_key: str = "", base_url: str = "http://localhost:11434") -> LLM:
    if provider == "ollama":
        from kyc_assistant.providers.ollama_provider import OllamaLLM
        return OllamaLLM(model=model,base_url=base_url)
    if provider == "openai":
        from kyc_assistant.providers.openai_provider import OpenAILLM
        if not api_key:
            raise LLMConfigurationError("Set OPENAI_API_KEY in the local .env file.")
        return OpenAILLM(model=model,api_key=api_key)
    raise LLMConfigurationError(f"Unsupported LLM provider: {provider}")
