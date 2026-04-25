"""
ProtocolForge - Agent Router Module

Routes tasks to appropriate agents based on tags, domains, and roles.
"""

from dataclasses import dataclass, field
from typing import List, Dict, Optional, Any
from enum import Enum

from .agent import Agent, AgentCategory, AgentProtocol
from .registry import AgentRegistry


class RoutingStrategy(Enum):
    """Routing strategy for agent selection"""
    BEST_MATCH = "best_match"  # Select single best match
    ALL_MATCHES = "all_matches"  # Select all matching agents
    CATEGORY_FIRST = "category_first"  # Filter by category first
    TAG_WEIGHTED = "tag_weighted"  # Weight by tag frequency


@dataclass
class RoutingContext:
    """Context for agent routing decision"""
    task_description: str
    tags: List[str] = field(default_factory=list)
    domains: List[str] = field(default_factory=list)
    roles: List[str] = field(default_factory=list)
    file_paths: List[str] = field(default_factory=list)
    project_metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "task_description": self.task_description,
            "tags": self.tags,
            "domains": self.domains,
            "roles": self.roles,
            "file_paths": self.file_paths,
            "project_metadata": self.project_metadata,
        }


@dataclass
class RoutingResult:
    """Result of agent routing"""
    selected_agents: List[Agent]
    routing_context: RoutingContext
    scores: Dict[str, float] = field(default_factory=dict)
    strategy_used: RoutingStrategy = RoutingStrategy.BEST_MATCH
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "selected_agents": [a.slug for a in self.selected_agents],
            "routing_context": self.routing_context.to_dict(),
            "scores": self.scores,
            "strategy_used": self.strategy_used.value,
        }


