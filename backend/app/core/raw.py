"""
Changes to a few fields in one step, which Beanie's save() cannot do safely: it
writes the whole document back, including fields that someone else just changed.
Values are encoded the way Beanie stores them.
"""
from typing import Any
from uuid import UUID

from beanie.odm.utils.encoder import Encoder


def _encode(value: Any) -> Any:
    return Encoder(to_db=True).encode(value)


class Raw:
    def __init__(self, model: Any) -> None:
        self._collection = model.get_motor_collection()

    async def update(self, where: dict, change: dict) -> int:
        """Change one document. Returns how many changed: 0 or 1."""
        return (await self._collection.update_one(_encode(where), _encode(change))).modified_count

    async def update_all(self, where: dict, change: dict) -> None:
        await self._collection.update_many(_encode(where), _encode(change))

    async def upsert(self, where: dict, change: dict) -> None:
        await self._collection.update_one(_encode(where), _encode(change), upsert=True)

    async def find(self, where: dict) -> Any:
        return await self._collection.find_one(_encode(where))

    async def take(self, where: dict) -> Any:
        """Remove one document and return it, so that only one request can use it."""
        return await self._collection.find_one_and_delete(_encode(where))

    async def change_and_get_old(self, where: dict, change: dict) -> Any:
        return await self._collection.find_one_and_update(_encode(where), _encode(change))


def as_uuid(value: Any) -> UUID:
    return value if isinstance(value, UUID) else UUID(bytes=bytes(value))
