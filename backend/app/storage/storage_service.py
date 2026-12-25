"""Challenge files. Kept in MongoDB by default, or on disk, or in S3."""
import asyncio
import re
import uuid
from pathlib import Path
from typing import Any, AsyncIterator, Optional

from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorGridFSBucket

from app.core.config import settings


def safe_filename(name: Optional[str]) -> str:
    cleaned = re.sub(r"[^\w\-. ]", "_", Path((name or "").replace("\\", "/")).name).strip(". ")
    return cleaned[-150:] or "file"


class Storage:
    """A storage key looks like database:<id>, local:<name> or s3:<name>."""

    def __init__(self) -> None:
        self._s3: Any = None

    def _bucket(self) -> AsyncIOMotorGridFSBucket:
        from app.core.database import database
        return AsyncIOMotorGridFSBucket(database(), bucket_name="challenge_files_data")

    def _client(self) -> Any:
        if self._s3 is None:
            import boto3
            self._s3 = boto3.client(
                "s3", aws_access_key_id=settings.AWS_ACCESS_KEY_ID, aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                region_name=settings.AWS_REGION, endpoint_url=settings.AWS_S3_ENDPOINT_URL or None)
        return self._s3

    @staticmethod
    def _path(name: str) -> Path:
        # Names are made by save(), so anything that is not a plain name is damage.
        if not re.fullmatch(r"[0-9a-f]{32}", name):
            raise FileNotFoundError(name)
        return Path(settings.LOCAL_STORAGE_PATH) / name

    async def save(self, data: bytes, filename: str) -> str:
        kind, name = settings.storage, uuid.uuid4().hex
        if kind == "database":
            return f"database:{await self._bucket().upload_from_stream(filename, data)}"
        if kind == "local":
            path = self._path(name)
            path.parent.mkdir(parents=True, exist_ok=True)
            await asyncio.to_thread(path.write_bytes, data)
        else:
            await asyncio.to_thread(self._client().put_object, Bucket=settings.AWS_S3_BUCKET, Key=f"challenges/{name}",
                                    Body=data, ContentType="application/octet-stream")
        return f"{kind}:{name}"

    async def read(self, key: str) -> AsyncIterator[bytes]:
        """Raises FileNotFoundError if the file is gone."""
        kind, _, name = key.partition(":")
        if kind == "database":
            from gridfs.errors import NoFile
            try:
                stream = await self._bucket().open_download_stream(ObjectId(name))
            except NoFile:
                raise FileNotFoundError(key) from None

            async def chunks() -> AsyncIterator[bytes]:
                while piece := await stream.readchunk():
                    yield piece
            return chunks()
        if kind == "local":
            data = await asyncio.to_thread(self._path(name).read_bytes)
        else:
            # Files from the first version have a key without a kind.
            s3_key = f"challenges/{name}" if kind == "s3" else key
            from botocore.exceptions import BotoCoreError, ClientError
            try:
                reply = await asyncio.to_thread(self._client().get_object, Bucket=settings.AWS_S3_BUCKET, Key=s3_key)
                data = await asyncio.to_thread(reply["Body"].read)
            except (BotoCoreError, ClientError, ValueError):
                raise FileNotFoundError(key) from None

        async def once() -> AsyncIterator[bytes]:
            yield data
        return once()

    async def delete(self, key: str) -> None:
        """Best effort: a file that is already gone is not a problem."""
        kind, _, name = key.partition(":")
        try:
            if kind == "database":
                await self._bucket().delete(ObjectId(name))
            elif kind == "local":
                await asyncio.to_thread(self._path(name).unlink, True)
            elif settings.AWS_S3_BUCKET:
                await asyncio.to_thread(self._client().delete_object, Bucket=settings.AWS_S3_BUCKET,
                                        Key=f"challenges/{name}" if kind == "s3" else key)
        except Exception:                                       # noqa: BLE001
            pass


storage = Storage()
