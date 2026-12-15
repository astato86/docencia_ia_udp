"""Cliente mínimo de OpenRouter (librería estándar). La clave solo vive en variables de entorno del servidor."""
import json
import logging
import os
import re
import urllib.error
import urllib.request

API_URL = "https://openrouter.ai/api/v1/chat/completions"


class LlmError(RuntimeError):
    """Falla del proveedor de IA. El mensaje es interno: nunca se muestra al usuario."""


def model_for(agent_env: str) -> list[str]:
    """Modelos a intentar para un agente: el suyo y luego el de respaldo (si es distinto)."""
    primary = os.environ.get(agent_env, "").strip()
    # Los modelos aprobados para generación no se heredan en evaluación académica.
    fallback_env = "GRADING_FALLBACK_MODEL" if agent_env == "GRADING_AGENT_MODEL" else "FALLBACK_AGENT_MODEL"
    fallback = os.environ.get(fallback_env, "").strip()
    models = [model for model in (primary, fallback) if model]
    if not models:
        raise LlmError(f"Falta configurar {agent_env} en .env.local")
    return list(dict.fromkeys(models))


def require_policy() -> None:
    """Ninguna llamada de IA (texto o imagen) sale sin la declaración de la política institucional."""
    if os.environ.get("AI_POLICY_APPROVED", "").strip() != "1":
        raise LlmError("La solución de IA no está habilitada por la política institucional.")
    if not os.environ.get("AI_POLICY_OWNER", "").strip() or not os.environ.get("AI_POLICY_PURPOSE", "").strip():
        raise LlmError("Falta registrar el propietario y la finalidad institucional del uso de IA.")


def complete(messages: list[dict], model: str, temperature: float, max_tokens: int) -> str:
    require_policy()
    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        raise LlmError("Falta OPENROUTER_API_KEY en .env.local")
    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
    }
    request = urllib.request.Request(API_URL, data=json.dumps(payload).encode("utf-8"), method="POST", headers={
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "X-Title": "Aula Actividades IA (MVP)",
    })
    timeout = float(os.environ.get("AGENT_TIMEOUT_SECONDS", "60"))
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        raise LlmError(f"OpenRouter HTTP {error.code} con {model}") from None
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
        raise LlmError(f"OpenRouter sin respuesta válida con {model}: {type(error).__name__}") from None
    usage = data.get("usage") if isinstance(data, dict) else None
    if isinstance(usage, dict):
        metrics = {k: usage[k] for k in ("prompt_tokens", "completion_tokens", "cost")
                   if type(usage.get(k)) in (int, float)}
        logging.getLogger("agents").info("OpenRouter %s: %s", model, metrics)
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise LlmError(f"Respuesta sin contenido de {model}") from None
    if not isinstance(content, str) or not content.strip():
        raise LlmError(f"Respuesta vacía de {model}")
    return content


def parse_json_object(text: str) -> dict:
    """Extrae el objeto JSON de la respuesta, tolerando bloques ```json."""
    cleaned = re.sub(r"^\s*```(?:json)?|```\s*$", "", text.strip(), flags=re.IGNORECASE).strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("La respuesta no contiene un objeto JSON.")
    value = json.loads(cleaned[start:end + 1])
    if not isinstance(value, dict):
        raise ValueError("La respuesta no es un objeto JSON.")
    return value
