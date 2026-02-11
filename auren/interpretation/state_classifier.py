"""
AUREN State Classifier
Converts EEG bandpower features into cognitive states
"""

from typing import Dict, Tuple
import numpy as np

class StateClassifier:
    """
    Rule-based classifier for EEG states.
    Maps bandpower ratios to Focus/Relax/Fatigue/Neutral states.
    """
    
    def __init__(self):
        # Thresholds derived from typical EEG band relationships
        self.thresholds = {
            'focus': {
                'theta_beta_max': 0.6,
                'alpha_beta_max': 1.0,
                'beta_min': 0.3
            },
            'relax': {
                'alpha_beta_min': 1.3,
                'theta_beta_max': 1.0
            },
            'fatigue': {
                'theta_beta_min': 1.2,
                'alpha_beta_max': 1.2
            }
        }
        
    def classify(self, bandpower: Dict[str, float], derived: Dict[str, float]) -> Tuple[str, float]:
        """
        Classify EEG state based on bandpower ratios.
        
        Returns:
            (state_name, confidence_score)
        """
        alpha_beta_ratio = derived.get('alpha_beta_ratio', 0)
        theta_beta_ratio = derived.get('theta_beta_ratio', 0)
        signal_quality = derived.get('signal_quality', 0)
        
        # Signal quality gate - reject if signal too noisy/flat
        if signal_quality < 1e-6 or signal_quality > 100:
            return ('BAD_SIGNAL', 0.2)
        
        # Focus state: high beta relative to theta and alpha
        if (theta_beta_ratio < self.thresholds['focus']['theta_beta_max'] and 
            alpha_beta_ratio < self.thresholds['focus']['alpha_beta_max'] and
            bandpower.get('beta', 0) > bandpower.get('alpha', 0)):
            confidence = min(0.95, 0.7 + (0.3 - theta_beta_ratio) * 0.5)
            return ('FOCUS', confidence)
        
        # Relax state: high alpha relative to beta
        if (alpha_beta_ratio > self.thresholds['relax']['alpha_beta_min'] and 
            theta_beta_ratio < self.thresholds['relax']['theta_beta_max']):
            confidence = min(0.95, 0.7 + (alpha_beta_ratio - 1.3) * 0.3)
            return ('RELAX', confidence)
        
        # Fatigue state: theta dominates
        if (theta_beta_ratio > self.thresholds['fatigue']['theta_beta_min'] and 
            alpha_beta_ratio < self.thresholds['fatigue']['alpha_beta_max']):
            confidence = min(0.95, 0.7 + (theta_beta_ratio - 1.2) * 0.3)
            return ('FATIGUE', confidence)
        
        # Default neutral state
        return ('NEUTRAL', 0.55)
    
    def get_state_description(self, state: str) -> str:
        """Return human-readable description of state"""
        descriptions = {
            'FOCUS': 'High cognitive engagement / concentration',
            'RELAX': 'Relaxed state / low cognitive load',
            'FATIGUE': 'Drowsy / tired state',
            'NEUTRAL': 'Baseline / no distinct pattern',
            'BAD_SIGNAL': 'Poor signal quality - action blocked'
        }
        return descriptions.get(state, 'Unknown state')
