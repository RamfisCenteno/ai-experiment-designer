"""Direct Responses API adapter for the ChatGPT plan, without API keys."""

import json
import sys

import httpx
from httpx_sse import EventSource, connect_sse


from .auth import ConnectionFailure
from .auth.browser import RESOURCE
from .auth.session import ChatGPTSession

from .llm_response import LLMResponse, ToolCall


def _failure(code, status=None):
    if code == "subscription_sharing_usage_limit_exceeded" or status == 429:
        return ConnectionFailure("Límite alcanzado. Revisa https://chatgpt.com/settings/usage")
    if code == "subscription_sharing_usage_unavailable" or status == 503:
        return ConnectionFailure("Uso del plan temporalmente no disponible. Intenta más tarde.")
    if code == "subscription_sharing_user_not_eligible":
        return ConnectionFailure("La cuenta o el espacio de trabajo no es elegible.")
    if status == 401:
        return ConnectionFailure("Sesión rechazada. Verifica los permisos y ejecuta login.")
    if status == 403:
        return ConnectionFailure("Acceso denegado por el modelo, el plan o el espacio de trabajo.")
    suffix = f" (HTTP {status})" if status else ""
    return ConnectionFailure(f"OpenAI no completó la solicitud{suffix}.")


def _check(response: httpx.Response):
    if not response.is_success:
        response.read()
        try:
            error = response.json().get("error")
            code = error.get("code") if isinstance(error, dict) else error
        except (AttributeError, ValueError):
            code = None
        raise _failure(code, response.status_code)


def _events(stream: EventSource):
    """Use the normal streaming reader, or validate a buffered HTTP response."""
    response = stream.response
    media_type = response.headers.get("content-type", "").partition(";")[0].strip()
    if media_type != "text/event-stream":
        # Some transports buffer the stream or omit the SSE content type.
        body = response.read().decode("utf-8-sig").strip()
        if body.startswith(("event:", "data:", ":")):
            print("Flujo SSE recibido sin la cabecera habitual.", file=sys.stderr)
            stream = EventSource(httpx.Response(
                200, headers={"content-type": "text/event-stream"}, text=body + "\n\n"
            ))
        elif body.startswith(("{", "[")):
            print("Respuesta JSON recibida en lugar de un flujo SSE.", file=sys.stderr)
            data = json.loads(body)
            if isinstance(data, list):
                yield from data
            elif data.get("type", "").startswith("response."):
                yield data
            elif data.get("error"):
                raise _failure(data["error"].get("code"))
            elif data.get("object") == "response" and data.get("status") == "completed":
                yield {"type": "response.completed", "response": data}
            else:
                raise ConnectionFailure("Respuesta JSON sin confirmación de finalización.")
            return
        else:
            raise ConnectionFailure(
                f"HTTP {response.status_code}, formato inesperado ({len(body)} caracteres)."
            )
    for event in stream.iter_sse():
        if not event.data:
            continue
        if event.data == "[DONE]":
            break
        data = event.json()
        data.setdefault("type", event.event)
        yield data


def _completed_text(response: dict) -> str:
    return "".join(
        part["text"]
        for item in response.get("output", []) if item.get("type") == "message"
        for part in item.get("content", []) if part.get("type") == "output_text"
    )


class OpenAIProvider:
    def __init__(self, http: httpx.Client, session: ChatGPTSession):
        self.http = http
        self.session = session

    def _headers(self):
        return {"Authorization": f"Bearer {self.session.access_token()}"}

    def models(self) -> dict[str, str]:
        response = self.http.get(f"{RESOURCE}/models", headers=self._headers())
        _check(response)
        return {
            model["slug"]: model.get("display_name", model["slug"])
            for model in response.json()["models"] if model.get("visibility") == "list"
        }

    def generate(
        self,
        message: str,
        model: str,
        *,
        instructions: str | None = None,
        history: list[dict[str, str]] | None = None,
        ) -> str:

        response = self.request(
            message=message,
            model=model,
            instructions=instructions,
            history=history,
        )

        return response.text


    def request(self, message: str, model: str, *, instructions: str | None = None,
                 history: list[dict[str, str]] | None = None,
                 tools: list[dict] | None = None) -> LLMResponse:
        messages = [
            *(history or []),
            {"role": "user", "content": message},
        ]
        return self.request_items(
            messages,
            model,
            instructions=instructions,
            tools=tools,
        )

    def request_items(self, input_items: list[dict], model: str, *,
                       instructions: str | None = None,
                       tools: list[dict] | None = None
        ) -> LLMResponse:
    
        payload = {
            "model": model,
            "input": input_items,
            "store": False,
            "stream": True,
        }

        if tools:
            payload["tools"] = tools

        if instructions is not None:
            payload["instructions"] = instructions
        # Buffer deltas until completion. A quota error can arrive mid-stream.
        chunks = []
        finished_items = []
        with connect_sse(self.http, "POST", f"{RESOURCE}/responses",
                         headers=self._headers(), json=payload) as stream:
            _check(stream.response)
            for data in _events(stream):
                kind = data.get("type")
                if kind == "response.output_text.delta":
                    chunks.append(data["delta"])
                elif kind == "response.output_item.done":
                    finished_items.append(data["item"])
                elif kind == "response.completed":
                    response = data.get("response", {})
                    if response.get("status", "completed") != "completed" or response.get("error"):
                        raise ConnectionFailure("OpenAI no confirmó la finalización.")
                    items = response.get("output") or finished_items
                    text = _completed_text({"output": items}) or "".join(chunks)
                    tool_calls = []
                    for item in items:
                        if item["type"] == "function_call":

                            tool_call = ToolCall(
                                call_id=item["call_id"],
                                name=item["name"],
                                namespace=item.get("namespace"),
                                arguments=json.loads(item["arguments"]),
                            )

                            tool_calls.append(tool_call)
                    
                    if not text and not tool_calls:
                        raise ConnectionFailure("Respuesta vacía.")


                    return LLMResponse(text=text,tool_calls=tool_calls, output_items=items)

                elif kind == "response.incomplete":
                    raise ConnectionFailure("Respuesta incompleta. Se descartó el texto parcial.")
                elif kind in ("response.failed", "error"):
                    error = data.get("response", data).get("error") or data
                    raise _failure(error.get("code"))
        raise ConnectionFailure("Conexión interrumpida antes de response.completed.")
