#!/usr/bin/env python3
"""
AUREN Core Server
Intent processing pipeline: EEG -> State -> Gate -> Action
"""

import asyncio
import json
import time
from typing import Dict, Optional
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
import requests

from ..interpretation.state_classifier import StateClassifier
from ..interpretation.gate_engine import GateEngine, GateState
from ..interpretation.action_router import ActionRouter

app = FastAPI(title="AUREN Core", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# System components
classifier = StateClassifier()
router = ActionRouter()
gate = GateEngine()

# Current context
class SystemState:
    def __init__(self):
        self.context = {
            'location': 'Living Room',
            'time_of_day': 'Night',
            'call_state': 'NotRinging',
            'activity': 'Unspecified',
            'target_visible': 'Unspecified'
        }
        self.current_auren_state = 'NEUTRAL'
        self.last_eeg_data = None
        self.event_log = []

    def get_context_id(self) -> str:
        """Generate context identifier from current context"""
        loc = self.context.get('location', '').replace(' ', '_').upper()
        time = self.context.get('time_of_day', '').upper()
        call = self.context.get('call_state', '').upper()
        return f"CTX_{loc}_{time}"

state = SystemState()

def log_event(event_type: str, details: Dict):
    """Add event to audit log"""
    entry = {
        'timestamp': time.time(),
        'type': event_type,
        'details': details
    }
    state.event_log.insert(0, entry)
    state.event_log = state.event_log[:100]  # Keep last 100

@app.get("/api/v1/health")
def health():
    return {
        "status": "ok",
        "auren_state": state.current_auren_state,
        "armed": gate.is_armed(),
        "armed_time_remaining": gate.get_time_remaining(),
        "context": state.context
    }

@app.get("/api/v1/context")
def get_context():
    return {
        "current": state.context,
        "context_id": state.get_context_id(),
        "available_contexts": router.get_available_contexts()
    }

@app.post("/api/v1/context")
def set_context(
    location: Optional[str] = None,
    time_of_day: Optional[str] = None,
    call_state: Optional[str] = None,
    activity: Optional[str] = None,
    target_visible: Optional[str] = None
):
    """Update context parameters"""
    if location:
        state.context['location'] = location
    if time_of_day:
        state.context['time_of_day'] = time_of_day
    if call_state:
        state.context['call_state'] = call_state
    if activity:
        state.context['activity'] = activity
    if target_visible:
        state.context['target_visible'] = target_visible
    
    return {
        "context": state.context,
        "context_id": state.get_context_id()
    }

@app.post("/api/v1/arm")
def arm_system():
    """Arm the system - open listening window"""
    success = gate.arm_system()
    log_event('SYSTEM_ARMED', {'armed': success, 'window_ms': gate.armed_window_ms})
    return {
        "armed": success,
        "window_ms": gate.armed_window_ms,
        "expires_at": time.time() + (gate.armed_window_ms / 1000)
    }

@app.post("/api/v1/disarm")
def disarm_system():
    """Disarm the system"""
    gate.disarm_system()
    log_event('SYSTEM_DISARMED', {})
    return {"armed": False}

@app.post("/api/v1/confirm")
def confirm_command():
    """Confirm pending high-risk command"""
    result = gate.confirm_pending()
    if result.approved:
        log_event('COMMAND_CONFIRMED', {
            'command': result.command,
            'details': result.details
        })
    return {
        "approved": result.approved,
        "command": result.command,
        "reason": result.reason
    }

@app.post("/api/v1/cancel")
def cancel_command():
    """Cancel pending command"""
    gate.cancel_pending()
    log_event('COMMAND_CANCELLED', {})
    return {"cancelled": True}

@app.post("/api/v1/process")
def process_intent(
    neural_key: str,
    confidence_override: Optional[float] = None
):
    """
    Process an intent through the full pipeline.
    
    In real use this would poll VED for EEG data and classify.
    For API use, we accept a neural key and simulate the classification.
    """
    # Map neural key to expected state
    key_to_state = {
        'NK1_ACTIVE_SPECIAL': 'FOCUS',
        'NK2_FLOW_SPECIAL': 'RELAX',
        'NK3_WAKE_WAITER': 'NEUTRAL'  # This arms system
    }
    
    if neural_key == 'NK3_WAKE_WAITER':
        result = arm_system()
        log_event('NEURAL_KEY_ARM', {'key': neural_key})
        return {
            "action": "ARM",
            "result": result
        }
    
    detected_state = key_to_state.get(neural_key, 'NEUTRAL')
    confidence = confidence_override or 0.85
    
    # Route to command based on context
    context_id = state.get_context_id()
    binding = router.route(detected_state, context_id, neural_key)
    
    if not binding:
        log_event('NO_BINDING', {
            'state': detected_state,
            'context': context_id,
            'key': neural_key
        })
        return {
            "command": None,
            "reason": "no_binding_for_context",
            "context": context_id,
            "state": detected_state
        }
    
    # Process through gate
    result = gate.process_state(
        detected_state=detected_state,
        confidence=confidence,
        mapped_command=binding.command_id,
        risk_tier=binding.risk_tier
    )
    
    log_event('INTENT_PROCESSED', {
        'state': detected_state,
        'confidence': confidence,
        'command': binding.command_id,
        'approved': result.approved,
        'reason': result.reason
    })
    
    return {
        "approved": result.approved,
        "command": result.command if result.approved else None,
        "pending_command": result.command if not result.approved else None,
        "reason": result.reason,
        "details": result.details,
        "target": binding.target_object_id if result.approved else None,
        "desired_state": binding.desired_state if result.approved else None
    }

@app.get("/api/v1/events")
def get_events(limit: int = 50):
    """Get event log"""
    return {
        "events": state.event_log[:limit],
        "count": len(state.event_log)
    }

@app.post("/api/v1/undo")
def undo_last_action():
    """Request undo of last action"""
    # In real implementation, would reverse last command
    log_event('UNDO_REQUESTED', {})
    return {
        "undo_supported": True,
        "message": "Undo gesture triggered"
    }

# Background polling task
async def poll_ved():
    """Background task to poll VED for EEG data"""
    while True:
        try:
            # Poll VED health/last data
            resp = requests.get('http://localhost:8000/api/v1/metrics/quality', timeout=2)
            if resp.status_code == 200:
                data = resp.json()
                # Could pull latest EEG here for real-time classification
        except Exception as e:
            pass  # VED not available
        
        await asyncio.sleep(1)

@app.on_event("startup")
async def startup():
    asyncio.create_task(poll_ved())

if __name__ == "__main__":
    print("=" * 50)
    print("AUREN Core Server")
    print("=" * 50)
    print("API: http://127.0.0.1:8001")
    print("=" * 50)
    uvicorn.run(app, host="0.0.0.0", port=8001)
