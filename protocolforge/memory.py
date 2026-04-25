"""
ProtocolForge - Memory Module

Structured memory system with correlation IDs and validation.
"""

from dataclasses import dataclass, field
from typing import List, Dict, Optional, Any
from datetime import datetime
from pathlib import Path
import json
import re
import yaml


# Secret patterns for leak detection
SECRET_PATTERNS = [
    (r'AKIA[0-9A-Z]{16}', 'AWS Access Key'),
    (r'github_pat_[a-zA-Z0-9_]{22,}', 'GitHub PAT'),
    (r'ghp_[a-zA-Z0-9]{36}', 'GitHub Token'),
    (r'sk-[a-zA-Z0-9]{20,}', 'OpenAI API Key'),
    (r'rk_[a-zA-Z0-9]{20,}', 'Anthropic API Key'),
    (r'xox[bpors]-[a-zA-Z0-9-]+', 'Slack Token'),
    (r'hooks\.slack\.com/services/T[a-zA-Z0-9]+/B[a-zA-Z0-9]+/[a-zA-Z0-9]+', 'Slack Webhook'),
    (r'tg_[a-zA-Z0-9_]{30,}', 'Telegram Bot Token'),
    (r'[a-f0-9]{32}:[a-zA-Z0-9_\-]{35}', 'Telegram Bot ID:Hash'),
    (r'AIza[a-zA-Z0-9_\-]{35}', 'Google API Key'),
    (r'rk_live_[a-zA-Z0-9]{20,}', 'Stripe Live Key'),
    (r'sk_live_[a-zA-Z0-9]{20,}', 'Stripe Secret Key'),
    (r'-----BEGIN (?:RSA |EC |DSA )?PRIVATE KEY-----', 'Private Key'),
    (r'mongodb(\+srv)?://[^\s]+:[^\s]+@[^\s]+', 'MongoDB Connection String'),
    (r'postgres(ql)?://[^\s]+:[^\s]+@[^\s]+', 'PostgreSQL Connection String'),
    (r'mysql://[^\s]+:[^\s]+@[^\s]+', 'MySQL Connection String'),
    (r'redis://:[^\s]+@[^\s]+', 'Redis Connection String'),
    (r'Bucket=s3://[^\s]+.*AccessKeyID=[^\s]+', 'S3 Credentials'),
    (r'secret:[a-zA-Z0-9_\-]{16,}', 'Generic Secret'),
]

# Placeholder patterns that suppress secret scanning
PLACEHOLDER_PATTERNS = [
    r'\$\{[A-Z_]+\}',
    r'<[A-Z_]+>',
    r'\{\{[a-zA-Z_]+\}\}',
    r'YOUR_[A-Z_]+_HERE',
    r'<YOUR_[A-Z_]+>',
]


@dataclass
class MemoryEntry:
    """A structured memory entry."""
    id: str
    correlation_id: str
    at: datetime
    kind: str  # state, decision, pattern
    status: str
    author: str
    summary: str
    tags: List[str] = field(default_factory=list)
    body: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "correlation_id": self.correlation_id,
            "at": self.at.isoformat(),
            "kind": self.kind,
            "status": self.status,
            "author": self.author,
            "summary": self.summary,
            "tags": self.tags,
            "body": self.body,
        }


