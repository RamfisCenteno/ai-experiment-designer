import argparse
import sys
from importlib.metadata import version

import httpx
from httpx_sse import SSEError

from pathlib import Path

from .auth import ConnectionFailure
from .auth.session import ChatGPTSession
from .openai_provider import OpenAIProvider

from .context_builder import ContextBuilder
from .chat import run_chat

def run(args: argparse.Namespace) -> None:
    if sys.platform != "win32":
        raise ConnectionFailure("Esta versión usa la protección de credenciales de Windows.")
    with httpx.Client(timeout=httpx.Timeout(90, connect=10), follow_redirects=False) as http:
        session = ChatGPTSession(http, args.profile)
        provider = OpenAIProvider(http, session)
        print(f"Perfil local: {args.profile}", file=sys.stderr)
        if args.command == "login":
            session.login()
            print("Identidad y permiso de uso del plan verificados.")
            print("Revisa el límite y desactiva el uso de créditos en https://chatgpt.com/settings/usage")
        elif args.command == "logout":
            session.logout()
            print("Sesión local cerrada.")
        elif args.command == "models":
            models = provider.models()
            if not models:
                raise ConnectionFailure("La cuenta no tiene modelos visibles.")
            for slug, name in models.items():
                print(f"{slug}\t{name}")
        elif args.command in ("ask", "chat"):

            if args.model not in provider.models():
                raise ConnectionFailure(
                    "Modelo no disponible. Consulta models."
                )

            builder = ContextBuilder(args.context)

            if args.command == "chat":
                run_chat(provider, args.model, builder)

            else:
                context = builder.build(args.message)

                response = provider.generate(
                    model=args.model,
                    **context,
                )

                print(response)

def main() -> None:
    parser = argparse.ArgumentParser(
        prog="experiment-designer",
        description="AI agent for business experiment design",
    )

    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {version('experiment-designer')}",
    )

    parser.add_argument("--profile", default="default", help="Local ChatGPT profile")
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("login", help="Continue with ChatGPT")
    commands.add_parser("models", help="List available ChatGPT models")
    ask = commands.add_parser("ask", help="Send a message using your ChatGPT plan")
    ask.add_argument("--model", required=True, help="Model ID shown by models")
    ask.add_argument("message", help="Test message without sensitive information")
    ask.add_argument("--context",type = Path ,help="Path to agent instructions")
    commands.add_parser("logout", help="Revoke and clear the local session")

    chat = commands.add_parser("chat",help="Start an interactive conversation",)
    chat.add_argument("--model", required=True)
    chat.add_argument("--context",type=Path,help="Path to agent instructions",)
    
    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        return
    try:
        run(args)
    except ConnectionFailure as exc:
        parser.exit(1, f"{exc}\n")
    except (httpx.HTTPError, SSEError) as exc:
        parser.exit(1, f"Error de conexión con OpenAI ({type(exc).__name__}).\n")
    except (ValueError, KeyError, TypeError, AttributeError):
        parser.exit(1, "Respuesta inesperada de OpenAI o sesión dañada.\n")
    except OSError:
        parser.exit(1, "No se pudo acceder al almacenamiento o al navegador local.\n")
    except KeyboardInterrupt:
        parser.exit(130, "Operación cancelada.\n")


if __name__ == "__main__":
    main()
