"""
ProtocolForge - Protocol Executor Module

Executes protocol workflows with mechanical enforcement.
"""

from dataclasses import dataclass, field
from typing import List, Dict, Optional, Any, Callable
from datetime import datetime
import time
import threading
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
import traceback

from .protocol import Protocol, ProtocolStep, ProtocolStatus, StepType


@dataclass
class ExecutionResult:
    """Result of protocol execution"""
    success: bool
    protocol_name: str
    steps_completed: int
    steps_total: int
    duration_seconds: float
    error_message: Optional[str] = None
    step_results: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "protocol_name": self.protocol_name,
            "steps_completed": self.steps_completed,
            "steps_total": self.steps_total,
            "duration_seconds": self.duration_seconds,
            "error_message": self.error_message,
            "step_results": self.step_results,
        }


@dataclass
class ViolationRecord:
    """Record of a protocol violation"""
    timestamp: datetime
    protocol_name: str
    step_name: str
    violation_type: str
    message: str
    context: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "timestamp": self.timestamp.isoformat(),
            "protocol_name": self.protocol_name,
            "step_name": self.step_name,
            "violation_type": self.violation_type,
            "message": self.message,
            "context": self.context,
        }


class ProtocolExecutor:
    """
    Executes protocol workflows with mechanical enforcement.
    
    The executor ensures that:
    1. All mandatory gates are passed
    2. Dependencies are satisfied before step execution
    3. Timeouts are enforced
    4. Failures are handled according to protocol rules
    """
    
    def __init__(self, max_workers: int = 4):
        """
        Initialize the executor.
        
        Args:
            max_workers: Maximum concurrent step executions
        """
        self.max_workers = max_workers
        self._step_handlers: Dict[str, Callable] = {}
        self._violation_history: List[ViolationRecord] = []
        self._lock = threading.Lock()
        self._current_protocol: Optional[Protocol] = None
    
    def register_handler(self, step_name: str, handler: Callable) -> None:
        """
        Register a custom handler for a step type.
        
        Args:
            step_name: Name of the step to handle
            handler: Callable that takes (step, context) and returns dict
        """
        self._step_handlers[step_name] = handler
    
    def execute(self, protocol: Protocol, context: Optional[Dict[str, Any]] = None) -> ExecutionResult:
        """
        Execute a protocol workflow.
        
        Args:
            protocol: The protocol to execute
            context: Execution context (variables, state, etc.)
        
        Returns:
            ExecutionResult with success status and details
        """
        start_time = time.time()
        context = context or {}
        
        # Validate protocol
        errors = protocol.validate_dependencies()
        if errors:
            return ExecutionResult(
                success=False,
                protocol_name=protocol.name,
                steps_completed=0,
                steps_total=len(protocol.steps),
                duration_seconds=0,
                error_message=f"Protocol validation failed: {'; '.join(errors)}",
            )
        
        # Initialize protocol execution
        protocol.status = ProtocolStatus.RUNNING
        protocol.started_at = datetime.now()
        self._current_protocol = protocol
        
        step_results = {}
        completed_count = 0
        
        try:
            # Execute steps in dependency order
            while True:
                # Find next executable step
                next_step = self._find_next_step(protocol)
                if next_step is None:
                    break
                
                # Execute the step
                result = self._execute_step(next_step, context)
                step_results[next_step.name] = result
                
                if result.get("success"):
                    next_step.status = ProtocolStatus.COMPLETED
                    next_step.completed_at = datetime.now()
                    next_step.result = result
                    completed_count += 1
                else:
                    next_step.status = ProtocolStatus.FAILED
                    next_step.error_message = result.get("error", "Unknown error")
                    
                    # Handle failure based on protocol rules
                    if next_step.required and next_step.on_failure == "block":
                        protocol.status = ProtocolStatus.FAILED
                        protocol.completed_at = datetime.now()
                        
                        return ExecutionResult(
                            success=False,
                            protocol_name=protocol.name,
                            steps_completed=completed_count,
                            steps_total=len(protocol.steps),
                            duration_seconds=time.time() - start_time,
                            error_message=f"Required step '{next_step.name}' failed: {next_step.error_message}",
                            step_results=step_results,
                        )
                    elif next_step.on_failure == "skip":
                        next_step.status = ProtocolStatus.SKIPPED
            
            # Check all required steps completed
            pending_required = [s for s in protocol.steps if s.required and s.status != ProtocolStatus.COMPLETED]
            if pending_required:
                protocol.status = ProtocolStatus.FAILED
                protocol.completed_at = datetime.now()
                
                return ExecutionResult(
                    success=False,
                    protocol_name=protocol.name,
                    steps_completed=completed_count,
                    steps_total=len(protocol.steps),
                    duration_seconds=time.time() - start_time,
                    error_message=f"Required steps not completed: {[s.name for s in pending_required]}",
                    step_results=step_results,
                )
            
            # All good!
            protocol.status = ProtocolStatus.COMPLETED
            protocol.completed_at = datetime.now()
            
            return ExecutionResult(
                success=True,
                protocol_name=protocol.name,
                steps_completed=completed_count,
                steps_total=len(protocol.steps),
                duration_seconds=time.time() - start_time,
                step_results=step_results,
            )
            
        except Exception as e:
            protocol.status = ProtocolStatus.FAILED
            protocol.completed_at = datetime.now()
            
            return ExecutionResult(
                success=False,
                protocol_name=protocol.name,
                steps_completed=completed_count,
                steps_total=len(protocol.steps),
                duration_seconds=time.time() - start_time,
                error_message=f"Execution error: {str(e)}\n{traceback.format_exc()}",
                step_results=step_results,
            )
    
    def _find_next_step(self, protocol: Protocol) -> Optional[ProtocolStep]:
        """Find the next step that can be executed."""
        for step in protocol.steps:
            if step.status != ProtocolStatus.PENDING:
                continue
            
            # Check all dependencies are satisfied
            deps_satisfied = True
            for dep_name in step.dependencies:
                dep_step = protocol.get_step(dep_name)
                if dep_step and dep_step.status != ProtocolStatus.COMPLETED:
                    deps_satisfied = False
                    break
            
            if deps_satisfied:
                return step
        
        return None
    
    def _execute_step(self, step: ProtocolStep, context: Dict[str, Any]) -> Dict[str, Any]:
        """Execute a single step with timeout and retry handling."""
        step.status = ProtocolStatus.RUNNING
        step.started_at = datetime.now()
        
        retries_remaining = step.retries
        last_error = None
        
        while retries_remaining >= 0:
            try:
                # Check for registered handler
                handler = self._step_handlers.get(step.name)
                
                if handler:
                    # Use custom handler
                    if step.timeout > 0:
                        # Execute with timeout
                        with ThreadPoolExecutor(max_workers=1) as executor:
                            future = executor.submit(handler, step, context)
                            try:
                                result = future.result(timeout=step.timeout)
                                return {"success": True, "result": result}
                            except FutureTimeoutError:
                                raise TimeoutError(f"Step '{step.name}' timed out after {step.timeout}s")
                    else:
                        result = handler(step, context)
                        return {"success": True, "result": result}
                else:
                    # Default execution (simulation)
                    result = self._default_step_handler(step, context)
                    return {"success": True, "result": result}
                    
            except Exception as e:
                last_error = str(e)
                retries_remaining -= 1
                
                if retries_remaining >= 0:
                    time.sleep(1)  # Brief pause before retry
        
        return {"success": False, "error": last_error or "Unknown error"}
    
    def _default_step_handler(self, step: ProtocolStep, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Default handler for steps without registered handlers.
        Returns success for non-gate steps, requires explicit pass for gates.
        """
        if step.step_type == StepType.GATE:
            # Gates require explicit context variable to pass
            gate_key = f"gate_{step.name}_passed"
            if context.get(gate_key, False):
                return {"passed": True}
            else:
                raise ValueError(f"Gate '{step.name}' not passed. Set context['{gate_key}'] = True to proceed.")
        
        # Non-gate steps pass by default
        return {"executed": True, "step_type": step.step_type.value}
    
    def record_violation(
        self,
        protocol_name: str,
        step_name: str,
        violation_type: str,
        message: str,
        context: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Record a protocol violation."""
        violation = ViolationRecord(
            timestamp=datetime.now(),
            protocol_name=protocol_name,
            step_name=step_name,
            violation_type=violation_type,
            message=message,
            context=context or {},
        )
        
        with self._lock:
            self._violation_history.append(violation)
    
    def get_violations(self, protocol_name: Optional[str] = None) -> List[ViolationRecord]:
        """Get violation history, optionally filtered by protocol."""
        with self._lock:
            if protocol_name:
                return [v for v in self._violation_history if v.protocol_name == protocol_name]
            return list(self._violation_history)
    
    def clear_violations(self) -> None:
        """Clear all violation records."""
        with self._lock:
            self._violation_history.clear()
    
    def get_status(self) -> Dict[str, Any]:
        """Get current executor status."""
        return {
            "max_workers": self.max_workers,
            "registered_handlers": list(self._step_handlers.keys()),
            "violation_count": len(self._violation_history),
            "current_protocol": self._current_protocol.name if self._current_protocol else None,
            "current_status": self._current_protocol.status.value if self._current_protocol else None,
        }
