"""
ProtocolForge - Report Generator Module

Generates structured reports in multiple formats.
"""

from dataclasses import dataclass, field
from typing import List, Dict, Optional, Any
from datetime import datetime
from pathlib import Path
import json


@dataclass
class ReportSection:
    """A section in the report."""
    title: str
    content: str
    level: int = 2
    subsections: List["ReportSection"] = field(default_factory=list)

    def to_markdown(self) -> str:
        prefix = "#" * self.level
        md = f"{prefix} {self.title}\n\n{self.content}\n\n"
        for sub in self.subsections:
            md += sub.to_markdown()
        return md

    def to_html(self) -> str:
        tag = f"h{self.level}"
        html = f"<{tag}>{self.title}</{tag}>\n<p>{self.content}</p>\n"
        for sub in self.subsections:
            html += sub.to_html()
        return html


@dataclass
class Report:
    """A structured report."""
    title: str
    generated_at: datetime = field(default_factory=datetime.now)
    sections: List[ReportSection] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def add_section(self, title: str, content: str, level: int = 2) -> ReportSection:
        section = ReportSection(title=title, content=content, level=level)
        self.sections.append(section)
        return section

    def to_markdown(self) -> str:
        md = f"# {self.title}\n\n"
        md += f"*Generated: {self.generated_at.isoformat()}*\n\n"
        md += "---\n\n"
        for section in self.sections:
            md += section.to_markdown()
        return md

    def to_html(self) -> str:
        html = "<!DOCTYPE html>\n<html><head>\n"
        html += f"<title>{self.title}</title>\n"
        html += "<style>body{font-family:sans-serif;max-width:800px;margin:auto;padding:20px}"
        html += "h1{color:#2d3748}h2{color:#4a5568;border-bottom:1px solid #e2e8f0;padding-bottom:8px}"
        html += "code{background:#f7fafc;padding:2px 6px;border-radius:3px;font-size:0.9em}"
        html += ".meta{color:#718096;font-size:0.9em}</style>\n"
        html += "</head><body>\n"
        html += f"<h1>{self.title}</h1>\n"
        html += f"<p class='meta'>Generated: {self.generated_at.isoformat()}</p>\n"
        html += "<hr>\n"
        for section in self.sections:
            html += section.to_html()
        html += "</body></html>"
        return html

    def to_json(self) -> str:
        return json.dumps({
            "title": self.title,
            "generated_at": self.generated_at.isoformat(),
            "metadata": self.metadata,
            "sections": [
                {"title": s.title, "content": s.content, "level": s.level}
                for s in self.sections
            ],
        }, indent=2, ensure_ascii=False)

    def save(self, path: Path, format: str = "markdown") -> None:
        """Save report to file."""
        format_map = {
            "markdown": (self.to_markdown, ".md"),
            "html": (self.to_html, ".html"),
            "json": (self.to_json, ".json"),
        }
        if format not in format_map:
            raise ValueError(f"Unsupported format: {format}")
        render_fn, _ = format_map[format]
        path.write_text(render_fn(), encoding="utf-8")


def generate_execution_report(result_dict: Dict[str, Any]) -> Report:
    """Generate a report from protocol execution results."""
    report = Report(
        title=f"Protocol Execution Report: {result_dict.get('protocol_name', 'Unknown')}",
        metadata=result_dict,
    )

    # Summary section
    success = result_dict.get("success", False)
    status_emoji = "✅" if success else "❌"
    report.add_section(
        "Execution Summary",
        f"{status_emoji} Protocol **{result_dict.get('protocol_name', 'Unknown')}** "
        f"{'completed successfully' if success else 'failed'}.\n\n"
        f"- Steps completed: {result_dict.get('steps_completed', 0)}/{result_dict.get('steps_total', 0)}\n"
        f"- Duration: {result_dict.get('duration_seconds', 0):.2f}s\n"
        + (f"- Error: {result_dict.get('error_message', 'N/A')}" if not success else ""),
    )

    return report
