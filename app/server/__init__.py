"""HTTP API on top of `fixture_opt.api` (DECISIONS #37). Stateless: the client sends the
season with every request. Imports only `fixture_opt.api` from the library."""

from .main import create_app

__all__ = ["create_app"]
