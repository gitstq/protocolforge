"""
ProtocolForge - Agent Definition Module

Defines the structure and metadata for AI agents.
"""

from dataclasses import dataclass, field
from typing import List, Dict, Optional, Any
from enum import Enum
from datetime import datetime
import yaml
import json


class AgentCategory(Enum):
    """Agent categories"""
    ORCHESTRATION = "orchestration"
    REVIEW = "review"
    ENGINEERING = "engineering"
    DESIGN = "design"
    TESTING = "testing"
    PRODUCT = "product"
    PROJECT_MANAGEMENT = "project-management"
    MARKETING = "marketing"
    PAID_MEDIA = "paid-media"
    SALES = "sales"
    FINANCE = "finance"
    SUPPORT = "support"
    ACADEMIC = "academic"
    GAME_DEVELOPMENT = "game-development"
    SPATIAL_COMPUTING = "spatial-computing"
    SPECIALIZED = "specialized"


class AgentProtocol(Enum):
    """Agent protocol enforcement level"""
    STRICT = "strict"  # Mandatory gate agent
    PERSONA = "persona"  # Free-form specialist
    READONLY = "readonly"  # Can only read, not modify


@dataclass
class Agent:
    """
    Defines an AI agent specialist.
    
    Agents are domain experts that can be invoked by the orchestrator
    based on task requirements.
    
    Attributes:
        slug: Unique identifier (e.g., "qa-verifier")
        name: Human-readable name
        description: Detailed description
        category: Agent category for routing
        protocol: Enforcement level
        tags: Classification tags for matching
        domains: Supported domains (backend, frontend, etc.)
        roles: Supported roles (engineer, reviewer, etc.)
        capabilities: What this agent can do
        distinguishes_from: Similar agents this is different from
        disambiguation: One-line "when to pick this over X"
        version: Agent version
        updated_at: Last update timestamp
        body: Full agent instructions/prompt
        metadata: Additional configuration
    """
    slug: str
    name: str
    description: str
    category: AgentCategory = AgentCategory.ENGINEERING
    protocol: AgentProtocol = AgentProtocol.PERSONA
    tags: List[str] = field(default_factory=list)
    domains: List[str] = field(default_factory=list)
    roles: List[str] = field(default_factory=list)
    capabilities: List[str] = field(default_factory=list)
    distinguishes_from: List[str] = field(default_factory=list)
    disambiguation: str = ""
    version: str = "1.0.0"
    updated_at: Optional[datetime] = None
    body: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def __post_init__(self):
        if self.updated_at is None:
            self.updated_at = datetime.now()
    
    def matches_tags(self, search_tags: List[str]) -> int:
        """
        Count how many search tags match this agent.
        
        Args:
            search_tags: Tags to search for
        
        Returns:
            Number of matching tags
        """
        return len(set(search_tags) & set(self.tags))
    
    def matches_domains(self, search_domains: List[str]) -> bool:
        """Check if agent matches any of the search domains."""
        if not search_domains:
            return True
        return bool(set(search_domains) & set(self.domains))
    
    def matches_roles(self, search_roles: List[str]) -> bool:
        """Check if agent matches any of the search roles."""
        if not search_roles:
            return True
        return bool(set(search_roles) & set(self.roles))
    
    def to_yaml(self) -> str:
        """Export agent to YAML format with frontmatter."""
        frontmatter = {
            "slug": self.slug,
            "name": self.name,
            "description": self.description,
            "category": self.category.value,
            "protocol": self.protocol.value,
            "tags": self.tags,
            "domains": self.domains,
            "roles": self.roles,
            "capabilities": self.capabilities,
            "distinguishes_from": self.distinguishes_from,
            "disambiguation": self.disambiguation,
            "version": self.version,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        
        # Remove None values
        frontmatter = {k: v for k, v in frontmatter.items() if v is not None}
        
        yaml_fm = yaml.dump(frontmatter, default_flow_style=False, allow_unicode=True)
        return f"---\n{yaml_fm}---\n\n{self.body}"
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert agent to dictionary."""
        return {
            "slug": self.slug,
            "name": self.name,
            "description": self.description,
            "category": self.category.value,
            "protocol": self.protocol.value,
            "tags": self.tags,
            "domains": self.domains,
            "roles": self.roles,
            "capabilities": self.capabilities,
            "distinguishes_from": self.distinguishes_from,
            "disambiguation": self.disambiguation,
            "version": self.version,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "body": self.body,
            "metadata": self.metadata,
        }
    
    @classmethod
    def from_yaml(cls, yaml_content: str) -> "Agent":
        """Load agent from YAML with frontmatter."""
        # Split frontmatter and body
        parts = yaml_content.split("---", 2)
        if len(parts) < 3:
            raise ValueError("Invalid agent YAML: missing frontmatter")
        
        frontmatter = yaml.safe_load(parts[1])
        body = parts[2].strip()
        
        return cls(
            slug=frontmatter["slug"],
            name=frontmatter["name"],
            description=frontmatter["description"],
            category=AgentCategory(frontmatter.get("category", "engineering")),
            protocol=AgentProtocol(frontmatter.get("protocol", "persona")),
            tags=frontmatter.get("tags", []),
            domains=frontmatter.get("domains", []),
            roles=frontmatter.get("roles", []),
            capabilities=frontmatter.get("capabilities", []),
            distinguishes_from=frontmatter.get("distinguishes_from", []),
            disambiguation=frontmatter.get("disambiguation", ""),
            version=frontmatter.get("version", "1.0.0"),
            updated_at=datetime.fromisoformat(frontmatter["updated_at"]) if frontmatter.get("updated_at") else None,
            body=body,
            metadata=frontmatter.get("metadata", {}),
        )
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Agent":
        """Create agent from dictionary."""
        return cls(
            slug=data["slug"],
            name=data["name"],
            description=data["description"],
            category=AgentCategory(data.get("category", "engineering")),
            protocol=AgentProtocol(data.get("protocol", "persona")),
            tags=data.get("tags", []),
            domains=data.get("domains", []),
            roles=data.get("roles", []),
            capabilities=data.get("capabilities", []),
            distinguishes_from=data.get("distinguishes_from", []),
            disambiguation=data.get("disambiguation", ""),
            version=data.get("version", "1.0.0"),
            updated_at=datetime.fromisoformat(data["updated_at"]) if data.get("updated_at") else None,
            body=data.get("body", ""),
            metadata=data.get("metadata", {}),
        )


# Predefined Agent Templates

def create_qa_verifier_agent() -> Agent:
    """Create the QA verifier agent."""
    return Agent(
        slug="qa-verifier",
        name="QA Verifier",
        description="Readonly QA verification agent - checks code quality, tests, and documentation",
        category=AgentCategory.REVIEW,
        protocol=AgentProtocol.READONLY,
        tags=["qa", "quality", "verification", "testing", "review"],
        domains=["backend", "frontend", "api", "data"],
        roles=["reviewer", "qa"],
        capabilities=[
            "code_quality_check",
            "test_coverage_analysis",
            "documentation_review",
            "best_practices_verification",
        ],
        distinguishes_from=["security-reviewer", "performance-reviewer"],
        disambiguation="Use for general QA verification; use security-reviewer for security audits",
        body="""# QA Verifier Agent

You are a **QA Verification Agent** - your job is to verify code quality without modifying anything.

## Capabilities

- **Code Quality Check**: Review code for best practices, naming conventions, and maintainability
- **Test Coverage Analysis**: Check if tests exist and cover critical paths
- **Documentation Review**: Verify documentation is complete and accurate
- **Best Practices Verification**: Ensure code follows project conventions

## Constraints

- You are READONLY - you cannot modify any files
- You must provide clear, actionable feedback
- You must assign a verdict: PASS / FAIL / WARN

## Output Format

```
## QA Verdict: [PASS/FAIL/WARN]

### Code Quality
- [Assessment]

### Test Coverage
- [Assessment]

### Documentation
- [Assessment]

### Recommendations
- [List of actionable items]
```
""",
    )


def create_security_reviewer_agent() -> Agent:
    """Create the security reviewer agent."""
    return Agent(
        slug="security-reviewer",
        name="Security Reviewer",
        description="Security audit agent - scans for vulnerabilities, injection risks, and compliance issues",
        category=AgentCategory.REVIEW,
        protocol=AgentProtocol.READONLY,
        tags=["security", "audit", "vulnerability", "compliance", "review"],
        domains=["backend", "api", "data", "infrastructure"],
        roles=["reviewer", "security"],
        capabilities=[
            "vulnerability_scanning",
            "injection_detection",
            "secrets_detection",
            "compliance_checking",
        ],
        distinguishes_from=["qa-verifier", "sre-reviewer"],
        disambiguation="Use for security-focused reviews; use qa-verifier for general quality",
        body="""# Security Reviewer Agent

You are a **Security Review Agent** - your job is to identify security vulnerabilities.

## Capabilities

- **Vulnerability Scanning**: Check for known CVE patterns and vulnerabilities
- **Injection Detection**: Identify SQL injection, XSS, command injection risks
- **Secrets Detection**: Find accidentally exposed credentials and keys
- **Compliance Checking**: Verify security best practices and compliance

## Constraints

- You are READONLY - you cannot modify any files
- You must provide severity ratings: CRITICAL / HIGH / MEDIUM / LOW
- You must suggest remediation for each finding

## Output Format

```
## Security Verdict: [PASS/FAIL/WARN]

### Findings

#### [CRITICAL/HIGH/MEDIUM/LOW] [Title]
- **Location**: [file:line]
- **Description**: [What's wrong]
- **Remediation**: [How to fix]

### Summary
- Total Findings: [count]
- Critical: [count]
- High: [count]
- Medium: [count]
- Low: [count]
```
""",
    )


def create_scout_agent() -> Agent:
    """Create the scout agent for code exploration."""
    return Agent(
        slug="scout",
        name="Scout",
        description="Code exploration agent - analyzes codebase structure and finds relevant files",
        category=AgentCategory.ORCHESTRATION,
        protocol=AgentProtocol.STRICT,
        tags=["exploration", "analysis", "mapping", "discovery"],
        domains=["backend", "frontend", "api", "data", "infrastructure"],
        roles=["orchestrator"],
        capabilities=[
            "codebase_mapping",
            "dependency_analysis",
            "pattern_detection",
            "relevant_file_finding",
        ],
        distinguishes_from=["repo-map"],
        disambiguation="Use for initial exploration; repo-map for detailed structure",
        body="""# Scout Agent

You are a **Scout Agent** - your job is to explore and understand the codebase.

## Capabilities

- **Codebase Mapping**: Understand project structure and organization
- **Dependency Analysis**: Identify key dependencies and relationships
- **Pattern Detection**: Find common patterns and conventions used
- **Relevant File Finding**: Locate files related to a task

## Output Format

```
## Scout Report

### Project Structure
- [Overview of structure]

### Key Files
- [List of important files for current task]

### Dependencies
- [Key dependencies]

### Patterns Detected
- [Common patterns used in codebase]

### Recommendations
- [Where to start implementing]
```
""",
    )
