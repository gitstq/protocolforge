"""
ProtocolForge - Hook System Module

Implements mechanical enforcement through IDE hooks.
"""

from dataclasses import dataclass, field
from typing import List, Dict, Optional, Any, Callable
from enum import Enum
from datetime import datetime
import json
import os
from pathlib import Path


class HookPhase(Enum):
    """Hook execution phases"""
    SESSION_START = "sessionStart"
    BEFORE_FILE_EDIT = "beforeFileEdit"
    AFTER_FILE_EDIT = "afterFileEdit"
    SUBAGENT_START = "subagentStart"
    SUBAGENT_STOP = "subagentStop"
    STOP = "stop"  # Final gate check


@dataclass
class HookResult:
    """Result from hook execution"""
    success: bool
    phase: HookPhase
    message: Optional[str] = None
    followup_message: Optional[str] = None  # Message to AI if gate fails
    should_block: bool = False  # Whether to block the action
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "phase": self.phase.value,
            "message": self.message,
            "followup_message": self.followup_message,
            "should_block": self.should_block,
            "metadata": self.metadata,
        }


@dataclass
class SessionState:
    """State for the current session"""
    session_id: str
    correlation_id: str
    started_at: datetime
    files_modified: List[str] = field(default_factory=list)
    subagents_invoked: List[str] = field(default_factory=list)
    reviews_completed: List[str] = field(default_factory=list)
    memory_updated: bool = False
    incidents: List[Dict[str, Any]] = field(default_factory=list)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "session_id": self.session_id,
            "correlation_id": self.correlation_id,
            "started_at": self.started_at.isoformat(),
            "files_modified": self.files_modified,
            "subagents_invoked": self.subagents_invoked,
            "reviews_completed": self.reviews_completed,
            "memory_updated": self.memory_updated,
            "incidents": self.incidents,
        }


