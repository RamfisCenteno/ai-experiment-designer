"""Inspect one Responses API turn. Preview locally, or pass --live to send it."""

import argparse
import json
from pathlib import Path

import httpx
from httpx_sse import SSEError, connect_sse

from experiment_designer.auth import ConnectionFailure
from experiment_designer.auth.browser import RESOURCE
from experiment_designer.auth.session import ChatGPTSession
from experiment_designer.context_builder import ContextBuilder
from experiment_designer.openai_provider import _check, _events
from experiment_designer.tools.schemas import get_experiment_tools

CONTEXT = Path(__file__).resolve().parents[1] / "context" / "experiment_designer.md"
MESSAGE = (
    "Confirmo que la unidad de asignación es la agencia y que participan 29 agencias. "
    "Registra lo confirmado. Un aumento del 8 % sigue en discusión."
)


def build_payload() -> dict:
    context = ContextBuilder(CONTEXT).build(MESSAGE)
    return {
        "model": "gpt-6.2-sol",
        "instructions": context["instructions"],
        "input": [{"role": "user", "content": context["message"]}],
        "tools": get_experiment_tools(),
        "store": False,
        "stream": True,
    }


def request_output(payload: dict) -> list[dict]:
    # Reuse authentication and SSE parsing, bypassing the text-only generate().
    with httpx.Client(timeout=60) as http:
        session = ChatGPTSession(http)
        headers = {"Authorization": f"Bearer {session.access_token()}"}
        with connect_sse(http, "POST", f"{RESOURCE}/responses", headers=headers, json=payload) as stream:
            _check(stream.response)
            finished_items = []
            for event in _events(stream):
                kind = event["type"]
                if kind == "response.output_item.done":
                    finished_items.append(event["item"])
                elif kind == "response.completed":
                    response = event["response"]
                    if response.get("status") != "completed" or response.get("error"):
                        raise ConnectionFailure("La respuesta no terminó correctamente.")
                    # These are two views of the same items. Never count them twice.
                    return response.get("output") or finished_items
                elif kind in ("error", "response.failed", "response.incomplete"):
                    raise ConnectionFailure(f"OpenAI interrumpió la consulta ({kind}).")
    raise ConnectionFailure("El flujo terminó sin response.completed.")


def inspect_output(items: list[dict]) -> None:
    calls = 0
    for item in items:
        if item["type"] not in ("function_call", "message"):
            continue
        print("\n2. Elemento original de output")
        print(json.dumps(item, indent=2, ensure_ascii=False))
        if item["type"] == "function_call":
            calls += 1
            arguments = json.loads(item["arguments"])
            print("\n3. arguments después de json.loads()")
            print(json.dumps(arguments, indent=2, ensure_ascii=False))
    print(f"\nLlamadas propuestas: {calls}. Herramientas ejecutadas: 0.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Enviar una consulta con tu plan ChatGPT")
    args = parser.parse_args()
    payload = build_payload()
    print("1. Solicitud sin cabeceras de autenticación")
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    if not args.live:
        print("\nVista local. Agrega --live para consultar a GPT.")
        return
    try:
        inspect_output(request_output(payload))
    except ConnectionFailure as exc:
        parser.exit(1, f"{exc}\n")
    except (httpx.HTTPError, SSEError, ValueError, KeyError, TypeError) as exc:
        parser.exit(1, f"No se pudo completar la inspección ({type(exc).__name__}).\n")


if __name__ == "__main__":
    main()
