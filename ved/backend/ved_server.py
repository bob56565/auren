#!/usr/bin/env python3
"""
VED Server - Visual EEG Display Backend
AUREN Project - BrainFlow Synthetic Board WebSocket Streaming Server

Features:
- WebSocket streaming at /ws/eeg
- REST endpoints: /health, /start, /stop
- Bandpower computation (delta/theta/alpha/beta/gamma)
- Derived features (alpha/beta ratio, theta/beta ratio, signal quality)
- Scenario controller (focus/relax/fatigue/artifacts injection)

Usage: python ved_server.py
"""

import asyncio
import json
import time
import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass, asdict
from enum import Enum
from typing import Optional, Dict, Any, List
from datetime import datetime

import numpy as np
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from brainflow.board_shim import BoardShim, BrainFlowInputParams, BoardIds
from brainflow.data_filter import DataFilter, DetrendOperations, WindowOperations

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("ved-server")


class ScenarioState(Enum):
    """Scenario states that can be injected into the EEG stream."""
    NORMAL = "normal"
    FOCUS = "focus"
    RELAX = "relax"
    FATIGUE = "fatigue"
    ARTIFACTS = "artifacts"


@dataclass
class BandpowerFeatures:
    """Bandpower features for EEG analysis."""
    delta: float  # 0.5-4 Hz
    theta: float  # 4-8 Hz
    alpha: float  # 8-13 Hz
    beta: float   # 13-30 Hz
    gamma: float  # 30-100 Hz


@dataclass
class DerivedFeatures:
    """Derived EEG features."""
    alpha_beta_ratio: float
    theta_beta_ratio: float
    signal_quality: float  # 0-100 scale
    focus_index: float     # (beta / theta)
    relaxation_index: float # alpha dominance


@dataclass
class EEGPacket:
    """Complete EEG data packet for WebSocket transmission."""
    timestamp: float
    eeg_snapshot: List[float]
    bandpower: Dict[str, float]
    derived: Dict[str, float]
    scenario: str
    channel_count: int
    sampling_rate: int


class BandpowerCalculator:
    """Computes bandpower features from EEG data."""
    
    # Band definitions (Hz)
    BANDS = {
        'delta': (0.5, 4.0),
        'theta': (4.0, 8.0),
        'alpha': (8.0, 13.0),
        'beta': (13.0, 30.0),
        'gamma': (30.0, 100.0)
    }
    
    def __init__(self, sampling_rate: int, nfft: int = 256):
        self.sampling_rate = sampling_rate
        self.nfft = nfft
        
    def compute(self, data: np.ndarray) -> BandpowerFeatures:
        """Compute bandpower for a single channel of EEG data."""
        if len(data) < self.nfft:
            # Pad data if needed
            data = np.pad(data, (0, self.nfft - len(data)), mode='constant')
        
        # Detrend data
        DataFilter.detrend(data, DetrendOperations.LINEAR.value)
        
        # Compute PSD using Welch's method
        psd = DataFilter.calc_fft(data, self.nfft, WindowOperations.HANNING.value)
        freqs = np.fft.rfftfreq(self.nfft, 1.0 / self.sampling_rate)
        
        # Calculate band powers
        powers = {}
        for band, (low, high) in self.BANDS.items():
            # Find frequency indices
            idx_low = np.argmax(freqs >= low)
            idx_high = np.argmax(freqs >= high)
            if idx_high == 0:
                idx_high = len(freqs) - 1
            
            # Average power in band
            band_power = np.mean(psd[idx_low:idx_high]) if idx_high > idx_low else 0.0
            powers[band] = float(band_power)
        
        return BandpowerFeatures(**powers)


class DerivedFeaturesCalculator:
    """Calculates derived EEG features from bandpower data."""
    
    def compute(self, bp: BandpowerFeatures) -> DerivedFeatures:
        """Compute derived features from bandpower."""
        # Ratios
        alpha_beta_ratio = bp.alpha / bp.beta if bp.beta > 0 else 0.0
        theta_beta_ratio = bp.theta / bp.beta if bp.beta > 0 else 0.0
        
        # Signal quality: higher alpha/beta ratio indicates cleaner signal
        # Scale to 0-100 range based on total power
        total_power = bp.delta + bp.theta + bp.alpha + bp.beta + bp.gamma
        signal_quality = min(100.0, (bp.alpha / total_power * 500) if total_power > 0 else 0.0)
        
        # Focus index: beta/theta ratio
        focus_index = bp.beta / bp.theta if bp.theta > 0 else 0.0
        
        # Relaxation index: alpha relative prominence
        relaxation_index = bp.alpha / (bp.theta + bp.beta + 0.001)
        
        return DerivedFeatures(
            alpha_beta_ratio=alpha_beta_ratio,
            theta_beta_ratio=theta_beta_ratio,
            signal_quality=signal_quality,
            focus_index=focus_index,
            relaxation_index=relaxation_index
        )


