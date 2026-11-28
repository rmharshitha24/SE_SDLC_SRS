import json
from typing import Any

from openai import OpenAI
from pydantic import BaseModel, ValidationError
from kyc_assistant.errors import TruncatedOutput


class OpenAILLM:
    def __init__(self, model: str, api_key: str) -> None:
        self.model = model
        self.client = OpenAI(api_key=api_key)

    def generate(self, prompt: str, schema: type[Any]) -> Any:
        if not issubclass(schema, BaseModel):
            raise TypeError("schema must be a Pydantic BaseModel")
        schema_json = schema.model_json_schema()
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt + "\n\nReturn JSON matching this schema exactly:\n" + json.dumps(schema_json)}],
            response_format={"type": "json_schema", "json_schema": {"name": schema.__name__.lower(), "strict": True, "schema": schema_json}},
        )
        choice = response.choices[0]
        if choice.finish_reason == "length":
            raise TruncatedOutput("OpenAI stopped at the output-token limit.")
        content = choice.message.content
        if not content:
            raise ValueError("The model returned an empty response")
        try:
            return schema.model_validate(json.loads(content))
        except (json.JSONDecodeError, ValidationError) as exc:
            raise ValueError(f"The model response did not match {schema.__name__}") from exc
