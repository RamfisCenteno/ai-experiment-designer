"""Exercise the real callback and Windows store with synthetic identities only."""

import io
import json
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from experiment_designer.auth import ConnectionFailure
from experiment_designer.auth.browser import ISSUER, PLAN_SCOPE, RESOURCE
from experiment_designer.auth.pkce import generate_code_challenge
from experiment_designer.auth.session import ChatGPTSession
from experiment_designer.auth.storage import SessionStore
from experiment_designer.openai_provider import OpenAIProvider


@unittest.skipUnless(sys.platform == "win32", "Windows session storage")
class ConnectionTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(patch("experiment_designer.auth.browser.LOGIN_TIMEOUT", 5))
        root = self.enterContext(tempfile.TemporaryDirectory())
        self.store = SessionStore(Path(root))
        self.http = self.enterContext(httpx.Client(transport=httpx.MockTransport(self.respond)))
        self.session = ChatGPTSession(self.http, store=self.store)
        self.provider = OpenAIProvider(self.http, self.session)
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.nonce_override = None
        self.scopes = PLAN_SCOPE + " offline_access"
        self.terminal = {"type": "response.completed"}
        self.media_type = "text/event-stream"
        self.enterContext(patch("experiment_designer.auth.browser.webbrowser.open", self.browser))

    def browser(self, url):
        self.query = parse_qs(urlsplit(url).query)
        self.assertEqual(self.query["client_id"], ["dynamic_agent_client"])
        self.assertEqual(self.query["ext_agent_host_id"], [self.store.read()["host_id"]])
        self.assertEqual(self.query["code_challenge_method"], ["S256"])
        self.results = []

        def callback():
            with httpx.Client(trust_env=False) as client:
                for state in ("wrong", self.query["state"][0]):
                    response = client.get(self.query["redirect_uri"][0], params={
                        "state": state, "code": "fake", "client_id": "test-client",
                    })
                    self.results.append(response.status_code)

        worker = threading.Thread(target=callback, daemon=True)
        worker.start()
        self.addCleanup(worker.join, 5)
        self.worker = worker
        return True

    def respond(self, request):
        path = request.url.path
        if path == "/.well-known/openid-configuration":
            return httpx.Response(200, json={
                "issuer": ISSUER, "jwks_uri": ISSUER + "/keys",
                "revocation_endpoint": ISSUER + "/revoke",
            })
        if path == "/keys":
            jwk = jwt.algorithms.RSAAlgorithm.to_jwk(self.key.public_key(), as_dict=True)
            return httpx.Response(200, json={"keys": [dict(jwk, kid="test")]})
        if path == "/api/accounts/oauth/token":
            form = parse_qs(request.content.decode())
            self.assertEqual(form["client_id"], ["test-client"])
            self.assertEqual(form["resource"], [RESOURCE])
            tokens = dict(token_type="Bearer", access_token="fake-access", scope=self.scopes,
                          expires_in=3600, refresh_token="fake-refresh")
            if form["grant_type"] == ["authorization_code"]:
                self.assertEqual(form["redirect_uri"], self.query["redirect_uri"])
                self.assertEqual(generate_code_challenge(form["code_verifier"][0]),
                                 self.query["code_challenge"][0])
                tokens["id_token"] = jwt.encode({
                    "iss": ISSUER, "aud": "test-client", "sub": "test-user",
                    "exp": int(time.time()) + 600, "iat": int(time.time()),
                    "nonce": self.nonce_override or self.query["nonce"][0],
                }, self.key, algorithm="RS256", headers={"kid": "test"})
            else:
                self.assertEqual(form["refresh_token"], ["fake-refresh"])
                tokens.update(access_token="next-access", refresh_token="next-refresh")
            return httpx.Response(200, json=tokens)
        if path == "/revoke":
            self.assertIn(b"token=next-refresh", request.content)
            return httpx.Response(200)
        self.assertEqual(request.headers["authorization"], "Bearer fake-access")
        if path == "/v1/models":
            return httpx.Response(200, json={"models": [
                {"slug": "demo", "visibility": "list"}, {"slug": "hidden", "visibility": "hide"},
            ]})
        self.assertEqual(path, "/v1/responses")
        body = json.loads(request.content)
        self.assertFalse(body["store"])
        self.assertTrue(body["stream"])
        events = [{"type": "response.output_text.delta", "delta": "OK"}]
        if self.terminal:
            events.append(self.terminal)
        if self.media_type == "application/json":
            return httpx.Response(200, json={
                "object": "response", "status": "completed" if self.terminal else "incomplete",
                "output": [{"type": "message", "content": [{"type": "output_text", "text": "OK"}]}],
            })
        return httpx.Response(200, headers={"content-type": self.media_type},
                              text="".join(f"data: {json.dumps(e)}\n\n" for e in events))

    def test_login_inference_refresh_logout(self):
        self.session.login()
        self.worker.join(5)
        self.assertEqual(self.results, [400, 200])
        self.assertNotIn(b"fake-access", self.store.path.read_bytes())
        self.assertEqual(self.provider.models(), {"demo": "demo"})
        self.assertEqual(self.provider.generate("Hola", "demo"), "OK")
        state = self.store.read()
        state["profiles"]["default"]["session"]["expires_at"] = 0
        self.store.save(state)
        self.assertEqual(self.session.access_token(), "next-access")
        self.session.logout()
        with self.assertRaises(ConnectionFailure):
            self.session.access_token()

    def test_wrong_nonce(self):
        self.nonce_override = "wrong"
        with self.assertRaisesRegex(ConnectionFailure, "identidad"):
            self.session.login()
        self.assertNotIn("session", self.store.read()["profiles"]["default"])

    def test_identity_without_permission(self):
        self.scopes = "openid"
        with self.assertRaisesRegex(ConnectionFailure, "permiso"):
            self.session.login()
        with self.assertRaises(ConnectionFailure):
            self.provider.models()

    def test_discard_partial_answer(self):
        self.session.login()
        for self.terminal in (None, {"type": "response.failed", "response": {
            "error": {"code": "subscription_sharing_usage_limit_exceeded"}
        }}):
            with self.assertRaises(ConnectionFailure):
                self.provider.generate("Hola", "demo")

    def test_buffered_responses_require_completion(self):
        self.session.login()
        with redirect_stderr(io.StringIO()):
            for self.media_type in ("text/plain", "application/json"):
                self.terminal = {"type": "response.completed"}
                self.assertEqual(self.provider.generate("Hola", "demo"), "OK")
                self.terminal = None
                with self.assertRaises(ConnectionFailure):
                    self.provider.generate("Hola", "demo")
