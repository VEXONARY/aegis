"""Adaptador `ProviderGateway`: PostgreSQL genérico y Management API de Supabase.

Los módulos se consultan en cada llamada (`registry.get_provider(...).test_connection`,
`supabase_api.list_projects`...), así las pruebas pueden sustituirlos.
"""

from __future__ import annotations

from modules.projects.domain.entities import ConnectionTest
from modules.projects.infrastructure.providers import registry, supabase_api
from shared.domain.errors import InvalidInput
from shared.infrastructure.postgres_client import connection as pg_client


class DefaultProviderGateway:
    def build_dsn(self, *, host, port, dbname, username, password, sslmode) -> str:
        return pg_client.build_dsn(
            host=host, port=port, dbname=dbname, username=username,
            password=password, sslmode=sslmode,
        )

    def stored_password(self, dsn: str) -> str | None:
        return pg_client.parse_dsn(dsn).get("password")

    def test_connection(self, provider, dsn, timeout=None) -> ConnectionTest:
        module = registry.get_provider(provider)
        if timeout is None:
            return module.test_connection(dsn)
        return module.test_connection(dsn, timeout)

    def list_supabase_projects(self, pat: str) -> list[dict]:
        try:
            return supabase_api.list_projects(pat)
        except supabase_api.SupabaseAPIError as exc:
            raise InvalidInput(str(exc)) from exc

    def get_supabase_connection(self, pat, ref, mode, password) -> str | None:
        return supabase_api.get_connection_string(pat, ref, mode, password)

    def test_supabase_connection(self, dsn: str) -> tuple[bool, str]:
        return supabase_api.test_connection(dsn)