class ScenarioController:
    """Controls scenario injection into EEG data."""
    
    def __init__(self):
        self.current_state = ScenarioState.NORMAL
        self.intensity = 0.5  # 0.0 to 1.0
        
    def set_scenario(self, state: ScenarioState, intensity: float = 0.5):
        """Set current scenario state."""
        self.current_state = state
        self.intensity = max(0.0, min(1.0, intensity))
        logger.info(f"Scenario set to {state.value} with intensity {intensity}")
        
    def apply_modulation(self, data: np.ndarray, bp: BandpowerFeatures) -> np.ndarray:
        """Apply scenario-based modulation to EEG data."""
        modified = data.copy()
        
        if self.current_state == ScenarioState.NORMAL:
            return modified
            
        noise_amplitude = self.intensity * 10  # Scale noise by intensity
        
        if self.current_state == ScenarioState.FOCUS:
            # Enhance beta activity (simulated by adding high-frequency component)
            t = np.arange(len(data)) / 256.0  # Assuming 256 Hz
            beta_enhancement = noise_amplitude * 0.5 * np.sin(2 * np.pi * 20 * t)
            modified += beta_enhancement
            
        elif self.current_state == ScenarioState.RELAX:
            # Enhance alpha band (10 Hz component)
            t = np.arange(len(data)) / 256.0
            alpha_enhancement = noise_amplitude * 0.8 * np.sin(2 * np.pi * 10 * t)
            modified += alpha_enhancement
            
        elif self.current_state == ScenarioState.FATIGUE:
            # Increase delta/theta (slow wave enhancement)
            t = np.arange(len(data)) / 256.0
            theta_enhancement = noise_amplitude * np.sin(2 * np.pi * 6 * t)
            delta_enhancement = noise_amplitude * 0.7 * np.sin(2 * np.pi * 2 * t)
            modified += theta_enhancement + delta_enhancement
            
        elif self.current_state == ScenarioState.ARTIFACTS:
            # Add random noise and spikes to simulate artifacts
            artifacts = noise_amplitude * 2 * np.random.randn(len(data))
            # Add occasional spike
            if np.random.random() < 0.1:
                spike_idx = np.random.randint(0, len(data))
                spike_width = 5
                if spike_idx + spike_width < len(data):
                    artifacts[spike_idx:spike_idx+spike_width] += noise_amplitude * 20
            modified += artifacts
            
        return modified