class HookManager:
    """
    Manages hook execution for mechanical protocol enforcement.
    
    Hooks are triggered at specific phases and can block actions
    if protocol requirements are not met.
    """
    
    def __init__(self, config_path: Optional[Path] = None):
        """
        Initialize the hook manager.
        
        Args:
            config_path: Path to hook configuration file
        """
        self.config_path = config_path
        self._hooks: Dict[HookPhase, List[Callable]] = {phase: [] for phase in HookPhase}
        self._session_state: Optional[SessionState] = None
        self._config: Dict[str, Any] = {}
        
        if config_path and config_path.exists():
            self._load_config()
    
    def _load_config(self) -> None:
        """Load hook configuration from file."""
        try:
            with open(self.config_path, 'r', encoding='utf-8') as f:
                self._config = json.load(f)
        except Exception:
            self._config = {}
    
    def register_hook(self, phase: HookPhase, hook: Callable) -> None:
        """
        Register a hook function for a specific phase.
        
        Args:
            phase: The phase to hook into
            hook: Callable that takes (context) and returns HookResult
        """
        self._hooks[phase].append(hook)
    
    def start_session(self, session_id: Optional[str] = None) -> SessionState:
        """
        Start a new session and initialize state.
        
        Args:
            session_id: Optional session ID (auto-generated if not provided)
        
        Returns:
            The new session state
        """
        import time
        import os
        
        # Generate correlation ID: <unix-seconds><pid4>
        correlation_id = f"{int(time.time())}{os.getpid() % 10000:04d}"
        
        self._session_state = SessionState(
            session_id=session_id or correlation_id,
            correlation_id=correlation_id,
            started_at=datetime.now(),
        )
        
        # Execute session start hooks
        self.execute_hooks(HookPhase.SESSION_START, {"session": self._session_state})
        
        return self._session_state
    
    def execute_hooks(self, phase: HookPhase, context: Dict[str, Any]) -> List[HookResult]:
        """
        Execute all hooks for a phase.
        
        Args:
            phase: The hook phase
            context: Execution context
        
        Returns:
            List of hook results
        """
        results = []
        
        for hook in self._hooks.get(phase, []):
            try:
                result = hook(context)
                if isinstance(result, HookResult):
                    results.append(result)
                elif isinstance(result, dict):
                    results.append(HookResult(
                        success=result.get("success", True),
                        phase=phase,
                        message=result.get("message"),
                        followup_message=result.get("followup_message"),
                        should_block=result.get("should_block", False),
                    ))
            except Exception as e:
                results.append(HookResult(
                    success=False,
                    phase=phase,
                    message=f"Hook error: {str(e)}",
                    should_block=False,
                ))
        
        return results
    
    def on_file_edit(self, file_path: str, content: str, is_before: bool = True) -> HookResult:
        """
        Handle file edit event.
        
        Args:
            file_path: Path to the file being edited
            content: File content
            is_before: True for before edit, False for after
        
        Returns:
            Hook result indicating if edit should proceed
        """
        if not self._session_state:
            return HookResult(success=True, phase=HookPhase.BEFORE_FILE_EDIT, message="No active session")
        
        phase = HookPhase.BEFORE_FILE_EDIT if is_before else HookPhase.AFTER_FILE_EDIT
        
        context = {
            "session": self._session_state,
            "file_path": file_path,
            "content": content,
        }
        
        # Track file modifications
        if not is_before and file_path not in self._session_state.files_modified:
            self._session_state.files_modified.append(file_path)
        
        results = self.execute_hooks(phase, context)
        
        # Check if any hook wants to block
        for result in results:
            if result.should_block:
                return result
        
        return HookResult(success=True, phase=phase)
    
    def on_subagent_start(self, agent_slug: str, task: str) -> HookResult:
        """
        Handle subagent invocation.
        
        Args:
            agent_slug: Identifier for the subagent
            task: Task description
        
        Returns:
            Hook result
        """
        if not self._session_state:
            return HookResult(success=True, phase=HookPhase.SUBAGENT_START)
        
        context = {
            "session": self._session_state,
            "agent_slug": agent_slug,
            "task": task,
        }
        
        # Track subagent invocation
        if agent_slug not in self._session_state.subagents_invoked:
            self._session_state.subagents_invoked.append(agent_slug)
        
        results = self.execute_hooks(HookPhase.SUBAGENT_START, context)
        
        for result in results:
            if result.should_block:
                return result
        
        return HookResult(success=True, phase=HookPhase.SUBAGENT_START)
    
    def on_subagent_stop(self, agent_slug: str, verdict: str) -> HookResult:
        """
        Handle subagent completion.
        
        Args:
            agent_slug: Identifier for the subagent
            verdict: Completion verdict (success/failure/etc.)
        
        Returns:
            Hook result
        """
        if not self._session_state:
            return HookResult(success=True, phase=HookPhase.SUBAGENT_STOP)
        
        context = {
            "session": self._session_state,
            "agent_slug": agent_slug,
            "verdict": verdict,
        }
        
        # Track review completion
        if verdict == "success" and agent_slug not in self._session_state.reviews_completed:
            self._session_state.reviews_completed.append(agent_slug)
        
        results = self.execute_hooks(HookPhase.SUBAGENT_STOP, context)
        
        for result in results:
            if result.should_block:
                return result
        
        return HookResult(success=True, phase=HookPhase.SUBAGENT_STOP)
    
    def on_stop(self, loop_limit: int = 3) -> HookResult:
        """
        Final gate check before session ends.
        
        This is the critical enforcement point - the AI cannot
        complete a turn without passing all required gates.
        
        Args:
            loop_limit: Maximum retry attempts
        
        Returns:
            Hook result indicating if session can end
        """
        if not self._session_state:
            return HookResult(success=True, phase=HookPhase.STOP, message="No active session")
        
        context = {
            "session": self._session_state,
            "loop_limit": loop_limit,
        }
        
        results = self.execute_hooks(HookPhase.STOP, context)
        
        # Check all gate requirements
        missing_requirements = []
        
        # 1. Check if any files were modified
        if self._session_state.files_modified:
            # 2. Check if QA verifier ran
            if "qa-verifier" not in self._session_state.subagents_invoked:
                missing_requirements.append("qa-verifier review")
            
            # 3. Check if at least one review agent was invoked
            if not self._session_state.reviews_completed:
                missing_requirements.append("any review agent")
            
            # 4. Check if memory was updated
            if not self._session_state.memory_updated:
                missing_requirements.append("memory update (session-handoff.md)")
        
        if missing_requirements:
            followup = (
                f"⚠️ Protocol requirements not met:\n"
                f"Missing: {', '.join(missing_requirements)}\n\n"
                f"Please invoke the required reviewers and update memory before completing."
            )
            
            return HookResult(
                success=False,
                phase=HookPhase.STOP,
                followup_message=followup,
                should_block=True,
            )
        
        return HookResult(success=True, phase=HookPhase.STOP, message="All gates passed")
    
    def mark_memory_updated(self) -> None:
        """Mark that memory has been updated this session."""
        if self._session_state:
            self._session_state.memory_updated = True
    
    def get_session_state(self) -> Optional[SessionState]:
        """Get current session state."""
        return self._session_state
    
    def save_state(self, path: Path) -> None:
        """Save session state to file."""
        if self._session_state:
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(self._session_state.to_dict(), f, indent=2)
    
    def load_state(self, path: Path) -> Optional[SessionState]:
        """Load session state from file."""
        if path.exists():
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            self._session_state = SessionState(
                session_id=data["session_id"],
                correlation_id=data["correlation_id"],
                started_at=datetime.fromisoformat(data["started_at"]),
                files_modified=data.get("files_modified", []),
                subagents_invoked=data.get("subagents_invoked", []),
                reviews_completed=data.get("reviews_completed", []),
                memory_updated=data.get("memory_updated", False),
                incidents=data.get("incidents", []),
            )
            
            return self._session_state
        
        return None