class MemoryManager:
    """
    Manages structured memory with correlation IDs and secret scanning.
    
    Memory entries are validated, deduplicated, and scanned for
    accidentally leaked secrets before being written.
    """

    def __init__(self, memory_dir: Optional[Path] = None):
        self.memory_dir = memory_dir
        self._entries: Dict[str, List[MemoryEntry]] = {
            "session-handoff": [],
            "decisions": [],
            "patterns": [],
        }

    def append(
        self,
        file: str,
        kind: str,
        status: str,
        summary: str,
        author: str = "system",
        correlation_id: str = "",
        tags: Optional[List[str]] = None,
        body: str = "",
        allow_duplicate: bool = False,
    ) -> MemoryEntry:
        """
        Append a memory entry.
        
        Args:
            file: Target file (session-handoff, decisions, patterns)
            kind: Entry kind (state, decision, pattern)
            status: Entry status
            summary: Brief summary
            author: Entry author
            correlation_id: Session correlation ID
            tags: Classification tags
            body: Full body text
            allow_duplicate: Allow duplicate summaries
        
        Returns:
            The created memory entry
        
        Raises:
            ValueError: If validation fails or secrets detected
        """
        if file not in self._entries:
            raise ValueError(f"Invalid memory file: {file}")

        # Validate kind
        valid_kinds = {"state", "decision", "pattern"}
        if kind not in valid_kinds:
            raise ValueError(f"Invalid kind: {kind}. Must be one of {valid_kinds}")

        # Check for duplicates
        if not allow_duplicate:
            for entry in self._entries[file]:
                if entry.summary == summary and entry.kind == kind:
                    raise ValueError(f"Duplicate entry: {summary[:80]}")

        # Scan for secrets
        self._scan_for_secrets(body or summary)

        # Generate ID
        import time
        entry_id = f"mem_{int(time.time())}_{len(self._entries[file]):04d}"

        entry = MemoryEntry(
            id=entry_id,
            correlation_id=correlation_id,
            at=datetime.now(),
            kind=kind,
            status=status,
            author=author,
            summary=summary,
            tags=tags or [],
            body=body,
        )

        self._entries[file].append(entry)
        return entry

    def search(self, tag: Optional[str] = None, kind: Optional[str] = None,
               query: Optional[str] = None) -> List[MemoryEntry]:
        """Search across all memory files."""
        results = []
        for entries in self._entries.values():
            for entry in entries:
                if tag and tag not in entry.tags:
                    continue
                if kind and entry.kind != kind:
                    continue
                if query and query.lower() not in (entry.summary + entry.body).lower():
                    continue
                results.append(entry)
        return results

    def latest(self, file: str, n: int = 5) -> List[MemoryEntry]:
        """Get the latest N entries from a file."""
        entries = self._entries.get(file, [])
        return entries[-n:]

    def rotate(self, file: str, keep_last: int = 50) -> int:
        """
        Rotate entries, keeping only the last N.
        
        Returns:
            Number of entries archived
        """
        entries = self._entries.get(file, [])
        if len(entries) <= keep_last:
            return 0
        archived = len(entries) - keep_last
        self._entries[file] = entries[-keep_last:]
        return archived

    def _scan_for_secrets(self, text: str) -> None:
        """Scan text for accidentally leaked secrets."""
        # Skip if text contains only placeholders
        has_placeholder = any(re.search(p, text) for p in PLACEHOLDER_PATTERNS)
        
        for pattern, name in SECRET_PATTERNS:
            matches = re.findall(pattern, text)
            for match in matches:
                # Check if it's inside a placeholder
                is_placeholder = any(
                    re.search(p, text[text.find(match) - 5:text.find(match) + len(match) + 5])
                    for p in PLACEHOLDER_PATTERNS
                ) if has_placeholder else False
                
                if not is_placeholder:
                    raise ValueError(
                        f"⚠️ Secret detected: {name}. "
                        f"Use ${{VAR}} or <NAME> placeholders instead."
                    )

    def get_recent_state(self, n: int = 3) -> List[MemoryEntry]:
        """Get recent state entries for session bootstrapping."""
        return self.latest("session-handoff", n)

    def get_recent_decisions(self, n: int = 3) -> List[MemoryEntry]:
        """Get recent decisions for session bootstrapping."""
        return self.latest("decisions", n)

    def save(self, directory: Optional[Path] = None) -> None:
        """Save all entries to files."""
        directory = directory or self.memory_dir
        if not directory:
            return
        directory.mkdir(parents=True, exist_ok=True)
        for file_name, entries in self._entries.items():
            data = [e.to_dict() for e in entries]
            path = directory / f"{file_name}.json"
            path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    def load(self, directory: Optional[Path] = None) -> None:
        """Load entries from files."""
        directory = directory or self.memory_dir
        if not directory or not directory.exists():
            return
        for file_name in self._entries:
            path = directory / f"{file_name}.json"
            if path.exists():
                data = json.loads(path.read_text(encoding="utf-8"))
                self._entries[file_name] = [
                    MemoryEntry(
                        id=d["id"],
                        correlation_id=d["correlation_id"],
                        at=datetime.fromisoformat(d["at"]),
                        kind=d["kind"],
                        status=d["status"],
                        author=d["author"],
                        summary=d["summary"],
                        tags=d.get("tags", []),
                        body=d.get("body", ""),
                    )
                    for d in data
                ]
