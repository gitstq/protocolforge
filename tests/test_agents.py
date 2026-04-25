"""Tests for ProtocolForge agents module."""

import unittest
from protocolforge.agents.agent import (
    Agent, AgentCategory, AgentProtocol,
    create_qa_verifier_agent, create_security_reviewer_agent, create_scout_agent,
)
from protocolforge.agents.registry import AgentRegistry
from protocolforge.agents.router import AgentRouter, RoutingContext, RoutingStrategy


class TestAgent(unittest.TestCase):
    def test_agent_creation(self):
        agent = Agent(slug="test-agent", name="Test Agent", description="A test agent")
        self.assertEqual(agent.slug, "test-agent")
        self.assertEqual(agent.category, AgentCategory.ENGINEERING)
        self.assertEqual(agent.protocol, AgentProtocol.PERSONA)

    def test_tag_matching(self):
        agent = Agent(slug="test", name="Test", description="Test", tags=["python", "api", "backend"])
        self.assertEqual(agent.matches_tags(["python", "backend"]), 2)
        self.assertEqual(agent.matches_tags(["frontend"]), 0)

    def test_domain_matching(self):
        agent = Agent(slug="test", name="Test", description="Test", domains=["backend", "api"])
        self.assertTrue(agent.matches_domains(["backend"]))
        self.assertFalse(agent.matches_domains(["frontend"]))
        self.assertTrue(agent.matches_domains([]))

    def test_yaml_roundtrip(self):
        agent = Agent(
            slug="test", name="Test Agent", description="A test",
            category=AgentCategory.REVIEW,
            protocol=AgentProtocol.READONLY,
            tags=["qa", "testing"],
            body="You are a QA agent.",
        )
        yaml_str = agent.to_yaml()
        agent2 = Agent.from_yaml(yaml_str)
        self.assertEqual(agent2.slug, "test")
        self.assertEqual(agent2.category, AgentCategory.REVIEW)
        self.assertEqual(agent2.protocol, AgentProtocol.READONLY)
        self.assertIn("qa", agent2.tags)

    def test_predefined_agents(self):
        qa = create_qa_verifier_agent()
        self.assertEqual(qa.slug, "qa-verifier")
        self.assertEqual(qa.protocol, AgentProtocol.READONLY)

        sec = create_security_reviewer_agent()
        self.assertEqual(sec.slug, "security-reviewer")
        self.assertEqual(sec.category, AgentCategory.REVIEW)

        scout = create_scout_agent()
        self.assertEqual(scout.slug, "scout")
        self.assertEqual(scout.protocol, AgentProtocol.STRICT)


class TestAgentRegistry(unittest.TestCase):
    def test_default_registry(self):
        registry = AgentRegistry.create_default_registry()
        stats = registry.get_statistics()
        self.assertGreater(stats["total_agents"], 0)

    def test_add_remove_agent(self):
        registry = AgentRegistry()
        agent = Agent(slug="test", name="Test", description="Test")
        registry.add_agent(agent)
        self.assertIsNotNone(registry.get_agent("test"))
        self.assertTrue(registry.remove_agent("test"))
        self.assertIsNone(registry.get_agent("test"))

    def test_search_by_tags(self):
        registry = AgentRegistry.create_default_registry()
        results = registry.search_by_tags(["qa", "quality"])
        self.assertTrue(len(results) > 0)

    def test_find_best_match(self):
        registry = AgentRegistry.create_default_registry()
        agent = registry.find_best_match(tags=["security", "audit"])
        self.assertIsNotNone(agent)
        self.assertIn("security", agent.tags)

    def test_list_by_category(self):
        registry = AgentRegistry.create_default_registry()
        review_agents = registry.list_by_category(AgentCategory.REVIEW)
        self.assertTrue(len(review_agents) > 0)

    def test_get_all_tags(self):
        registry = AgentRegistry.create_default_registry()
        tags = registry.get_all_tags()
        self.assertTrue(len(tags) > 0)


class TestAgentRouter(unittest.TestCase):
    def test_route_by_tags(self):
        registry = AgentRegistry.create_default_registry()
        router = AgentRouter(registry)
        ctx = RoutingContext(task_description="Fix security vulnerability", tags=["security"])
        result = router.route(ctx)
        self.assertTrue(len(result.selected_agents) > 0)

    def test_route_best_match(self):
        registry = AgentRegistry.create_default_registry()
        router = AgentRouter(registry, strategy=RoutingStrategy.BEST_MATCH)
        ctx = RoutingContext(task_description="Verify code quality", tags=["qa"])
        result = router.route(ctx)
        self.assertIsNotNone(result.selected_agents)

    def test_route_to_reviewers(self):
        registry = AgentRegistry.create_default_registry()
        router = AgentRouter(registry)
        ctx = RoutingContext(task_description="Review authentication code", tags=["auth", "security"])
        reviewers = router.route_to_reviewers(ctx)
        self.assertTrue(len(reviewers) > 0)

    def test_tag_inference(self):
        registry = AgentRegistry.create_default_registry()
        router = AgentRouter(registry)
        tags = router._infer_tags("Fix the authentication security vulnerability")
        self.assertIn("security", tags)

    def test_route_to_gates(self):
        registry = AgentRegistry.create_default_registry()
        router = AgentRouter(registry)
        gates = router.route_to_gates()
        self.assertTrue(len(gates) > 0)

    def test_recommendations(self):
        registry = AgentRegistry.create_default_registry()
        router = AgentRouter(registry)
        ctx = RoutingContext(task_description="Deploy to production", tags=["deploy"])
        recs = router.get_recommendations(ctx)
        self.assertIn("recommended_agents", recs)
        self.assertIn("required_gates", recs)


if __name__ == "__main__":
    unittest.main()
