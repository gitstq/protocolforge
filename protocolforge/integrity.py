"""
ProtocolForge - Supply Chain Integrity Module

SHA256 manifest verification for agent and protocol files.
"""

import hashlib
import json
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set
from pathlib import Path
from datetime import datetime


@dataclass
class ManifestEntry:
    """Single file entry in the manifest."""
    path: str
    sha256: str
    size: int
    modified_at: str = ""

    def to_dict(self) -> Dict:
        return {"path": self.path, "sha256": self.sha256, "size": self.size, "modified_at": self.modified_at}


@dataclass
class IntegrityReport:
    """Report from integrity verification."""
    verified: int = 0
    failed: List[str] = field(default_factory=list)
    missing: List[str] = field(default_factory=list)
    untracked: List[str] = field(default_factory=list)
    tampered: List[str] = field(default_factory=list)

    @property
    def is_clean(self) -> bool:
        return not self.failed and not self.missing and not self.tampered

    def to_dict(self) -> Dict:
        return {
            "is_clean": self.is_clean,
            "verified": self.verified,
            "failed": self.failed,
            "missing": self.missing,
            "untracked": self.untracked,
            "tampered": self.tampered,
        }


class SupplyChainVerifier:
    """
    Verifies file integrity using SHA256 manifests.
    
    Every shipped file is hashed and tracked. Tampered files
    are refused before they enter the project.
    """

    def __init__(self, manifest_path: Optional[Path] = None):
        self.manifest_path = manifest_path
        self._manifest: Dict[str, ManifestEntry] = {}

    @staticmethod
    def compute_sha256(file_path: Path) -> str:
        """Compute SHA256 hash of a file."""
        h = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                h.update(chunk)
        return h.hexdigest()

    def build_manifest(self, root: Path, patterns: Optional[List[str]] = None) -> Dict[str, ManifestEntry]:
        """
        Build manifest from all files under root.
        
        Args:
            root: Root directory to scan
            patterns: File glob patterns to include
        
        Returns:
            Manifest dict mapping relative paths to entries
        """
        self._manifest.clear()
        patterns = patterns or ["**/*.py", "**/*.md", "**/*.yaml", "**/*.yml", "**/*.json", "**/*.sh"]

        for pattern in patterns:
            for file_path in root.glob(pattern):
                if file_path.is_file():
                    rel = str(file_path.relative_to(root)).replace("\\", "/")
                    sha = self.compute_sha256(file_path)
                    self._manifest[rel] = ManifestEntry(
                        path=rel,
                        sha256=sha,
                        size=file_path.stat().st_size,
                        modified_at=datetime.fromtimestamp(file_path.stat().st_mtime).isoformat(),
                    )
        return dict(self._manifest)

    def save_manifest(self, path: Optional[Path] = None) -> None:
        """Save manifest to file."""
        path = path or self.manifest_path
        if not path:
            return
        data = {
            "version": "1.0.0",
            "generated_at": datetime.now().isoformat(),
            "entries": {k: v.to_dict() for k, v in self._manifest.items()},
        }
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def load_manifest(self, path: Optional[Path] = None) -> None:
        """Load manifest from file."""
        path = path or self.manifest_path
        if not path or not path.exists():
            return
        data = json.loads(path.read_text(encoding="utf-8"))
        self._manifest.clear()
        for rel, entry_data in data.get("entries", {}).items():
            self._manifest[rel] = ManifestEntry(
                path=entry_data["path"],
                sha256=entry_data["sha256"],
                size=entry_data["size"],
                modified_at=entry_data.get("modified_at", ""),
            )

    def verify(self, root: Path) -> IntegrityReport:
        """
        Verify all files against the manifest.
        
        Args:
            root: Root directory to verify
        
        Returns:
            IntegrityReport with verification results
        """
        report = IntegrityReport()

        for rel, entry in self._manifest.items():
            file_path = root / rel
            if not file_path.exists():
                report.missing.append(rel)
                continue

            actual_sha = self.compute_sha256(file_path)
            if actual_sha != entry.sha256:
                report.tampered.append(rel)
            else:
                report.verified += 1

        return report

    def verify_file(self, file_path: Path, expected_sha: str) -> bool:
        """Verify a single file against expected hash."""
        actual_sha = self.compute_sha256(file_path)
        return actual_sha == expected_sha

    def get_manifest(self) -> Dict[str, ManifestEntry]:
        """Get the current manifest."""
        return dict(self._manifest)

    def get_entry(self, rel_path: str) -> Optional[ManifestEntry]:
        """Get a manifest entry by relative path."""
        return self._manifest.get(rel_path)
