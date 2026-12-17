"""Loader registry plus upload policy (suffixes, source types, size limits)."""

from pathlib import Path

from responsible_rag.ingest.loaders.base import SourceLoader
from responsible_rag.ingest.loaders.pdf import PdfLoader
from responsible_rag.ingest.loaders.text import TextFileLoader
from responsible_rag.ingest.loaders.web import WebPageLoader

_MEGABYTE = 1024 * 1024

#: Upload size ceiling per source type.
SIZE_LIMITS: dict[str, int] = {
    "pdf": 100 * _MEGABYTE,
    "audio": 2048 * _MEGABYTE,
    "video": 2048 * _MEGABYTE,
    "text": 15 * _MEGABYTE,
}
DEFAULT_SIZE_LIMIT = 50 * _MEGABYTE

#: Audio and video go to the Transcriber, not to a loader.
AUDIO_SUFFIXES = frozenset({".mp3", ".wav", ".m4a", ".flac", ".ogg", ".aac"})
VIDEO_SUFFIXES = frozenset({".mp4", ".webm", ".mov", ".mkv"})
MEDIA_SUFFIXES = AUDIO_SUFFIXES | VIDEO_SUFFIXES


class LoaderRegistry:
    """Resolves the loader responsible for a given file or source type."""

    def __init__(self, loaders: list[SourceLoader] | None = None) -> None:
        self._loaders = loaders or [
            PdfLoader(),
            TextFileLoader(),
            WebPageLoader(),
        ]

    @property
    def supported_suffixes(self) -> frozenset[str]:
        return MEDIA_SUFFIXES | frozenset(s for loader in self._loaders for s in loader.suffixes)

    def supported_suffixes_label(self) -> str:
        return ", ".join(sorted(self.supported_suffixes))

    def for_file(self, filename: str) -> SourceLoader | None:
        suffix = Path(filename).suffix.lower()
        return next((loader for loader in self._loaders if loader.supports(suffix)), None)

    def for_source_type(self, source_type: str) -> SourceLoader | None:
        return next(
            (loader for loader in self._loaders if loader.source_type == source_type),
            None,
        )

    def is_supported_file(self, filename: str) -> bool:
        return Path(filename).suffix.lower() in self.supported_suffixes

    def source_type_for(self, filename: str) -> str:
        suffix = Path(filename).suffix.lower()
        if suffix in AUDIO_SUFFIXES:
            return "audio"
        if suffix in VIDEO_SUFFIXES:
            return "video"
        loader = self.for_file(filename)
        return loader.source_type if loader else "text"

    @staticmethod
    def size_limit_for(source_type: str) -> int:
        return SIZE_LIMITS.get(source_type, DEFAULT_SIZE_LIMIT)
