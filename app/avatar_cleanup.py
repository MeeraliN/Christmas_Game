from __future__ import annotations

import logging

from app.repository import Repository
from app.storage import AvatarStorage

logger = logging.getLogger(__name__)


def retry_avatar_cleanup(
    repository: Repository,
    storage: AvatarStorage,
    object_name: str,
) -> bool:
    try:
        storage.delete(object_name)
    except Exception as exc:
        repository.fail_avatar_cleanup(object_name, f"{type(exc).__name__}: {exc}")
        logger.warning(
            "Avatar cleanup is pending and will be retried: %s",
            object_name,
            exc_info=True,
        )
        return False
    repository.complete_avatar_cleanup(object_name)
    return True


def retry_pending_avatar_cleanup(
    repository: Repository,
    storage: AvatarStorage,
) -> int:
    failures = 0
    for object_name in repository.pending_avatar_cleanups():
        if not retry_avatar_cleanup(repository, storage, object_name):
            failures += 1
    return failures
