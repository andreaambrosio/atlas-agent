"""Vector-based memory system for ATLAS agent."""

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import chromadb
import structlog

from src.config import Settings, get_settings

logger = structlog.get_logger()


@dataclass
class Memory:
    """A single memory item."""

    id: str
    content: str
    metadata: dict[str, Any]
    distance: float = 0.0
    created_at: datetime = field(default_factory=datetime.utcnow)


@dataclass
class ActionResult:
    """Result of an agent action."""

    success: bool
    action_type: str
    skill: str
    params: dict[str, Any]
    result: dict[str, Any]
    profit: float | None = None
    gas_cost: float | None = None
    error: str | None = None
    created_at: datetime = field(default_factory=datetime.utcnow)


class AgentMemory:
    """Vector-based long-term memory using ChromaDB."""

    def __init__(
        self,
        collection_name: str = "atlas_memory",
        persist_directory: str = "./.chroma_db",
        settings: Settings | None = None,
    ):
        self.settings = settings or get_settings()
        self.collection_name = collection_name

        # Initialize ChromaDB with persistence (new API)
        self.client = chromadb.PersistentClient(path=persist_directory)

        # Get or create collection
        self.collection = self.client.get_or_create_collection(
            name=collection_name,
            metadata={"description": "ATLAS agent memory"},
        )

        logger.info(
            "memory_initialized",
            collection=collection_name,
            count=self.collection.count(),
        )

    async def store(
        self,
        content: str,
        metadata: dict[str, Any] | None = None,
        memory_id: str | None = None,
    ) -> str:
        """Store a memory with optional metadata."""
        memory_id = memory_id or str(uuid.uuid4())
        metadata = metadata or {}

        # Add timestamp
        metadata["created_at"] = datetime.utcnow().isoformat()

        self.collection.add(
            documents=[content],
            metadatas=[metadata],
            ids=[memory_id],
        )

        logger.debug("memory_stored", memory_id=memory_id, content_length=len(content))
        return memory_id

    async def recall(
        self,
        query: str,
        k: int = 5,
        filter_metadata: dict[str, Any] | None = None,
    ) -> list[Memory]:
        """Retrieve relevant memories using semantic search."""
        results = self.collection.query(
            query_texts=[query],
            n_results=k,
            where=filter_metadata,
        )

        memories = []
        if results and results["documents"] and results["documents"][0]:
            for i, doc in enumerate(results["documents"][0]):
                memory = Memory(
                    id=results["ids"][0][i],
                    content=doc,
                    metadata=results["metadatas"][0][i] if results["metadatas"] else {},
                    distance=results["distances"][0][i] if results["distances"] else 0.0,
                )
                memories.append(memory)

        logger.debug("memory_recalled", query=query[:50], count=len(memories))
        return memories

    async def store_action_result(self, result: ActionResult) -> str:
        """Store an action result for learning."""
        content = f"""Action: {result.action_type}
Skill: {result.skill}
Success: {result.success}
Params: {json.dumps(result.params)}
Result: {json.dumps(result.result)}
Profit: {result.profit}
Gas Cost: {result.gas_cost}
Error: {result.error}"""

        metadata = {
            "type": "action_result",
            "action_type": result.action_type,
            "skill": result.skill,
            "success": result.success,
            "profit": result.profit,
            "gas_cost": result.gas_cost,
        }

        return await self.store(content=content, metadata=metadata)

    async def get_successful_actions(
        self,
        skill: str | None = None,
        limit: int = 10,
    ) -> list[Memory]:
        """Retrieve successful past actions for learning."""
        filter_metadata: dict[str, Any] = {
            "type": "action_result",
            "success": True,
        }
        if skill:
            filter_metadata["skill"] = skill

        return await self.recall(
            query=f"successful {skill or 'action'} result",
            k=limit,
            filter_metadata=filter_metadata,
        )

    async def get_failed_actions(
        self,
        skill: str | None = None,
        limit: int = 10,
    ) -> list[Memory]:
        """Retrieve failed past actions to avoid repeating mistakes."""
        filter_metadata: dict[str, Any] = {
            "type": "action_result",
            "success": False,
        }
        if skill:
            filter_metadata["skill"] = skill

        return await self.recall(
            query=f"failed {skill or 'action'} error",
            k=limit,
            filter_metadata=filter_metadata,
        )

    async def store_market_observation(
        self,
        observation_type: str,
        data: dict[str, Any],
        importance: str = "normal",
    ) -> str:
        """Store a market observation for pattern recognition."""
        content = f"""Market Observation: {observation_type}
Importance: {importance}
Data: {json.dumps(data, indent=2)}"""

        metadata = {
            "type": "market_observation",
            "observation_type": observation_type,
            "importance": importance,
        }

        return await self.store(content=content, metadata=metadata)

    async def get_context_for_decision(
        self,
        current_situation: str,
        limit: int = 10,
    ) -> str:
        """Get relevant context for making a decision."""
        memories = await self.recall(query=current_situation, k=limit)

        if not memories:
            return "No relevant past experiences found."

        context_parts = ["Relevant past experiences:"]
        for i, mem in enumerate(memories, 1):
            context_parts.append(f"\n{i}. {mem.content[:500]}")

        return "\n".join(context_parts)

    def count(self) -> int:
        """Get the total number of stored memories."""
        return self.collection.count()

    async def clear(self) -> None:
        """Clear all memories (use with caution!)."""
        self.client.delete_collection(self.collection_name)
        self.collection = self.client.create_collection(
            name=self.collection_name,
            metadata={"description": "ATLAS agent memory"},
        )
        logger.warning("memory_cleared", collection=self.collection_name)

    async def delete(self, memory_id: str) -> None:
        """Delete a specific memory."""
        self.collection.delete(ids=[memory_id])
        logger.debug("memory_deleted", memory_id=memory_id)