class AgentRouter:
    """
    Routes tasks to appropriate agents.
    
    Uses multiple signals for intelligent agent selection:
    - Task tags and keywords
    - Project domain
    - Required roles
    - File paths being modified
    """
    
    # Tag inference rules
    TAG_PATTERNS = {
        # Security-related
        "security": ["auth", "login", "password", "token", "jwt", "oauth", "security", "vulnerability", "cve"],
        "testing": ["test", "spec", "coverage", "jest", "pytest", "unittest", "e2e"],
        "api": ["api", "rest", "graphql", "endpoint", "route", "controller"],
        "database": ["sql", "postgres", "mysql", "mongodb", "database", "migration", "query"],
        "frontend": ["react", "vue", "angular", "css", "html", "ui", "component"],
        "backend": ["server", "api", "service", "worker", "queue", "cron"],
        "documentation": ["doc", "readme", "markdown", "guide", "tutorial"],
        "performance": ["perf", "optimization", "benchmark", "slow", "latency"],
        "deployment": ["deploy", "ci", "cd", "docker", "kubernetes", "pipeline"],
    }
    
    def __init__(
        self,
        registry: AgentRegistry,
        strategy: RoutingStrategy = RoutingStrategy.BEST_MATCH,
    ):
        """
        Initialize the router.
        
        Args:
            registry: Agent registry to route from
            strategy: Default routing strategy
        """
        self.registry = registry
        self.strategy = strategy
    
    def route(self, context: RoutingContext) -> RoutingResult:
        """
        Route a task to appropriate agents.
        
        Args:
            context: Routing context with task details
        
        Returns:
            RoutingResult with selected agents
        """
        # Infer tags from task description if not provided
        inferred_tags = self._infer_tags(context.task_description)
        all_tags = list(set(context.tags + inferred_tags))
        
        # Score all agents
        scores = {}
        for agent in self.registry.list_agents():
            score = self._calculate_score(agent, all_tags, context)
            if score > 0:
                scores[agent.slug] = score
        
        # Select agents based on strategy
        selected = self._select_agents(scores, context)
        
        return RoutingResult(
            selected_agents=selected,
            routing_context=context,
            scores=scores,
            strategy_used=self.strategy,
        )
    
    def route_to_gates(self) -> List[Agent]:
        """
        Get all mandatory gate agents.
        
        These are strict protocol agents that must be invoked
        before code changes can be completed.
        """
        return self.registry.list_strict_agents()
    
    def route_to_reviewers(self, context: RoutingContext) -> List[Agent]:
        """
        Route to review agents for a task.
        
        Args:
            context: Routing context
        
        Returns:
            List of appropriate reviewers
        """
        # Get all review agents
        reviewers = self.registry.list_review_agents()
        
        # Score each reviewer
        inferred_tags = self._infer_tags(context.task_description)
        all_tags = list(set(context.tags + inferred_tags))
        
        scored = []
        for agent in reviewers:
            score = self._calculate_score(agent, all_tags, context)
            if score > 0:
                scored.append((agent, score))
        
        # Sort by score
        scored.sort(key=lambda x: x[1], reverse=True)
        
        return [agent for agent, score in scored]
    
    def _infer_tags(self, text: str) -> List[str]:
        """Infer tags from text content."""
        text_lower = text.lower()
        inferred = []
        
        for tag, patterns in self.TAG_PATTERNS.items():
            for pattern in patterns:
                if pattern in text_lower:
                    inferred.append(tag)
                    break
        
        return inferred
    
    def _calculate_score(
        self,
        agent: Agent,
        tags: List[str],
        context: RoutingContext,
    ) -> float:
        """Calculate agent relevance score."""
        score = 0.0
        
        # Tag matching (most important)
        tag_matches = agent.matches_tags(tags)
        score += tag_matches * 2.0
        
        # Bonus for exact subset match
        if set(tags).issubset(set(agent.tags)):
            score += 5.0
        
        # Domain matching
        if context.domains and agent.matches_domains(context.domains):
            score += 1.5
        
        # Role matching
        if context.roles and agent.matches_roles(context.roles):
            score += 1.0
        
        # File path hints
        if context.file_paths:
            path_tags = self._extract_path_tags(context.file_paths)
            path_matches = agent.matches_tags(path_tags)
            score += path_matches * 0.5
        
        # Category bonus for orchestration/review
        if agent.category == AgentCategory.ORCHESTRATION:
            score += 0.5
        if agent.category == AgentCategory.REVIEW:
            score += 0.3
        
        return score
    
    def _extract_path_tags(self, file_paths: List[str]) -> List[str]:
        """Extract relevant tags from file paths."""
        tags = []
        
        for path in file_paths:
            path_lower = path.lower()
            
            # Extension hints
            if path_lower.endswith(('.py',)):
                tags.append('python')
            elif path_lower.endswith(('.js', '.ts', '.jsx', '.tsx')):
                tags.append('javascript')
            elif path_lower.endswith(('.go',)):
                tags.append('go')
            elif path_lower.endswith(('.rs',)):
                tags.append('rust')
            
            # Directory hints
            if 'test' in path_lower:
                tags.append('testing')
            if 'api' in path_lower:
                tags.append('api')
            if 'src' in path_lower:
                tags.append('source')
            if 'docs' in path_lower or 'doc' in path_lower:
                tags.append('documentation')
        
        return list(set(tags))
    
    def _select_agents(
        self,
        scores: Dict[str, float],
        context: RoutingContext,
    ) -> List[Agent]:
        """Select agents based on scores and strategy."""
        if not scores:
            return []
        
        # Sort by score
        sorted_slugs = sorted(scores.keys(), key=lambda s: scores[s], reverse=True)
        
        if self.strategy == RoutingStrategy.BEST_MATCH:
            # Return single best match
            best_slug = sorted_slugs[0]
            agent = self.registry.get_agent(best_slug)
            return [agent] if agent else []
        
        elif self.strategy == RoutingStrategy.ALL_MATCHES:
            # Return all matches
            agents = []
            for slug in sorted_slugs:
                agent = self.registry.get_agent(slug)
                if agent:
                    agents.append(agent)
            return agents
        
        elif self.strategy == RoutingStrategy.CATEGORY_FIRST:
            # Group by category and select best from each
            by_category = {}
            for slug, score in scores.items():
                agent = self.registry.get_agent(slug)
                if agent:
                    cat = agent.category.value
                    if cat not in by_category or by_category[cat][1] < score:
                        by_category[cat] = (agent, score)
            
            return [agent for agent, _ in by_category.values()]
        
        elif self.strategy == RoutingStrategy.TAG_WEIGHTED:
            # Return top N agents based on score threshold
            threshold = 2.0  # Minimum score
            agents = []
            for slug in sorted_slugs:
                if scores[slug] >= threshold:
                    agent = self.registry.get_agent(slug)
                    if agent:
                        agents.append(agent)
            return agents
        
        return []
    
    def get_recommendations(self, context: RoutingContext) -> Dict[str, Any]:
        """
        Get routing recommendations for a task.
        
        Returns detailed information about:
        - Recommended agents
        - Required gates
        - Suggested reviewers
        
        Args:
            context: Routing context
        
        Returns:
            Dictionary with recommendations
        """
        routing_result = self.route(context)
        gates = self.route_to_gates()
        reviewers = self.route_to_reviewers(context)
        
        return {
            "recommended_agents": [a.slug for a in routing_result.selected_agents],
            "required_gates": [a.slug for a in gates],
            "suggested_reviewers": [a.slug for a in reviewers],
            "routing_scores": routing_result.scores,
            "inferred_tags": self._infer_tags(context.task_description),
        }
