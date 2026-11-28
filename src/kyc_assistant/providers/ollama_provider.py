import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from typing import Any
from pydantic import BaseModel, ValidationError
from kyc_assistant.errors import TruncatedOutput

class OllamaConnectionError(RuntimeError):
    pass

class OllamaLLM:
    def __init__(self, model: str, base_url: str = "http://localhost:11434", num_ctx: int = 4096, num_predict: int = 2048) -> None:
        self.model=model
        self.base_url=base_url.rstrip("/")
        self.num_ctx=num_ctx
        self.num_predict=num_predict

    def _send(self, payload: dict[str, Any]) -> dict[str, Any]:
        request=Request(self.base_url+"/api/chat",data=json.dumps(payload).encode("utf-8"),headers={"Content-Type":"application/json"},method="POST")
        with urlopen(request,timeout=300) as response:
            return json.loads(response.read().decode("utf-8"))

    def generate(self, prompt: str, schema: type[Any]) -> Any:
        if not issubclass(schema,BaseModel):
            raise TypeError("schema must be a Pydantic BaseModel")
        payload={
            "model":self.model,
            "messages":[{"role":"user","content":prompt+"\n\nReturn a concise response matching this JSON schema exactly:\n"+json.dumps(schema.model_json_schema())}],
            "format":schema.model_json_schema(),
            "stream":False,
            "options":{"temperature":0.15,"repeat_penalty":1.05,"repeat_last_n":128,"num_ctx":self.num_ctx,"num_predict":self.num_predict},
        }
        if self.model.lower().startswith(("qwen3", "deepseek-r1", "gpt-oss")):
            payload["think"] = False
        try:
            body=self._send(payload)
        except HTTPError as exc:
            detail=exc.read().decode("utf-8",errors="replace")
            if "token repeat limit reached" in detail.lower():
                # Small local models can get trapped in deterministic JSON loops; retry once with more varied sampling.
                payload["messages"][0]["content"] += "\nKeep all text short. Fill each required field once and stop immediately after valid JSON."
                payload["options"]={"temperature":0.3,"repeat_penalty":1.05,"repeat_last_n":128,"num_ctx":self.num_ctx,"num_predict":self.num_predict}
                try:
                    body=self._send(payload)
                except HTTPError as retry_exc:
                    retry_detail=retry_exc.read().decode("utf-8",errors="replace")
                    raise OllamaConnectionError("The local model repeated its output and could not finish. This 0.6B model may be too small for this step. Try `ollama pull qwen3:1.7b` and set LLM_MODEL=qwen3:1.7b in .env, if your PC has enough available memory.") from retry_exc
            else:
                raise OllamaConnectionError(f"Ollama request failed ({exc.code}): {detail[:500]}") from exc
        except URLError as exc:
            raise OllamaConnectionError("Cannot reach Ollama at "+self.base_url+". Start the Ollama app and pull model `"+self.model+"`.") from exc
        if body.get("done_reason") == "length":
            raise TruncatedOutput(f"Ollama stopped at the output limit ({self.num_predict} tokens).")
        content=body.get("message",{}).get("content","")
        try:
            return schema.model_validate_json(content)
        except (ValidationError,ValueError) as exc:
            raise ValueError(f"Ollama response did not match {schema.__name__}") from exc

def ollama_model_available(model: str, base_url: str = "http://localhost:11434") -> tuple[bool,str]:
    request=Request(base_url.rstrip("/")+"/api/tags",method="GET")
    try:
        with urlopen(request,timeout=1.5) as response:
            models=json.loads(response.read().decode("utf-8")).get("models",[])
    except Exception:
        return False,"Ollama is not running. Open the Ollama app, then retry."
    names={item.get("name","") for item in models}
    latest_alias = ":" not in model and model + ":latest" in names
    if model not in names and not latest_alias:
        return False,f"Model {model} is not downloaded. In PowerShell run: ollama pull {model}"
    return True,""
