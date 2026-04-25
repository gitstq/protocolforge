"""
ProtocolForge - Protocol Definition Module

Defines the core protocol structure for workflow enforcement.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import List, Dict, Optional, Any, Callable
from datetime import datetime
import json
import yaml


class ProtocolStatus(Enum):
    """Protocol execution status"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


class StepType(Enum):
    """Types of protocol steps"""
    GATE = "gate"  # Mandatory checkpoint
    ACTION = "action"  # Executable action
    REVIEW = "review"  # Review step
    VALIDATION = "validation"  # Validation check


@dataclass
class ProtocolStep:
    """
    A single step in a protocol workflow.
    
    Attributes:
        name: Unique identifier for this step
        description: Human-readable description
        step_type: Type of step (gate/action/review/validation)
        required: Whether this step is mandatory
        timeout: Maximum execution time in seconds (0 = no limit)
        retries: Number of retry attempts on failure
        dependencies: List of step names that must complete first
        on_failure: Action to take on failure (abort/continue/skip)
        metadata: Additional step configuration
    """
    name: str
    description: str
    step_type: StepType = StepType.ACTION
    required: bool = True
    timeout: int = 0
    retries: int = 0
    dependencies: List[str] = field(default_factory=list)
    on_failure: str = "abort"
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    # Runtime state
    status: ProtocolStatus = ProtocolStatus.PENDING
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    result: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert step to dictionary representation"""
        return {
            "name": self.name,
            "description": self.description,
            "step_type": self.step_type.value,
            "required": self.required,
            "timeout": self.timeout,
            "retries": self.retries,
            "dependencies": self.dependencies,
            "on_failure": self.on_failure,
            "metadata": self.metadata,
            "status": self.status.value,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "result": self.result,
            "error_message": self.error_message,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ProtocolStep":
        """Create step from dictionary"""
        return cls(
            name=data["name"],
            description=data["description"],
            step_type=StepType(data.get("step_type", "action")),
            required=data.get("required", True),
            timeout=data.get("timeout", 0),
            retries=data.get("retries", 0),
            dependencies=data.get("dependencies", []),
            on_failure=data.get("on_failure", "abort"),
            metadata=data.get("metadata", {}),
            status=ProtocolStatus(data.get("status", "pending")),
        )


@dataclass
class Protocol:
    """
    A complete protocol workflow definition.
    
    ProtocolForge enforces protocols through mechanical gates,
    ensuring AI assistants cannot skip mandatory steps.
    
    Attributes:
        name: Unique protocol identifier
        version: Protocol version (semver)
        description: Human-readable protocol description
        steps: Ordered list of protocol steps
        triggers: Events that activate this protocol
        on_violation: Action when protocol is violated
        tags: Classification tags for routing
        metadata: Additional protocol configuration
    """
    name: str
    version: str = "1.0.0"
    description: str = ""
    steps: List[ProtocolStep] = field(default_factory=list)
    triggers: List[str] = field(default_factory=list)
    on_violation: str = "block"  # block/warn/allow
    tags: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    # Runtime state
    active_step: Optional[str] = None
    status: ProtocolStatus = ProtocolStatus.PENDING
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    
    def add_step(self, step: ProtocolStep) -> "Protocol":
        """Add a step to the protocol"""
        self.steps.append(step)
        return self
    
    def get_step(self, name: str) -> Optional[ProtocolStep]:
        """Get a step by name"""
        for step in self.steps:
            if step.name == name:
                return step
        return None
    
    def get_gate_steps(self) -> List[ProtocolStep]:
        """Get all mandatory gate steps"""
        return [s for s in self.steps if s.step_type == StepType.GATE and s.required]
    
    def get_pending_steps(self) -> List[ProtocolStep]:
        """Get all pending steps"""
        return [s for s in self.steps if s.status == ProtocolStatus.PENDING]
    
    def get_completed_steps(self) -> List[ProtocolStep]:
        """Get all completed steps"""
        return [s for s in self.steps if s.status == ProtocolStatus.COMPLETED]
    
    def validate_dependencies(self) -> List[str]:
        """
        Validate that all step dependencies exist and are satisfiable.
        Returns list of validation errors (empty if valid).
        """
        errors = []
        step_names = {s.name for s in self.steps}
        
        for step in self.steps:
            for dep in step.dependencies:
                if dep not in step_names:
                    errors.append(f"Step '{step.name}' depends on non-existent step '{dep}'")
        
        # Check for circular dependencies
        visited = set()
        path = set()
        
        def check_cycle(step_name: str) -> bool:
            if step_name in path:
                return True
            if step_name in visited:
                return False
            
            visited.add(step_name)
            path.add(step_name)
            
            step = self.get_step(step_name)
            if step:
                for dep in step.dependencies:
                    if check_cycle(dep):
                        errors.append(f"Circular dependency detected: {step_name} -> {dep}")
                        return True
            
            path.remove(step_name)
            return False
        
        for step in self.steps:
            check_cycle(step.name)
        
        return errors
    
    def to_yaml(self) -> str:
        """Export protocol to YAML format"""
        data = {
            "name": self.name,
            "version": self.version,
            "description": self.description,
            "steps": [s.to_dict() for s in self.steps],
            "triggers": self.triggers,
            "on_violation": self.on_violation,
            "tags": self.tags,
            "metadata": self.metadata,
        }
        return yaml.dump(data, default_flow_style=False, allow_unicode=True)
    
    def to_json(self) -> str:
        """Export protocol to JSON format"""
        return json.dumps(self.to_dict(), indent=2, ensure_ascii=False)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert protocol to dictionary"""
        return {
            "name": self.name,
            "version": self.version,
            "description": self.description,
            "steps": [s.to_dict() for s in self.steps],
            "triggers": self.triggers,
            "on_violation": self.on_violation,
            "tags": self.tags,
            "metadata": self.metadata,
            "active_step": self.active_step,
            "status": self.status.value,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
        }
    
    @classmethod
    def from_yaml(cls, yaml_content: str) -> "Protocol":
        """Load protocol from YAML"""
        data = yaml.safe_load(yaml_content)
        return cls.from_dict(data)
    
    @classmethod
    def from_json(cls, json_content: str) -> "Protocol":
        """Load protocol from JSON"""
        data = json.loads(json_content)
        return cls.from_dict(data)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Protocol":
        """Create protocol from dictionary"""
        protocol = cls(
            name=data["name"],
            version=data.get("version", "1.0.0"),
            description=data.get("description", ""),
            triggers=data.get("triggers", []),
            on_violation=data.get("on_violation", "block"),
            tags=data.get("tags", []),
            metadata=data.get("metadata", {}),
        )
        
        for step_data in data.get("steps", []):
            protocol.steps.append(ProtocolStep.from_dict(step_data))
        
        return protocol


