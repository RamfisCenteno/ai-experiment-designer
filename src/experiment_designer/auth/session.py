"""OpenAI public-client OAuth. Keep registration across logout and token rotation."""

import time

import httpx
import jwt

from . import ConnectionFailure
from .browser import ISSUER, PLAN_SCOPE, RESOURCE, authorize
from .storage import SessionStore


def discovery(http: httpx.Client) -> dict:
    response = http.get(f"{ISSUER}/.well-known/openid-configuration")
    response.raise_for_status()
    config = response.json()
    if config["issuer"] != ISSUER or any(
        not config[key].startswith(ISSUER + "/") for key in ("jwks_uri", "revocation_endpoint")
    ):
        raise ConnectionFailure("Metadatos de identidad inesperados.")
    return config


def verify_identity(http, token, client_id, nonce):
    response = http.get(discovery(http)["jwks_uri"])
    response.raise_for_status()
    try:
        kid = jwt.get_unverified_header(token)["kid"]
        key = jwt.PyJWKSet.from_dict(response.json())[kid]
        claims = jwt.decode(
            token, key.key, algorithms=["RS256"], issuer=ISSUER, audience=client_id,
            options={"require": ["iss", "aud", "sub", "exp", "iat", "nonce"]},
        )
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        raise ConnectionFailure("No se pudo verificar la identidad de OpenAI.") from None
    if claims["nonce"] != nonce or not claims["sub"] or claims.get("azp", client_id) != client_id:
        raise ConnectionFailure("La identidad no corresponde a este inicio de sesión.")
    return claims["sub"]


def token_request(http, grant_type, **fields):
    response = http.post(
        f"{ISSUER}/api/accounts/oauth/token",
        data=dict(grant_type=grant_type, resource=RESOURCE, **fields),
    )
    if response.is_error:
        if response.status_code in (400, 401) and response.json().get("error") in {
            "invalid_grant", "invalid_refresh_token", "refresh_token_expired",
            "refresh_token_invalidated", "refresh_token_reused", "refresh_token_invalid",
            "token_expired",
        }:
            raise ExpiredGrant("Autorización vencida o inválida. Ejecuta login de nuevo.")
        raise ConnectionFailure(f"OpenAI rechazó el intercambio OAuth (HTTP {response.status_code}).")
    data = response.json()
    if data["token_type"].lower() != "bearer" or not data["access_token"]:
        raise ConnectionFailure("OpenAI no devolvió credenciales utilizables.")
    return data


class ExpiredGrant(ConnectionFailure):
    pass


def credentials(tokens, previous=None):
    previous = previous or {}
    scopes = tokens["scope"].split() if "scope" in tokens else previous.get("scopes", [])
    if "offline_access" in scopes and not tokens.get("refresh_token"):
        raise ConnectionFailure("OpenAI no entregó el token de renovación esperado.")
    return {
        "access_token": tokens["access_token"],
        "refresh_token": tokens.get("refresh_token"),
        "id_token": previous.get("id_token") or tokens["id_token"],
        "scopes": scopes,
        "expires_at": time.time() + int(tokens["expires_in"]),
    }


class ChatGPTSession:
    def __init__(self, http: httpx.Client, profile="default", store=None):
        self.http = http
        self.profile = profile
        self.store = store or SessionStore()

    def login(self):
        with self.store.locked():
            state = self.store.read()
            self.store.save(state)  # Persist the host ID before opening the browser.
            profiles = state["profiles"]
            current = profiles.get(self.profile, {})
            grant = authorize(state["host_id"], current.get("client_id"))
            nonce = grant.pop("nonce")
            client_id = grant["client_id"]
            if any(
                p["client_id"] == client_id
                for label, p in profiles.items() if label != self.profile
            ):
                raise ConnectionFailure("Este registro ya pertenece a otro perfil.")
            if not current:
                # Preserve a new registration even if the code expires during exchange.
                profiles[self.profile] = {"client_id": client_id}
                self.store.save(state)
            tokens = token_request(self.http, "authorization_code", **grant)
            subject = verify_identity(self.http, tokens["id_token"], client_id, nonce)
            if current.get("sub", subject) != subject:
                raise ConnectionFailure("La cuenta no coincide con el perfil guardado.")
            session = credentials(tokens)
            profiles[self.profile] = dict(client_id=client_id, sub=subject, session=session)
            self.store.save(state)
            if PLAN_SCOPE not in session["scopes"]:
                raise ConnectionFailure("Identidad verificada, pero falta permiso para usar el plan.")

    def access_token(self):
        with self.store.locked():
            state = self.store.read()
            record = state["profiles"].get(self.profile, {})
            session = record.get("session")
            if not session:
                raise ConnectionFailure("Sin sesión para este perfil. Ejecuta login.")
            if PLAN_SCOPE not in session["scopes"]:
                raise ConnectionFailure("Este perfil no ha autorizado el uso del plan ChatGPT.")
            if session["expires_at"] <= time.time() + 60:
                if not session["refresh_token"]:
                    raise ConnectionFailure("La sesión requiere un nuevo login.")
                try:
                    tokens = token_request(
                        self.http, "refresh_token",
                        refresh_token=session["refresh_token"], client_id=record["client_id"],
                    )
                except ExpiredGrant:
                    del record["session"]
                    self.store.save(state)
                    raise
                record["session"] = session = credentials(tokens, session)
                self.store.save(state)
                if PLAN_SCOPE not in session["scopes"]:
                    raise ConnectionFailure("El plan ya no está autorizado.")
            return session["access_token"]

    def logout(self):
        with self.store.locked():
            state = self.store.read()
            record = state["profiles"].get(self.profile, {})
            session = record.pop("session", None)
            if not session:
                return
            try:
                if session["refresh_token"]:
                    for attempt in range(2):
                        try:
                            endpoint = discovery(self.http)["revocation_endpoint"]
                            response = self.http.post(endpoint, data={
                                "client_id": record["client_id"], "token": session["refresh_token"],
                                "token_type_hint": "refresh_token",
                            })
                            response.raise_for_status()
                            break
                        except httpx.HTTPStatusError as exc:
                            if attempt or exc.response.status_code < 500:
                                raise
                        except httpx.TransportError:
                            if attempt:
                                raise
                        time.sleep(1)
            except (httpx.HTTPError, ValueError, KeyError, ConnectionFailure):
                raise ConnectionFailure(
                    "Sesión borrada localmente. Revocación sin confirmar. "
                    "Desconecta la aplicación desde los ajustes de ChatGPT."
                ) from None
            finally:
                self.store.save(state)
