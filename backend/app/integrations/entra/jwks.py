"""Cached OIDC discovery and JWKS signing key provider for Microsoft Entra issuers."""

import time
from collections.abc import Callable
from typing import Any

import httpx
from jwt.algorithms import RSAAlgorithm

from app.core.exceptions import AuthenticationError


class EntraJwksProvider:
    """Fetches and caches JWKS signing keys from Entra ID / Entra External ID OIDC metadata."""

    def __init__(
        self,
        *,
        cache_ttl_seconds: int = 3600,
        timeout_seconds: float = 5.0,
        client_factory: Callable[[], httpx.AsyncClient] | None = None,
    ) -> None:
        self._cache_ttl_seconds = cache_ttl_seconds
        self._timeout_seconds = timeout_seconds
        self._client_factory = client_factory
        self._cache: dict[str, tuple[float, dict[str, Any]]] = {}

    def clear_cache(self) -> None:
        """Invalidate all cached JWKS entries."""
        self._cache.clear()

    async def get_signing_key(
        self,
        *,
        issuer: str,
        kid: str,
        metadata_url: str | None = None,
        jwks_uri: str | None = None,
    ) -> Any:
        """Resolve an RSA public key by `kid` for the given trusted Entra issuer."""
        cache_key = f"{issuer.rstrip('/')}|{jwks_uri or metadata_url or ''}"
        keys = await self._get_jwks_for_issuer(
            issuer=issuer,
            cache_key=cache_key,
            metadata_url=metadata_url,
            jwks_uri=jwks_uri,
        )
        jwk = keys.get(kid)
        if jwk is None:
            # Refresh once in case of Entra signing-key rotation
            self._cache.pop(cache_key, None)
            keys = await self._get_jwks_for_issuer(
                issuer=issuer,
                cache_key=cache_key,
                metadata_url=metadata_url,
                jwks_uri=jwks_uri,
            )
            jwk = keys.get(kid)

        if jwk is None:
            raise AuthenticationError("Unable to find matching JWT signing key.")

        return RSAAlgorithm.from_jwk(jwk)

    def _build_client(self) -> httpx.AsyncClient:
        if self._client_factory is not None:
            return self._client_factory()
        return httpx.AsyncClient(timeout=self._timeout_seconds)

    async def _get_jwks_for_issuer(
        self,
        *,
        issuer: str,
        cache_key: str,
        metadata_url: str | None,
        jwks_uri: str | None,
    ) -> dict[str, Any]:
        now = time.monotonic()
        cached = self._cache.get(cache_key)
        if cached is not None and cached[0] > now:
            return cached[1]

        discovery_url = metadata_url or f"{issuer.rstrip('/')}/.well-known/openid-configuration"
        try:
            async with self._build_client() as client:
                resolved_jwks_uri = jwks_uri
                if not resolved_jwks_uri:
                    discovery_resp = await client.get(discovery_url)
                    discovery_resp.raise_for_status()
                    metadata = discovery_resp.json()
                    meta_issuer = metadata.get("issuer")
                    if isinstance(meta_issuer, str) and meta_issuer.rstrip("/") != issuer.rstrip(
                        "/"
                    ):
                        raise AuthenticationError("OIDC metadata issuer mismatch.")
                    raw_jwks_uri = metadata.get("jwks_uri")
                    if not isinstance(raw_jwks_uri, str) or not raw_jwks_uri:
                        raise AuthenticationError("OIDC metadata missing jwks_uri.")
                    resolved_jwks_uri = raw_jwks_uri

                jwks_resp = await client.get(resolved_jwks_uri)
                jwks_resp.raise_for_status()
                raw_keys = jwks_resp.json().get("keys", [])
        except httpx.HTTPError as exc:
            raise AuthenticationError("Failed to retrieve identity provider signing keys.") from exc

        indexed = {
            str(key["kid"]): key
            for key in raw_keys
            if isinstance(key, dict)
            and isinstance(key.get("kid"), str)
            and key.get("kty", "RSA") == "RSA"
        }
        self._cache[cache_key] = (now + self._cache_ttl_seconds, indexed)
        return indexed
