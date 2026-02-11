"""
AUREN Action Router
Maps classified states and context to specific device commands
"""

from typing import Dict, Optional, List
from dataclasses import dataclass

@dataclass
class CommandBinding:
    command_id: str
    action_id: str
    target_object_id: str
    desired_state: Dict
    risk_tier: str
    requires_confirm: bool
    contexts: List[str]
    neural_key: str

class ActionRouter:
    """
    Routes intent tokens to device actions based on context.
    Implements the "Restaurant Menu" context binding from AUREN spec.
    """
    
    def __init__(self):
        self.bindings: Dict[str, CommandBinding] = {}
        self._load_default_bindings()
    
    def _load_default_bindings(self):
        """Load the 3 canonical demo bindings from the spec"""
        
        # Living Room Night: Focus + Clench = Lights On
        self.bindings['CTX_LIVING_ROOM_NIGHT'] = CommandBinding(
            command_id='CMD_LIVING_LIGHTS_ON',
            action_id='ACT_LIGHTS_ON',
            target_object_id='OBJ_LIVING_LIGHTS',
            desired_state={'power': 'on', 'brightness': 1.0, 'color_temp': 'cool'},
            risk_tier='LOW',
            requires_confirm=True,
            contexts=['CTX_LIVING_ROOM_NIGHT'],
            neural_key='NK1_ACTIVE_SPECIAL'
        )
        
        # Car Morning: Focus + Clench = Start Engine
        self.bindings['CTX_CAR_MORNING'] = CommandBinding(
            command_id='CMD_CAR_START_ENGINE',
            action_id='ACT_CAR_START',
            target_object_id='OBJ_GARAGE_CAR',
            desired_state={'engine': 'started'},
            risk_tier='HIGH',
            requires_confirm=True,
            contexts=['CTX_CAR_MORNING'],
            neural_key='NK1_ACTIVE_SPECIAL'
        )
        
        # Phone Ringing: Focus + Clench = Answer Call
        self.bindings['CTX_PHONE_RINGING'] = CommandBinding(
            command_id='CMD_PHONE_ANSWER',
            action_id='ACT_PHONE_ANSWER',
            target_object_id='OBJ_PHONE',
            desired_state={'call_state': 'in_call'},
            risk_tier='LOW',
            requires_confirm=True,
            contexts=['CTX_PHONE_RINGING'],
            neural_key='NK1_ACTIVE_SPECIAL'
        )
    
    def route(
        self,
        detected_state: str,
        context_id: str,
        neural_key_triggered: Optional[str] = None
    ) -> Optional[CommandBinding]:
        """
        Route a detected state to a command based on current context.
        
        Args:
            detected_state: The classified EEG state (FOCUS, RELAX, etc.)
            context_id: Current context (room, time, situation)
            neural_key_triggered: Which neural key was detected
        
        Returns:
            CommandBinding if match found, None otherwise
        """
        # Check exact context match
        if context_id in self.bindings:
            binding = self.bindings[context_id]
            
            # For NK1 (Focus + Clench), we need Focus state
            if binding.neural_key == 'NK1_ACTIVE_SPECIAL' and detected_state == 'FOCUS':
                return binding
            
            # For NK2 (Relax + Tilt), we need Relax state
            if binding.neural_key == 'NK2_FLOW_SPECIAL' and detected_state == 'RELAX':
                return binding
        
        return None
    
    def register_binding(self, binding: CommandBinding):
        """Register a new command binding"""
        for ctx in binding.contexts:
            self.bindings[ctx] = binding
    
    def get_available_contexts(self) -> List[str]:
        """List all registered context IDs"""
        return list(self.bindings.keys())