class EEGStreamer:
    """Manages BrainFlow board connection and data streaming."""
    
    def __init__(self):
        self.board: Optional[BoardShim] = None
        self.board_id = BoardIds.SYNTHETIC_BOARD.value
        self.sampling_rate: int = 256
        self.eeg_channels: List[int] = []
        self.is_streaming = False
        self.current_scenario = ScenarioState.NORMAL
        
        # Feature calculators
        self.bp_calc: Optional[BandpowerCalculator] = None
        self.derived_calc = DerivedFeaturesCalculator()
        self.scenario_controller = ScenarioController()
        
        # Active WebSocket connections
        self.connections: List[WebSocket] = []
        
    async def initialize(self) -> bool:
        """Initialize BrainFlow board connection."""
        try:
            BoardShim.enable_dev_board_logger()
            
            params = BrainFlowInputParams()
            self.board = BoardShim(self.board_id, params)
            self.board.prepare_session()
            
            # Get board info
            self.eeg_channels = self.board.get_eeg_channels(self.board_id)
            self.sampling_rate = self.board.get_sampling_rate(self.board_id)
            
            self.bp_calc = BandpowerCalculator(self.sampling_rate)
            
            logger.info(f"Board initialized: {self.board_id}")
            logger.info(f"EEG channels: {self.eeg_channels}")
            logger.info(f"Sampling rate: {self.sampling_rate} Hz")
            return True
            
        except Exception as e:
            logger.error(f"Failed to initialize board: {e}")
            return False
            
    def start_stream(self) -> bool:
        """Start data streaming."""
        try:
            if not self.board:
                logger.error("Board not initialized")
                return False
                
            self.board.start_stream()
            self.is_streaming = True
            logger.info("Streaming started")
            return True
            
        except Exception as e:
            logger.error(f"Failed to start stream: {e}")
            return False
            
    def stop_stream(self) -> bool:
        """Stop data streaming."""
        try:
            if self.board:
                self.board.stop_stream()
            self.is_streaming = False
            logger.info("Streaming stopped")
            return True
            
        except Exception as e:
            logger.error(f"Error stopping stream: {e}")
            return False
            
    def release(self):
        """Release board resources."""
        try:
            if self.board:
                self.board.release_session()
                self.board = None
            logger.info("Board released")
        except Exception as e:
            logger.error(f"Error releasing board: {e}")
            
    def set_scenario(self, state: str, intensity: float = 0.5) -> bool:
        """Set current scenario state."""
        try:
            scenario = ScenarioState(state)
            self.scenario_controller.set_scenario(scenario, intensity)
            self.current_scenario = scenario
            return True
        except ValueError:
            logger.error(f"Invalid scenario: {state}")
            return False
            
    async def register_connection(self, websocket: WebSocket):
        """Register a new WebSocket connection."""
        await websocket.accept()
        self.connections.append(websocket)
        logger.info(f"Client connected. Total: {len(self.connections)}")
        
    async def unregister_connection(self, websocket: WebSocket):
        """Unregister a WebSocket connection."""
        if websocket in self.connections:
            self.connections.remove(websocket)
        logger.info(f"Client disconnected. Total: {len(self.connections)}")
        
    async def broadcast_packet(self, packet: EEGPacket):
        """Broadcast packet to all connected clients."""
        if not self.connections:
            return
            
        message = json.dumps({
            'timestamp': packet.timestamp,
            'eeg_snapshot': packet.eeg_snapshot,
            'bandpower': packet.bandpower,
            'derived': packet.derived,
            'scenario': packet.scenario,
            'channel_count': packet.channel_count,
            'sampling_rate': packet.sampling_rate
        })
        
        # Send to all connections
        disconnected = []
        for ws in self.connections:
            try:
                await ws.send_text(message)
            except Exception:
                disconnected.append(ws)
                
        # Clean up disconnected clients
        for ws in disconnected:
            await self.unregister_connection(ws)
            
    async def streaming_loop(self):
        """Main streaming loop - processes and broadcasts EEG data."""
        batch_size = int(self.sampling_rate * 0.25)  # 250ms of data
        
        while self.is_streaming:
            try:
                if self.board and self.board.get_board_data_count() >= batch_size:
                    # Get latest data batch
                    data = self.board.get_current_board_data(batch_size)
                    
                    if data.shape[1] >= batch_size:
                        # Process each EEG channel
                        all_channel_snapshots = []
                        
                        for ch_idx in self.eeg_channels[:8]:  # Limit to 8 channels
                            channel_data = data[ch_idx, :].astype(np.float64)
                            
                            # Apply scenario modulation
                            original_bp = self.bp_calc.compute(channel_data)
                            modified_data = self.scenario_controller.apply_modulation(
                                channel_data, original_bp
                            )
                            
                            # Compute features on modified data
                            bp = self.bp_calc.compute(modified_data)
                            derived = self.derived_calc.compute(bp)
                            
                            # Store snapshot (last 10 samples)
                            snapshot = modified_data[-10:].tolist()
                            all_channel_snapshots.append(snapshot)
                        
                        # Use first channel for bandpower/derived (representative)
                        first_channel = data[self.eeg_channels[0], :].astype(np.float64)
                        modified = self.scenario_controller.apply_modulation(
                            first_channel, BandpowerFeatures(0, 0, 0, 0, 0)
                        )
                        bp = self.bp_calc.compute(modified)
                        derived = self.derived_calc.compute(bp)
                        
                        # Create packet
                        packet = EEGPacket(
                            timestamp=time.time(),
                            eeg_snapshot=all_channel_snapshots[0] if all_channel_snapshots else [],
                            bandpower=asdict(bp),
                            derived=asdict(derived),
                            scenario=self.current_scenario.value,
                            channel_count=len(self.eeg_channels),
                            sampling_rate=self.sampling_rate
                        )
                        
                        # Broadcast
                        await self.broadcast_packet(packet)
                        
                await asyncio.sleep(0.01)  # 10ms polling interval
                
            except Exception as e:
                logger.error(f"Streaming error: {e}")
                await asyncio.sleep(0.1)


