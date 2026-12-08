"""Data ingest contracts (Phase 1: community pack; Phase 2+: incremental sources)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path


class DataSource(ABC):
    @abstractmethod
    def sync(self, provider_uri: Path, meta_dir: Path) -> Path:
        """Update Qlib provider + meta; return provider_uri."""
