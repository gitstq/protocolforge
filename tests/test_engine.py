"""Tests for ProtocolForge engine module."""

import unittest
from protocolforge.engine.protocol import (
    Protocol, ProtocolStep, ProtocolStatus, StepType,
    create_code_review_protocol, create_deployment_protocol,
)
from protocolforge.engine.executor import ProtocolExecutor, ExecutionResult
from protocolforge.engine.hooks import (
    HookManager, HookPhase, HookResult, SessionState,
    create_qa_gate_hook, create_memory_gate_hook, create_review_gate_hook,
)


class TestProtocolStep(unittest.TestCase):
    def test_step_creation(self):
        step = ProtocolStep(name="test", description="Test step")
        self.assertEqual(step.name, "test")
        self.assertEqual(step.step_type, StepType.ACTION)
        self.assertEqual(step.status, ProtocolStatus.PENDING)

    def test_step_to_dict(self):
        step = ProtocolStep(name="test", description="Test", step_type=StepType.GATE)
        d = step.to_dict()
        self.assertEqual(d["name"], "test")
        self.assertEqual(d["step_type"], "gate")

    def test_step_from_dict(self):
        data = {"name": "test", "description": "Test", "step_type": "review"}
        step = ProtocolStep.from_dict(data)
        self.assertEqual(step.step_type, StepType.REVIEW)


class TestProtocol(unittest.TestCase):
    def test_protocol_creation(self):
        p = Protocol(name="test-protocol", description="A test protocol")
        self.assertEqual(p.name, "test-protocol")
        self.assertEqual(len(p.steps), 0)

    def test_add_step(self):
        p = Protocol(name="test")
        p.add_step(ProtocolStep(name="step1", description="Step 1"))
        p.add_step(ProtocolStep(name="step2", description="Step 2"))
        self.assertEqual(len(p.steps), 2)

    def test_get_step(self):
        p = Protocol(name="test")
        p.add_step(ProtocolStep(name="step1", description="Step 1"))
        step = p.get_step("step1")
        self.assertIsNotNone(step)
        self.assertEqual(step.name, "step1")

    def test_validate_dependencies_valid(self):
        p = Protocol(name="test")
        p.add_step(ProtocolStep(name="step1", description="Step 1"))
        p.add_step(ProtocolStep(name="step2", description="Step 2", dependencies=["step1"]))
        errors = p.validate_dependencies()
        self.assertEqual(len(errors), 0)

    def test_validate_dependencies_missing(self):
        p = Protocol(name="test")
        p.add_step(ProtocolStep(name="step1", description="Step 1", dependencies=["nonexistent"]))
        errors = p.validate_dependencies()
        self.assertTrue(len(errors) > 0)

    def test_yaml_roundtrip(self):
        p = Protocol(name="test", version="2.0.0", description="YAML test")
        p.add_step(ProtocolStep(name="step1", description="Step 1"))
        yaml_str = p.to_yaml()
        p2 = Protocol.from_yaml(yaml_str)
        self.assertEqual(p2.name, "test")
        self.assertEqual(p2.version, "2.0.0")
        self.assertEqual(len(p2.steps), 1)

    def test_json_roundtrip(self):
        p = Protocol(name="test", description="JSON test")
        p.add_step(ProtocolStep(name="step1", description="Step 1"))
        json_str = p.to_json()
        p2 = Protocol.from_json(json_str)
        self.assertEqual(p2.name, "test")
        self.assertEqual(len(p2.steps), 1)

    def test_code_review_protocol(self):
        p = create_code_review_protocol()
        self.assertEqual(p.name, "code-review")
        self.assertTrue(len(p.steps) >= 4)
        gates = p.get_gate_steps()
        self.assertTrue(len(gates) >= 1)

    def test_deployment_protocol(self):
        p = create_deployment_protocol()
        self.assertEqual(p.name, "deployment")
        self.assertTrue(len(p.steps) >= 4)