# Predefined Protocol Templates

def create_code_review_protocol() -> Protocol:
    """Create a standard code review protocol"""
    protocol = Protocol(
        name="code-review",
        version="1.0.0",
        description="Standard code review protocol with QA verification",
        triggers=["file_edit", "code_change"],
        tags=["development", "quality"],
    )
    
    protocol.add_step(ProtocolStep(
        name="syntax_check",
        description="Verify code syntax is valid",
        step_type=StepType.VALIDATION,
        required=True,
        timeout=30,
    ))
    
    protocol.add_step(ProtocolStep(
        name="qa_review",
        description="Run QA verification",
        step_type=StepType.GATE,
        required=True,
        dependencies=["syntax_check"],
        on_failure="block",
    ))
    
    protocol.add_step(ProtocolStep(
        name="security_scan",
        description="Scan for security vulnerabilities",
        step_type=StepType.REVIEW,
        required=True,
        dependencies=["syntax_check"],
    ))
    
    protocol.add_step(ProtocolStep(
        name="performance_check",
        description="Check for performance issues",
        step_type=StepType.REVIEW,
        required=False,
        dependencies=["qa_review"],
    ))
    
    protocol.add_step(ProtocolStep(
        name="final_approval",
        description="Final approval gate",
        step_type=StepType.GATE,
        required=True,
        dependencies=["security_scan", "performance_check"],
        on_failure="block",
    ))
    
    return protocol


def create_deployment_protocol() -> Protocol:
    """Create a deployment protocol"""
    protocol = Protocol(
        name="deployment",
        version="1.0.0",
        description="Production deployment protocol",
        triggers=["deploy", "release"],
        tags=["operations", "production"],
    )
    
    protocol.add_step(ProtocolStep(
        name="pre_flight_check",
        description="Verify all pre-deployment conditions",
        step_type=StepType.GATE,
        required=True,
    ))
    
    protocol.add_step(ProtocolStep(
        name="backup",
        description="Create backup before deployment",
        step_type=StepType.ACTION,
        required=True,
        dependencies=["pre_flight_check"],
    ))
    
    protocol.add_step(ProtocolStep(
        name="deploy",
        description="Execute deployment",
        step_type=StepType.ACTION,
        required=True,
        dependencies=["backup"],
        timeout=300,
        retries=3,
    ))
    
    protocol.add_step(ProtocolStep(
        name="smoke_test",
        description="Run smoke tests after deployment",
        step_type=StepType.VALIDATION,
        required=True,
        dependencies=["deploy"],
        timeout=60,
    ))
    
    protocol.add_step(ProtocolStep(
        name="rollback_check",
        description="Verify deployment success or trigger rollback",
        step_type=StepType.GATE,
        required=True,
        dependencies=["smoke_test"],
        on_failure="rollback",
    ))
    
    return protocol