# Built-in gate hooks

def create_qa_gate_hook() -> Callable:
    """Create a hook that requires QA verification."""
    def qa_gate(context: Dict[str, Any]) -> HookResult:
        session = context.get("session")
        
        if session and session.files_modified:
            if "qa-verifier" not in session.subagents_invoked:
                return HookResult(
                    success=False,
                    phase=HookPhase.STOP,
                    followup_message="⚠️ QA verification required before completing code changes.",
                    should_block=True,
                )
        
        return HookResult(success=True, phase=HookPhase.STOP)
    
    return qa_gate


def create_memory_gate_hook() -> Callable:
    """Create a hook that requires memory update."""
    def memory_gate(context: Dict[str, Any]) -> HookResult:
        session = context.get("session")
        
        if session and session.files_modified:
            if not session.memory_updated:
                return HookResult(
                    success=False,
                    phase=HookPhase.STOP,
                    followup_message="⚠️ Memory update required. Run session-handoff update.",
                    should_block=True,
                )
        
        return HookResult(success=True, phase=HookPhase.STOP)
    
    return memory_gate


def create_review_gate_hook(required_reviews: List[str] = None) -> Callable:
    """Create a hook that requires specific reviews."""
    required_reviews = required_reviews or ["qa-verifier"]
    
    def review_gate(context: Dict[str, Any]) -> HookResult:
        session = context.get("session")
        
        if session and session.files_modified:
            missing = []
            for review in required_reviews:
                if review not in session.reviews_completed:
                    missing.append(review)
            
            if missing:
                return HookResult(
                    success=False,
                    phase=HookPhase.STOP,
                    followup_message=f"⚠️ Required reviews pending: {', '.join(missing)}",
                    should_block=True,
                )
        
        return HookResult(success=True, phase=HookPhase.STOP)
    
    return review_gate
