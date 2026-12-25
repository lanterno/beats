"""One object in a Cloud Storage bucket, over the JSON API with a
metadata-server token: no client library, the image being the API's too.

What the deploy freeze, the public status file and the marketing plan are kept
in. Each has a format and errors of its own; this only fetches, and says when it
could not. `BucketUnreachable` is Cloud Storage, or the metadata server that
hands out the token, not answering or refusing, and never the transport's own
error; `GenerationMoved` is a write that was conditional on a version that is
no longer the newest.
"""

import json
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import httpx

from beats.operator.health import METADATA, TIMEOUT_SECONDS

STORAGE = "https://storage.googleapis.com"


class BucketUnreachable(Exception):
    pass


class GenerationMoved(Exception):
    pass


class Bucket:
    def __init__(self, name: str, *, transport: httpx.AsyncBaseTransport | None = None):
        self._name = name
        self._transport = transport

    @asynccontextmanager
    async def _signed(self) -> AsyncGenerator[httpx.AsyncClient]:
        try:
            async with httpx.AsyncClient(
                timeout=TIMEOUT_SECONDS, transport=self._transport
            ) as client:
                token = await client.get(
                    f"{METADATA}/instance/service-accounts/default/token",
                    headers={"Metadata-Flavor": "Google"},
                )
                token.raise_for_status()
                client.headers["Authorization"] = f"Bearer {token.json()['access_token']}"
                yield client
        except (httpx.HTTPError, KeyError, ValueError) as e:
            raise BucketUnreachable(repr(e)) from e

    def _object(self, key: str) -> str:
        return f"{STORAGE}/storage/v1/b/{self._name}/o/{key}"

    async def read(self, key: str) -> tuple[str, int] | None:
        """The object's text and its generation, or None when there is none."""
        async with self._signed() as client:
            meta = await client.get(self._object(key))
            if meta.status_code == 404:
                return None
            meta.raise_for_status()
            generation = int(meta.json()["generation"])
            body = await client.get(
                self._object(key), params={"alt": "media", "generation": str(generation)}
            )
            body.raise_for_status()
            return body.content.decode("utf-8"), generation

    async def write(
        self,
        key: str,
        text: str,
        *,
        content_type: str,
        cache_control: str | None = None,
        if_generation_match: int | None = None,
    ) -> None:
        """Whole, in one request, so a write that fails leaves the old object."""
        boundary = "beats-object-boundary"
        metadata = {"name": key} | ({"cacheControl": cache_control} if cache_control else {})
        body = (
            f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n"
            f"{json.dumps(metadata)}\r\n"
            f"--{boundary}\r\nContent-Type: {content_type}\r\n\r\n{text}\r\n"
            f"--{boundary}--"
        ).encode()
        params = {"uploadType": "multipart"}
        if if_generation_match is not None:
            params["ifGenerationMatch"] = str(if_generation_match)
        async with self._signed() as client:
            resp = await client.post(
                f"{STORAGE}/upload/storage/v1/b/{self._name}/o",
                params=params,
                content=body,
                headers={"Content-Type": f"multipart/related; boundary={boundary}"},
            )
            if resp.status_code == 412:
                raise GenerationMoved
            resp.raise_for_status()

    async def delete(self, key: str) -> None:
        async with self._signed() as client:
            resp = await client.delete(self._object(key))
            if resp.status_code != 404:
                resp.raise_for_status()