class TestProtocolExecutor(unittest.TestCase):
    def test_execute_simple_protocol(self):
        p = Protocol(name="simple")
        p.add_step(ProtocolStep(name="step1", description="Step 1", required=True))
        executor = ProtocolExecutor()
        result = executor.execute(p, context={"gate_step1_passed": True})
        self.assertTrue(result.success)

    def test_execute_with_gate_failure(self):
        p = Protocol(name="gated")
        p.add_step(ProtocolStep(
            name="gate1", description="Gate 1",
            step_type=StepType.GATE, required=True, on_failure="block",
        ))
        executor = ProtocolExecutor()
        result = executor.execute(p, context={})
        self.assertFalse(result.success)

    def test_execute_with_handler(self):
        p = Protocol(name="handled")
        p.add_step(ProtocolStep(name="custom", description="Custom step"))
        executor = ProtocolExecutor()
        executor.register_handler("custom", lambda step, ctx: {"done": True})
        result = executor.execute(p)
        self.assertTrue(result.success)

    def test_execute_with_dependencies(self):
        p = Protocol(name="deps")
        p.add_step(ProtocolStep(name="step1", description="Step 1"))
        p.add_step(ProtocolStep(name="step2", description="Step 2", dependencies=["step1"]))
        executor = ProtocolExecutor()
        result = executor.execute(p, context={"gate_step1_passed": True, "gate_step2_passed": True})
        self.assertTrue(result.success)

    def test_violation_recording(self):
        executor = ProtocolExecutor()
        executor.record_violation("test-proto", "step1", "skip", "Skipped required step")
        violations = executor.get_violations("test-proto")
        self.assertEqual(len(violations), 1)


class TestHookManager(unittest.TestCase):
    def test_start_session(self):
        mgr = HookManager()
        state = mgr.start_session()
        self.assertIsNotNone(state)
        self.assertIsNotNone(state.session_id)
        self.assertIsNotNone(state.correlation_id)

    def test_file_edit_tracking(self):
        mgr = HookManager()
        mgr.start_session()
        result = mgr.on_file_edit("src/main.py", "content", is_before=False)
        self.assertTrue(result.success)
        state = mgr.get_session_state()
        self.assertIn("src/main.py", state.files_modified)

    def test_subagent_tracking(self):
        mgr = HookManager()
        mgr.start_session()
        mgr.on_subagent_start("qa-verifier", "Check code quality")
        state = mgr.get_session_state()
        self.assertIn("qa-verifier", state.subagents_invoked)

    def test_stop_gate_blocks_without_reviews(self):
        mgr = HookManager()
        mgr.start_session()
        # Simulate file edit without reviews
        mgr.on_file_edit("src/main.py", "content", is_before=False)
        result = mgr.on_stop()
        self.assertTrue(result.should_block)

    def test_stop_gate_passes_with_reviews(self):
        mgr = HookManager()
        mgr.start_session()
        mgr.on_file_edit("src/main.py", "content", is_before=False)
        mgr.on_subagent_start("qa-verifier", "Check code")
        mgr.on_subagent_stop("qa-verifier", "success")
        mgr.mark_memory_updated()
        result = mgr.on_stop()
        self.assertTrue(result.success)

    def test_custom_hook(self):
        mgr = HookManager()
        called = []
        def my_hook(ctx):
            called.append(True)
            return HookResult(success=True, phase=HookPhase.SESSION_START)
        mgr.register_hook(HookPhase.SESSION_START, my_hook)
        mgr.start_session()
        self.assertEqual(len(called), 1)

    def test_qa_gate_hook(self):
        hook = create_qa_gate_hook()
        # Without QA
        state = SessionState(
            session_id="test", correlation_id="corr", started_at=None,
            files_modified=["src/main.py"],
        )
        result = hook({"session": state})
        self.assertTrue(result.should_block)
        # With QA
        state.subagents_invoked.append("qa-verifier")
        result = hook({"session": state})
        self.assertTrue(result.success)

    def test_memory_gate_hook(self):
        hook = create_memory_gate_hook()
        state = SessionState(
            session_id="test", correlation_id="corr", started_at=None,
            files_modified=["src/main.py"], memory_updated=False,
        )
        result = hook({"session": state})
        self.assertTrue(result.should_block)
        state.memory_updated = True
        result = hook({"session": state})
        self.assertTrue(result.success)


if __name__ == "__main__":
    unittest.main()
