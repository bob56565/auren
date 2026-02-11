"""
AUREN Gate Engine
Two-phase commit + safety gating for command execution
"""

import time
from typing import Optional, Dict, Any
from dataclasses import dataclass
from enum import Enum

class GateState(Enum):
    IDLE = "idle"
    ARMED = "armed"
    PENDING_CONFIRM = "pending_confirm"
    COOLDOWN = "cooldown"

class Reason(Enum):
    FIRED = "fired"
    COOLDOWN = "cooldown_active"
    LOW_CONF = "low_confidence"
    DWELLING = "dwell_in_progress"
    DISARMED = "system_disarmed"
    BLOCKED_RISK = "blocked_by_risk_tier"

@dataclass
class GateResult:
    approved: bool
    command: Optional[str]
    reason: str
    details: Dict[str, Any]

class GateEngine:
    """
    Implements the two-phase commit and safety gating described in the AUREN spec.
    - Confidence threshold
    - Dwell time requirement  
    - Cooldown periods
    - Risk tier enforcement
    - Secondary confirm for high-risk actions
    """
    
    def __init__(
        self,
        confidence_threshold: float = 0.7,
        dwell_ms: int = 1200,
        cooldown_ms: int = 1500,
        armed_window_ms: int = 6000
    ):
        self.confidence_threshold = confidence_threshold
        self.dwell_ms = dwell_ms
        self.cooldown_ms = cooldown_ms
        self.armed_window_ms = armed_window_ms
        
        # State tracking
        self.state = GateState.IDLE
        self.state_entry_time = 0
        self.last_fire_time = 0
        
        # Candidate tracking for dwell
        self.candidate_state: Optional[str] = None
        self.candidate_since: float = 0
        self.pending_command: Optional[str] = None
        self.pending_confirm: bool = False
        
    def arm_system(self) -> bool:
        """Arm the system - opens the listening window"""
        self.state = GateState.ARMED
        self.state_entry_time = time.time() * 1000
        return True
    
    def disarm_system(self):
        """Disarm - close listening window"""
        self.state = GateState.IDLE
        self.candidate_state = None
        self.pending_command = None
        
    def is_armed(self) -> bool:
        """Check if system is armed (with window TTL)"""
        if self.state != GateState.ARMED:
            return False
        
        now = time.time() * 1000
        if now - self.state_entry_time > self.armed_window_ms:
            self.disarm_system()
            return False
        return True
    
    def get_time_remaining(self) -> float:
        """Get remaining armed window time in seconds"""
        if not self.is_armed():
            return 0
        now = time.time() * 1000
        remaining = self.armed_window_ms - (now - self.state_entry_time)
        return max(0, remaining / 1000)
    
    def process_state(
        self,
        detected_state: str,
        confidence: float,
        mapped_command: Optional[str],
        risk_tier: str = "LOW"
    ) -> GateResult:
        """
        Process a detected state through the gating pipeline.
        Returns approval decision with reason.
        """
        now = time.time() * 1000
        
        # Check cooldown
        if now - self.last_fire_time < self.cooldown_ms:
            return GateResult(
                approved=False,
                command=None,
                reason=Reason.COOLDOWN.value,
                details={'cooldown_remaining_ms': self.cooldown_ms - (now - self.last_fire_time)}
            )
        
        # Confidence threshold check
        if confidence < self.confidence_threshold:
            self.candidate_state = None
            return GateResult(
                approved=False,
                command=None,
                reason=Reason.LOW_CONF.value,
                details={'confidence': confidence, 'threshold': self.confidence_threshold}
            )
        
        # Check armed status
        if not self.is_armed():
            return GateResult(
                approved=False,
                command=None,
                reason=Reason.DISARMED.value,
                details={'armed': False}
            )
        
        # Dwell gate: same state must persist for dwell_ms
        if self.candidate_state != detected_state:
            self.candidate_state = detected_state
            self.candidate_since = now
            self.pending_command = mapped_command
            return GateResult(
                approved=False,
                command=None,
                reason=Reason.DWELLING.value,
                details={'dwell_started': True, 'state': detected_state}
            )
        
        # Check if dwell satisfied
        if now - self.candidate_since < self.dwell_ms:
            return GateResult(
                approved=False,
                command=None,
                reason=Reason.DWELLING.value,
                details={'dwell_remaining_ms': self.dwell_ms - (now - self.candidate_since)}
            )
        
        # High-risk tier check
        if risk_tier == "HIGH" and not self.pending_confirm:
            self.pending_confirm = True
            return GateResult(
                approved=False,
                command=mapped_command,
                reason=Reason.BLOCKED_RISK.value,
                details={'requires_secondary_confirm': True, 'risk_tier': risk_tier}
            )
        
        # APPROVED
        self.last_fire_time = now
        self.disarm_system()
        
        return GateResult(
            approved=True,
            command=mapped_command,
            reason=Reason.FIRED.value,
            details={
                'confidence': confidence,
                'dwell_ms': self.dwell_ms,
                'risk_tier': risk_tier
            }
        )
    
    def confirm_pending(self) -> GateResult:
        """Confirm a pending high-risk command"""
        if not self.pending_command:
            return GateResult(
                approved=False,
                command=None,
                reason="no_pending_command",
                details={}
            )
        
        self.last_fire_time = time.time() * 1000
        command = self.pending_command
        self.disarm_system()
        
        return GateResult(
            approved=True,
            command=command,
            reason=Reason.FIRED.value,
            details={'secondary_confirm': True}
        )
    
    def cancel_pending(self):
        """Cancel pending command"""
        self.pending_command = None
        self.pending_confirm = False
        self.candidate_state = None
