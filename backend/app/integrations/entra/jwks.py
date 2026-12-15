"""Cached OIDC discovery and JWKS signing key provider for Microsoft Entra issuers."""

import time
from typing import Any

import httpx
from jwt.algorithms import RSAAlgorithm

from app.core.exceptions import AuthenticationError


class EntraJwksProvider:
    """Fetches and caches JWKS signing keys from Entra ID / Entra External ID OIDC metadata."""

    def __init__(self, *, cache_ttl_seconds: int = 3600, timeout_seconds: float = 5.0) -> None:
        self._cache_ttl_seconds = cache_ttl_seconds
        self._timeout_seconds = timeout_seconds
        self._cache: dict[str, tuple[float, dict[str, Any]]] = {}

    async def get_signing_key(self, *, issuer: str, kid: str) -> Any:
        """Resolve an RSA public key by `kid` for the given trusted Entra issuer."""
        keys = await self._get_jwks_for_issuer(issuer)
        jwk = keys.get(kid)
        if jwk is None:
            # Refresh once in case of Entra key rotation
            self._cache.pop(issuer, None)
            keys = await self._get_jwks_for_issuer(issuer)
            jwk = keys.get(kid)

        if jwk is None:
            raise AuthenticationError("Unable to find matching JWT signing key.")

        return RSAAlgorithm.from_jwk(jwk)

    async def _get_jwks_for_issuer(self, issuer: str) -> dict[str, Any]:
        now = time.monotonic()
        cached = self._cache.get(issuer)
        if cached is not None and cached[0] > now:
            return cached[1]

        discovery_url = f"{issuer.rstrip('/')}/.well-known/openid-configuration"
        try:
            async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
                discovery_resp = await client.get(discovery_url)
                discovery_resp.raise_for_status()
                jwks_uri = discovery_resp.json().get("jwks_uri")
                if not isinstance(jwks_uri, str) or not jwks_uri:
                    raise AuthenticationError("OIDC metadata missing jwks_uri.")

                jwks_resp = await client.get(jwks_uri)
                jwks_resp.raise_for_status()
                raw_keys = jwks_resp.json().get("keys", [])
        except httpx.HTTPError as exc:
            raise AuthenticationError("Failed to retrieve identity provider signing keys.") from exc

        indexed = {
            str(key["kid"]): key
            for key in raw_keys
            if isinstance(key, dict) and isinstance(key.get("kid"), str)
        }
        self._cache[issuer] = (now + self._cache_ttl_seconds, indexed)
        return indexed
