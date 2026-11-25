import json
from typing import Any

from openai import OpenAI
from pydantic import BaseModel, ValidationError


class OpenAILLM:
    def __init__(self, model: str, api_key: str) -> None:
        self.model = model
        self.client = OpenAI(api_key=api_key)

    def generate(self, prompt: str, schema: type[Any]) -> Any:
        if not issubclass(schema, BaseModel):
            raise TypeError("schema must be a Pydantic BaseModel")
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
        )
        content = response.choices[0].message.content
        if not content:
            raise ValueError("The model returned an empty response")
        try:
            return schema.model_validate(json.loads(content))
        except (json.JSONDecodeError, ValidationError) as exc:
            raise ValueError(f"The model response did not match {schema.__name__}") from exc
