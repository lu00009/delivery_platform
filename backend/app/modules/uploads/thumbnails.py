"""Small copies of public images, so lists do not download full-size photos.

The client makes the copy (it already shrinks the photo) and uploads it next to
the original. The key says whether an image has one: ``<id>_t.webp`` does, at
``<id>_t_small.webp``, and ``<id>.webp`` does not. Keys come only from
``presign``, and ``confirm`` checks that the copy exists, so a key can be
trusted without a query. Images uploaded before thumbnails existed keep working:
their full-size URL is used.
"""

from app.core.storage import Storage

THUMBNAIL_MAX_BYTES = 300 * 1024

_MARKER = "_t"
_SMALL = "_small"


def original_key(prefix: str, name: str, extension: str, *, with_thumbnail: bool) -> str:
    return f"{prefix}/{name}{_MARKER if with_thumbnail else ''}{extension}"


def thumbnail_key(object_key: str) -> str | None:
    """The key of the image's small copy, or None if it was uploaded without one."""
    stem, dot, extension = object_key.rpartition(".")
    return f"{stem}{_SMALL}{dot}{extension}" if stem.endswith(_MARKER) else None


def thumbnail_url(storage: Storage, object_key: str | None) -> str | None:
    """The URL to show in lists and cards: the small copy, else the image itself."""
    if not object_key:
        return None
    return storage.public_url(thumbnail_key(object_key) or object_key)
