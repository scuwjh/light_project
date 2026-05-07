from __future__ import annotations

from memos_compat import patch_memos_neo4j_metadata


patch_memos_neo4j_metadata()

from memos.api.server_api import app  # noqa: E402

__all__ = ["app"]
