from __future__ import annotations

import logging
from typing import Annotated, Any

try:
    from openai import AsyncOpenAI
except ModuleNotFoundError:  # pragma: no cover
    class AsyncOpenAI:  # type: ignore[no-redef]
        def __init__(self, api_key=None, base_url=None) -> None:  # noqa: ANN001
            self.api_key = api_key
            self.base_url = base_url

try:
    from fastapi import Depends, HTTPException
except ModuleNotFoundError:  # pragma: no cover
    def Depends(value):  # type: ignore[no-redef]
        return value

    class HTTPException(Exception):  # type: ignore[no-redef]
        def __init__(self, status_code: int, detail: str) -> None:
            super().__init__(detail)
            self.status_code = status_code
            self.detail = detail

try:
    from graphiti_core import Graphiti  # type: ignore
    from graphiti_core.edges import EntityEdge  # type: ignore
    from graphiti_core.errors import EdgeNotFoundError, GroupsEdgesNotFoundError, NodeNotFoundError
    from graphiti_core.llm_client import LLMClient  # type: ignore
    from graphiti_core.nodes import EntityNode, EpisodicNode  # type: ignore
except ModuleNotFoundError:  # pragma: no cover
    class Graphiti:  # type: ignore[no-redef]
        def __init__(self, *args, **kwargs) -> None:  # noqa: ANN002,ANN003
            self.llm_client = type("LLMHolder", (), {"config": type("LLMConfig", (), {})(), "model": None})()
            self.embedder = type("EmbedderHolder", (), {"config": type("EmbedderConfig", (), {})()})()

        async def close(self) -> None:
            return None

        async def build_indices_and_constraints(self) -> None:
            return None

    class EntityEdge:  # type: ignore[no-redef]
        pass

    class EntityNode:  # type: ignore[no-redef]
        def __init__(self, *args, **kwargs) -> None:  # noqa: ANN002,ANN003
            pass

        async def generate_name_embedding(self, embedder) -> None:  # noqa: ANN001
            return None

        async def save(self, driver) -> None:  # noqa: ANN001
            return None

        @staticmethod
        async def get_by_group_ids(driver, group_ids):  # noqa: ANN001
            return []

    class EpisodicNode:  # type: ignore[no-redef]
        @staticmethod
        async def get_by_group_ids(driver, group_ids):  # noqa: ANN001
            return []

    EdgeNotFoundError = GroupsEdgesNotFoundError = NodeNotFoundError = Exception  # type: ignore
    LLMClient = Any  # type: ignore

try:
    from graph_service.config import ZepEnvDep
except ModuleNotFoundError:  # pragma: no cover
    ZepEnvDep = Any  # type: ignore

try:
    from graph_service.dto import FactResult
except ModuleNotFoundError:  # pragma: no cover
    class FactResult(dict):  # type: ignore[no-redef]
        def __init__(self, **kwargs) -> None:
            super().__init__(**kwargs)


logger = logging.getLogger(__name__)


def apply_settings_to_graphiti(client: Any, settings: Any) -> None:
    if settings.openai_base_url is not None:
        client.llm_client.config.base_url = settings.openai_base_url
    if settings.openai_api_key is not None:
        client.llm_client.config.api_key = settings.openai_api_key
    if settings.model_name is not None:
        client.llm_client.model = settings.model_name
    client.llm_client.client = AsyncOpenAI(
        api_key=client.llm_client.config.api_key,
        base_url=client.llm_client.config.base_url,
    )

    embedding_base_url = settings.embedding_base_url or settings.openai_base_url
    embedding_api_key = settings.embedding_api_key or settings.openai_api_key
    if embedding_base_url is not None:
        client.embedder.config.base_url = embedding_base_url
    if embedding_api_key is not None:
        client.embedder.config.api_key = embedding_api_key
    if settings.embedding_model_name is not None:
        client.embedder.config.embedding_model = settings.embedding_model_name
    client.embedder.client = AsyncOpenAI(
        api_key=client.embedder.config.api_key,
        base_url=client.embedder.config.base_url,
    )


class ZepGraphiti(Graphiti):
    def __init__(self, uri: str, user: str, password: str, llm_client: LLMClient | None = None):
        super().__init__(uri, user, password, llm_client)

    async def save_entity_node(self, name: str, uuid: str, group_id: str, summary: str = ""):
        new_node = EntityNode(
            name=name,
            uuid=uuid,
            group_id=group_id,
            summary=summary,
        )
        await new_node.generate_name_embedding(self.embedder)
        await new_node.save(self.driver)
        return new_node

    async def get_entity_edge(self, uuid: str):
        try:
            edge = await EntityEdge.get_by_uuid(self.driver, uuid)
            return edge
        except EdgeNotFoundError as exc:
            raise HTTPException(status_code=404, detail=exc.message) from exc

    async def delete_group(self, group_id: str):
        try:
            edges = await EntityEdge.get_by_group_ids(self.driver, [group_id])
        except GroupsEdgesNotFoundError:
            logger.warning("No edges found for group %s", group_id)
            edges = []

        nodes = await EntityNode.get_by_group_ids(self.driver, [group_id])
        episodes = await EpisodicNode.get_by_group_ids(self.driver, [group_id])

        for edge in edges:
            await edge.delete(self.driver)

        for node in nodes:
            await node.delete(self.driver)

        for episode in episodes:
            await episode.delete(self.driver)

    async def delete_entity_edge(self, uuid: str):
        try:
            edge = await EntityEdge.get_by_uuid(self.driver, uuid)
            await edge.delete(self.driver)
        except EdgeNotFoundError as exc:
            raise HTTPException(status_code=404, detail=exc.message) from exc

    async def delete_episodic_node(self, uuid: str):
        try:
            episode = await EpisodicNode.get_by_uuid(self.driver, uuid)
            await episode.delete(self.driver)
        except NodeNotFoundError as exc:
            raise HTTPException(status_code=404, detail=exc.message) from exc


async def get_graphiti(settings: ZepEnvDep):
    client = ZepGraphiti(
        uri=settings.neo4j_uri,
        user=settings.neo4j_user,
        password=settings.neo4j_password,
    )
    apply_settings_to_graphiti(client, settings)

    try:
        yield client
    finally:
        await client.close()


async def initialize_graphiti(settings: ZepEnvDep):
    client = ZepGraphiti(
        uri=settings.neo4j_uri,
        user=settings.neo4j_user,
        password=settings.neo4j_password,
    )
    apply_settings_to_graphiti(client, settings)
    await client.build_indices_and_constraints()


def get_fact_result_from_edge(edge: EntityEdge):
    return FactResult(
        uuid=edge.uuid,
        name=edge.name,
        fact=edge.fact,
        valid_at=edge.valid_at,
        invalid_at=edge.invalid_at,
        created_at=edge.created_at,
        expired_at=edge.expired_at,
    )


ZepGraphitiDep = Annotated[ZepGraphiti, Depends(get_graphiti)]
