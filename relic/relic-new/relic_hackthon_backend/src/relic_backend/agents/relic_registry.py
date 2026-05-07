from __future__ import annotations

from relic_backend.db.repositories.catalog_repository import CatalogRepository
from relic_backend.domain.relic_catalog import RelicProfile


class RelicRegistry:
    def __init__(self, catalog_repo: CatalogRepository):
        self._catalog_repo = catalog_repo

    def list_profiles(self) -> list[RelicProfile]:
        return self._catalog_repo.list_relic_profiles()

    def get_profile(self, relic_id: str) -> RelicProfile:
        profile = self._catalog_repo.get_relic_profile(relic_id)
        if profile is None:
            raise KeyError(f"Relic not found: {relic_id}")
        return profile
