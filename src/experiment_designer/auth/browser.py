"""One browser authorization attempt, with a short-lived loopback callback."""

import secrets
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit

from . import ConnectionFailure
from .pkce import generate_code_challenge, generate_code_verifier

ISSUER = "https://auth.openai.com"
RESOURCE = "https://api.openai.com/v1"
PLAN_SCOPE = "chatgpt.tokens.use.direct"
DYNAMIC = "dynamic_agent_client"
CALLBACK = "/auth/callback"
LOGIN_TIMEOUT = 300


def authorize(host_id: str, client_id: str | None = None) -> dict:
    state = secrets.token_urlsafe(32)
    verifier = generate_code_verifier()
    nonce = secrets.token_urlsafe(32)
    result = {}

    class Callback(BaseHTTPRequestHandler):
        timeout = 3

        def log_message(self, *args):
            # The default request log exposes the authorization code.
            pass

        def do_GET(self):
            url = urlsplit(self.path)
            if url.path != CALLBACK or self.headers.get("Host") != address:
                self.send_error(404)
                return
            params = parse_qs(url.query, keep_blank_values=True)
            if params.get("state") != [state] or any(len(v) != 1 for v in params.values()):
                self.send_error(400)
                return
            result.update({k: v[0] for k, v in params.items()})
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(b"AI Experiment Designer: vuelve a la terminal para ver el resultado.")

    with HTTPServer(("127.0.0.1", 0), Callback) as server:
        address = f"127.0.0.1:{server.server_port}"
        redirect = f"http://{address}{CALLBACK}"
        query = {
            "client_id": client_id or DYNAMIC,
            "ext_agent_host_id": host_id,
            "response_type": "code",
            "redirect_uri": redirect,
            "resource": RESOURCE,
            "scope": f"openid profile email offline_access resource.invoke {PLAN_SCOPE}",
            "state": state,
            "nonce": nonce,
            "code_challenge": generate_code_challenge(verifier),
            "code_challenge_method": "S256",
        }
        if not client_id:
            query["agent_name_hint"] = "AI Experiment Designer"
        print("Continue with ChatGPT — completa el inicio en el navegador (5 min).", flush=True)
        if not webbrowser.open(f"{ISSUER}/api/accounts/authorize?{urlencode(query)}"):
            raise ConnectionFailure("No se pudo abrir el navegador predeterminado.")
        deadline = time.monotonic() + LOGIN_TIMEOUT
        server.timeout = 1
        while not result:
            if time.monotonic() >= deadline:
                raise ConnectionFailure("Expiró el inicio de sesión. Vuelve a ejecutar login.")
            server.handle_request()

    if "error" in result:
        raise ConnectionFailure("Autorización cancelada o rechazada por OpenAI.")
    issued = result.get("client_id", client_id)
    if not issued or issued == DYNAMIC or (client_id and issued != client_id):
        raise ConnectionFailure("El registro OAuth no devolvió un cliente válido.")
    if not result.get("code"):
        raise ConnectionFailure("OpenAI no devolvió un código de autorización.")
    return dict(
        client_id=issued, code=result["code"], redirect_uri=redirect,
        code_verifier=verifier, nonce=nonce,
    )