# Global streamer instance
streamer = EEGStreamer()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifespan."""
    # Startup
    logger.info("VED Server starting up...")
    success = await streamer.initialize()
    if not success:
        logger.error("Failed to initialize board, using offline mode")
    yield
    # Shutdown
    logger.info("VED Server shutting down...")
    streamer.stop_stream()
    streamer.release()


# Create FastAPI app
app = FastAPI(
    title="VED Server",
    description="Visual EEG Display - BrainFlow WebSocket Streaming Server",
    version="1.0.0",
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "streaming": streamer.is_streaming,
        "connected_clients": len(streamer.connections),
        "board_ready": streamer.board is not None,
        "scenario": streamer.current_scenario.value
    }


@app.post("/start")
async def start_stream():
    """Start EEG streaming."""
    if streamer.is_streaming:
        return {"status": "already_streaming"}
        
    success = streamer.start_stream()
    if success:
        # Start streaming loop in background
        asyncio.create_task(streamer.streaming_loop())
        return {"status": "started"}
    else:
        return {"status": "error", "message": "Failed to start streaming"}


@app.post("/stop")
async def stop_stream():
    """Stop EEG streaming."""
    success = streamer.stop_stream()
    return {"status": "stopped" if success else "error"}


@app.get("/scenarios")
async def list_scenarios():
    """List available scenarios."""
    return {
        "scenarios": [s.value for s in ScenarioState],
        "current": streamer.current_scenario.value,
        "intensity": streamer.scenario_controller.intensity
    }


@app.post("/scenario/{scenario}")
async def set_scenario(scenario: str, intensity: float = 0.5):
    """Set active scenario with optional intensity (0.0-1.0)."""
    success = streamer.set_scenario(scenario, intensity)
    if success:
        return {
            "status": "scenario_set",
            "scenario": scenario,
            "intensity": intensity
        }
    else:
        return {
            "status": "error",
            "message": f"Invalid scenario. Valid options: {[s.value for s in ScenarioState]}"
        }


@app.websocket("/ws/eeg")
async def websocket_eeg(websocket: WebSocket):
    """WebSocket endpoint for real-time EEG streaming."""
    await streamer.register_connection(websocket)
    try:
        while True:
            # Keep connection alive and handle client messages
            try:
                message = await asyncio.wait_for(
                    websocket.receive_text(),
                    timeout=30.0
                )
                # Parse client commands
                try:
                    data = json.loads(message)
                    if 'scenario' in data:
                        streamer.set_scenario(
                            data['scenario'],
                            data.get('intensity', 0.5)
                        )
                except json.JSONDecodeError:
                    pass
                    
            except asyncio.TimeoutError:
                # Send ping to keep alive
                await websocket.send_json({"type": "ping", "timestamp": time.time()})
                
    except WebSocketDisconnect:
        logger.info("WebSocket disconnected")
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
    finally:
        await streamer.unregister_connection(websocket)


# HTML test page
TEST_PAGE = """
<!DOCTYPE html>
<html>
<head>
    <title>VED Server Test</title>
    <style>
        body { font-family: sans-serif; max-width: 1200px; margin: 0 auto; padding: 20px; }
        .metric { display: inline-block; margin: 10px; padding: 10px; background: #f0f0f0; border-radius: 5px; }
        .band { color: #333; }
        .derived { color: #666; }
        button { margin: 5px; padding: 10px 20px; cursor: pointer; }
        .scenario-active { background: #4CAF50; color: white; }
        #status { padding: 10px; background: #e0e0e0; margin: 10px 0; }
        .chart { height: 100px; background: #f5f5f5; margin: 5px 0; }
    </style>
</head>
<body>
    <h1>VED Server - EEG Stream Viewer</h1>
    
    <div id="status">Connecting...</div>
    
    <div>
        <h3>Controls</h3>
        <button onclick="startStream()">Start Stream</button>
        <button onclick="stopStream()">Stop Stream</button>
        <button onclick="checkHealth()">Health Check</button>
    </div>
    
    <div>
        <h3>Scenarios</h3>
        <button onclick="setScenario('normal')">Normal</button>
        <button onclick="setScenario('focus')">Focus</button>
        <button onclick="setScenario('relax')">Relax</button>
        <button onclick="setScenario('fatigue')">Fatigue</button>
        <button onclick="setScenario('artifacts')">Artifacts</button>
    </div>
    
    <div>
        <h3>Bandpower</h3>
        <div id="bandpower"></div>
    </div>
    
    <div>
        <h3>Derived Features</h3>
        <div id="derived"></div>
    </div>
    
    <div>
        <h3>EEG Snapshot (10 samples)</h3>
        <div id="snapshot"></div>
    </div>
    
    <div>
        <h3>Raw Logs</h3>
        <pre id="logs"></pre>
    </div>
    
    <script>
        let ws = null;
        const wsUrl = `ws://${window.location.host}/ws/eeg`;
        
        function log(msg) {
            document.getElementById('logs').textContent += msg + '\\n';
        }
        
        function connect() {
            ws = new WebSocket(wsUrl);
            
            ws.onopen = () => {
                document.getElementById('status').textContent = 'Connected';
                log('WebSocket connected');
            };
            
            ws.onmessage = (event) => {
                const data = JSON.parse(event.data);
                if (data.type === 'ping') return;
                
                updateDisplay(data);
            };
            
            ws.onclose = () => {
                document.getElementById('status').textContent = 'Disconnected';
                log('WebSocket disconnected');
            };
            
            ws.onerror = (err) => {
                log('WebSocket error: ' + err.message);
            };
        }
        
        function updateDisplay(data) {
            // Update bandpower
            const bp = data.bandpower;
            let bpHtml = '';
            for (const [band, val] of Object.entries(bp)) {
                bpHtml += `<div class="metric band">${band}: ${val.toFixed(2)}</div>`;
            }
            document.getElementById('bandpower').innerHTML = bpHtml;
            
            // Update derived
            const der = data.derived;
            let derHtml = '';
            for (const [feat, val] of Object.entries(der)) {
                derHtml += `<div class="metric derived">${feat}: ${val.toFixed(3)}</div>`;
            }
            document.getElementById('derived').innerHTML = derHtml;
            
            // Update snapshot
            const snap = data.eeg_snapshot.map(v => v.toFixed(2)).join(', ');
            document.getElementById('snapshot').textContent = snap;
            
            // Log occasionally
            if (Math.random() < 0.1) {
                log(`[${data.scenario}] α/β: ${der.alpha_beta_ratio.toFixed(2)}, quality: ${der.signal_quality.toFixed(1)}`);
            }
        }
        
        async function startStream() {
            const res = await fetch('/start', { method: 'POST' });
            const data = await res.json();
            log('Start: ' + JSON.stringify(data));
        }
        
        async function stopStream() {
            const res = await fetch('/stop', { method: 'POST' });
            const data = await res.json();
            log('Stop: ' + JSON.stringify(data));
        }
        
        async function checkHealth() {
            const res = await fetch('/health');
            const data = await res.json();
            log('Health: ' + JSON.stringify(data));
        }
        
        async function setScenario(scenario) {
            const res = await fetch(`/scenario/${scenario}?intensity=0.6`, { method: 'POST' });
            const data = await res.json();
            log('Scenario: ' + JSON.stringify(data));
            
            // Update button styles
            document.querySelectorAll('button').forEach(btn => {
                btn.classList.remove('scenario-active');
            });
            event.target.classList.add('scenario-active');
        }
        
        connect();
    </script>
</body>
</html>
"""


@app.get("/")
async def root():
    """Root endpoint serves test page."""
    from fastapi.responses import HTMLResponse
    return HTMLResponse(content=TEST_PAGE)


if __name__ == "__main__":
    import uvicorn
    
    logger.info("=" * 50)
    logger.info("VED Server Starting")
    logger.info("Endpoints:")
    logger.info("  GET  /health   - Health check")
    logger.info("  POST /start    - Start streaming")
    logger.info("  POST /stop     - Stop streaming")
    logger.info("  WS   /ws/eeg   - WebSocket stream")
    logger.info("  GET  /         - Test page")
    logger.info("=" * 50)
    
    uvicorn.run(app, host="0.0.0.0", port=8000)
