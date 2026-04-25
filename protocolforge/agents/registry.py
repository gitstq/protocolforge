"""
ProtocolForge - Agent Registry Module

Manages the collection of available agents.
"""

from dataclasses import dataclass, field
from typing import List, Dict, Optional, Set
from pathlib import Path
import json
import yaml
from datetime import datetime

from .agent import Agent, AgentCategory, AgentProtocol


@dataclass
class AgentRegistry:
    """
    Registry for managing available agents.
    
    Supports loading, searching, and filtering agents
    by various criteria.
    """
    
    agents: Dict[str, Agent] = field(default_factory=dict)
    index_path: Optional[Path] = None
    
    def add_agent(self, agent: Agent) -> None:
        """Add an agent to the registry."""
        self.agents[agent.slug] = agent
    
    def get_agent(self, slug: str) -> Optional[Agent]:
        """Get an agent by slug."""
        return self.agents.get(slug)
    
    def remove_agent(self, slug: str) -> bool:
        """Remove an agent by slug. Returns True if found."""
        if slug in self.agents:
            del self.agents[slug]
            return True
        return False
    
    def list_agents(self) -> List[Agent]:
        """List all agents."""
        return list(self.agents.values())
    
    def list_by_category(self, category: AgentCategory) -> List[Agent]:
        """List agents by category."""
        return [a for a in self.agents.values() if a.category == category]
    
    def list_by_protocol(self, protocol: AgentProtocol) -> List[Agent]:
        """List agents by protocol type."""
        return [a for a in self.agents.values() if a.protocol == protocol]
    
    def list_strict_agents(self) -> List[Agent]:
        """List all strict protocol agents (mandatory gates)."""
        return self.list_by_protocol(AgentProtocol.STRICT)
    
    def list_review_agents(self) -> List[Agent]:
        """List all review agents."""
        return self.list_by_category(AgentCategory.REVIEW)
    
    def search_by_tags(self, tags: List[str], min_matches: int = 1) -> List[Agent]:
        """
        Search agents by tags.
        
        Args:
            tags: Tags to search for
            min_matches: Minimum number of matching tags required
        
        Returns:
            List of agents with at least min_matches tags
        """
        results = []
        for agent in self.agents.values():
            if agent.matches_tags(tags) >= min_matches:
                results.append(agent)
        return results
    
    def search_by_domain(self, domains: List[str]) -> List[Agent]:
        """Search agents by domain."""
        return [a for a in self.agents.values() if a.matches_domains(domains)]
    
    def search_by_role(self, roles: List[str]) -> List[Agent]:
        """Search agents by role."""
        return [a for a in self.agents.values() if a.matches_roles(roles)]
    
    def find_best_match(
        self,
        tags: List[str],
        domains: Optional[List[str]] = None,
        roles: Optional[List[str]] = None,
    ) -> Optional[Agent]:
        """
        Find the best matching agent for given criteria.
        
        Uses weighted scoring:
        - Tag matches: 2 points each
        - Domain match: 1 point
        - Role match: 1 point
        
        Args:
            tags: Required tags for the task
            domains: Optional domain filter
            roles: Optional role filter
        
        Returns:
            Best matching agent or None
        """
        candidates = list(self.agents.values())
        
        # Filter by domain and role if provided
        if domains:
            candidates = [a for a in candidates if a.matches_domains(domains)]
        if roles:
            candidates = [a for a in candidates if a.matches_roles(roles)]
        
        if not candidates:
            return None
        
        # Score by tag matches
        scored = []
        for agent in candidates:
            score = agent.matches_tags(tags) * 2
            
            # Add bonus for exact tag matches
            if set(tags).issubset(set(agent.tags)):
                score += 5
            
            scored.append((agent, score))
        
        # Sort by score descending
        scored.sort(key=lambda x: x[1], reverse=True)
        
        return scored[0][0] if scored else None
    
    def get_all_tags(self) -> Set[str]:
        """Get all unique tags across all agents."""
        tags = set()
        for agent in self.agents.values():
            tags.update(agent.tags)
        return tags
    
    def get_all_domains(self) -> Set[str]:
        """Get all unique domains across all agents."""
        domains = set()
        for agent in self.agents.values():
            domains.update(agent.domains)
        return domains
    
    def get_statistics(self) -> Dict[str, int]:
        """Get registry statistics."""
        stats = {
            "total_agents": len(self.agents),
            "by_category": {},
            "by_protocol": {},
        }
        
        for category in AgentCategory:
            count = len(self.list_by_category(category))
            if count > 0:
                stats["by_category"][category.value] = count
        
        for protocol in AgentProtocol:
            count = len(self.list_by_protocol(protocol))
            if count > 0:
                stats["by_protocol"][protocol.value] = count
        
        return stats
    
    def save_index(self, path: Optional[Path] = None) -> None:
        """Save registry index to JSON file."""
        path = path or self.index_path
        if not path:
            return
        
        index_data = {
            "version": "1.0.0",
            "generated_at": datetime.now().isoformat(),
            "statistics": self.get_statistics(),
            "agents": [a.to_dict() for a in self.agents.values()],
        }
        
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(index_data, f, indent=2, ensure_ascii=False)
    
    def load_index(self, path: Optional[Path] = None) -> None:
        """Load registry index from JSON file."""
        path = path or self.index_path
        if not path or not path.exists():
            return
        
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        self.agents.clear()
        for agent_data in data.get("agents", []):
            agent = Agent.from_dict(agent_data)
            self.agents[agent.slug] = agent
    
    def load_from_directory(self, directory: Path) -> int:
        """
        Load agents from a directory structure.
        
        Expected structure:
        agents/
          engineering/
            backend-engineer.md
            frontend-engineer.md
          review/
            qa-verifier.md
            security-reviewer.md
        
        Args:
            directory: Root directory containing agent definitions
        
        Returns:
            Number of agents loaded
        """
        count = 0
        
        for category_dir in directory.iterdir():
            if not category_dir.is_dir():
                continue
            
            try:
                category = AgentCategory(category_dir.name.replace("-", "_"))
            except ValueError:
                continue
            
            for agent_file in category_dir.glob("*.md"):
                try:
                    content = agent_file.read_text(encoding='utf-8')
                    agent = Agent.from_yaml(content)
                    agent.category = category  # Override with directory category
                    self.add_agent(agent)
                    count += 1
                except Exception as e:
                    print(f"Warning: Failed to load {agent_file}: {e}")
        
        return count
    
    @classmethod
    def create_default_registry(cls) -> "AgentRegistry":
        """Create a registry with default agents."""
        from .agent import (
            create_qa_verifier_agent,
            create_security_reviewer_agent,
            create_scout_agent,
        )
        
        registry = cls()
        
        # Add orchestration agents
        registry.add_agent(create_scout_agent())
        
        # Add review agents
        registry.add_agent(create_qa_verifier_agent())
        registry.add_agent(create_security_reviewer_agent())
        
        return registry
