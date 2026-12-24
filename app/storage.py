from __future__ import annotations

import mimetypes
import secrets
from io import BytesIO
from pathlib import Path
from typing import Protocol

from PIL import Image, ImageOps, UnidentifiedImageError


class AvatarStorage(Protocol):
    def save(self, user_id: str, content: bytes, content_type: str) -> str: ...

    def read(self, object_name: str) -> bytes: ...

    def delete(self, object_name: str) -> None: ...


MAX_AVATAR_PIXELS = 12_000_000


def prepare_avatar(
    content: bytes,
    content_type: str,
    max_bytes: int,
) -> tuple[bytes, str]:
    if content_type not in {"image/png", "image/jpeg", "image/webp"}:
        raise ValueError("Avatar must be a PNG, JPEG, or WebP image.")
    if len(content) > max_bytes:
        raise ValueError("Avatar image is too large.")
    try:
        with Image.open(BytesIO(content)) as image:
            if image.width * image.height > MAX_AVATAR_PIXELS:
                raise ValueError("Avatar image has too many pixels.")
            image.verify()
        with Image.open(BytesIO(content)) as image:
            image = ImageOps.exif_transpose(image)
            image.thumbnail((512, 512), Image.Resampling.LANCZOS)
            has_alpha = "A" in image.getbands() or "transparency" in image.info
            image = image.convert("RGBA" if has_alpha else "RGB")
            output = BytesIO()
            if has_alpha:
                image.save(output, "PNG", optimize=True)
                normalized_type = "image/png"
            else:
                image.save(output, "JPEG", quality=88, optimize=True)
                normalized_type = "image/jpeg"
    except (Image.DecompressionBombError, UnidentifiedImageError, OSError) as exc:
        raise ValueError("Avatar must be a valid PNG, JPEG, or WebP image.") from exc
    except ValueError:
        raise
    normalized = output.getvalue()
    if not normalized or len(normalized) > max_bytes:
        raise ValueError("Avatar image could not be stored safely.")
    return normalized, normalized_type


class LocalAvatarStorage:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def save(self, user_id: str, content: bytes, content_type: str) -> str:
        extension = mimetypes.guess_extension(content_type) or ".bin"
        object_name = f"{user_id}-{secrets.token_hex(8)}{extension}"
        target = self.root / object_name
        if target.parent != self.root:
            raise ValueError("Invalid avatar object name.")
        target.write_bytes(content)
        return object_name

    def read(self, object_name: str) -> bytes:
        target = (self.root / object_name).resolve()
        if target.parent != self.root.resolve() or not target.is_file():
            raise FileNotFoundError(object_name)
        return target.read_bytes()

    def delete(self, object_name: str) -> None:
        if not object_name:
            return
        target = (self.root / object_name).resolve()
        if target.parent != self.root.resolve():
            raise ValueError("Invalid avatar object name.")
        target.unlink(missing_ok=True)


class BlobAvatarStorage:
    def __init__(self, account_url: str, container: str) -> None:
        from azure.core.exceptions import ResourceExistsError, ResourceNotFoundError
        from azure.identity import DefaultAzureCredential
        from azure.storage.blob import BlobServiceClient

        self._not_found_error = ResourceNotFoundError
        self._service = BlobServiceClient(
            account_url=account_url,
            credential=DefaultAzureCredential(),
        )
        self._container = container
        try:
            self._service.create_container(name=container)
        except ResourceExistsError:
            pass

    def save(self, user_id: str, content: bytes, content_type: str) -> str:
        from azure.core.exceptions import ResourceExistsError

        extension = mimetypes.guess_extension(content_type) or ".bin"
        object_name = f"{user_id}-{secrets.token_hex(8)}{extension}"
        client = self._service.get_blob_client(
            container=self._container,
            blob=object_name,
        )
        try:
            client.upload_blob(
                content,
                overwrite=False,
                content_type=content_type,
            )
        except ResourceExistsError:
            return self.save(user_id, content, content_type)
        return object_name

    def read(self, object_name: str) -> bytes:
        client = self._service.get_blob_client(
            container=self._container,
            blob=object_name,
        )
        try:
            return client.download_blob().readall()
        except self._not_found_error as exc:
            raise FileNotFoundError(object_name) from exc

    def delete(self, object_name: str) -> None:
        if not object_name:
            return
        client = self._service.get_blob_client(
            container=self._container,
            blob=object_name,
        )
        try:
            client.delete_blob()
        except self._not_found_error:
            pass


def avatar_storage(settings: object) -> AvatarStorage:
    account_url = getattr(settings, "azure_storage_account_url")
    if account_url:
        return BlobAvatarStorage(
            account_url=account_url,
            container=getattr(settings, "azure_avatar_container"),
        )
    return LocalAvatarStorage(getattr(settings, "avatar_directory"))
