#!/usr/bin/env python3
"""V.E.D. - Virtual EEG Device (BrainFlow-free version)"""

import asyncio
import json
import time
import numpy as np
from fastapi import FastAPI, WebSocket
from fastapi.middleware.cors import CORSMiddleware
import uvicorn

app = FastAPI(title="V.E.D. - Virtual EEG Device")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Config
SAMPLE_RATE = 250
FRAME_SIZE = 25
BANDS = {"delta": (0.5, 4.0), "theta": (4.0, 8.0), "alpha": (8.0, 13.0), "beta": (13.0, 30.0), "gamma": (30.0, 100.0)}

class VEDState:
    def __init__(self):
        self.streaming = False
        self.scenario = "neutral"
        self.clients = []
        
    def set_scenario(self, mode):
        self.scenario = mode
        
    def get_multipliers(self):
        return {"neutral": {"alpha": 1.0, "beta": 1.0, "theta": 1.0, "noise": 1.0},
                "focus": {"alpha": 0.5, "beta": 2.5, "theta": 0.8, "noise": 1.0},
                "relax": {"alpha": 2.0, "beta": 0.4, "theta": 0.6, "noise": 1.0},
                "fatigue": {"alpha": 0.8, "beta": 0.3, "theta": 2.0, "noise": 1.0},
                "artifact": {"alpha": 0.1, "beta": 0.1, "theta": 0.1, "noise": 5.0}}.get(self.scenario, {})

ved = VEDState()

def generate_eeg():
    t = time.time()
    frame = np.zeros((4, FRAME_SIZE))
    m = ved.get_multipliers()
    for ch in range(4):
        for i in range(FRAME_SIZE):
            st = t + (i / SAMPLE_RATE)
            noise = np.random.normal(0, 10 * m.get("noise", 1.0))
            alpha = 20 * m.get("alpha", 1.0) * np.sin(2 * np.pi * 10 * st)
            beta = 15 * m.get("beta", 1.0) * np.sin(2 * np.pi * 20 * st)
            theta = 25 * m.get("theta", 1.0) * np.sin(2 * np.pi * 6 * st)
            if m.get("noise", 1.0) > 2.0 and np.random.random() < 0.1:
                noise += np.random.normal(0, 100)
            frame[ch, i] = alpha + beta + theta + noise
    return frame

def compute_bp(data):
    sr = SAMPLE_RATE
    bp, sq = {}, []
    for band in BANDS:
        bp[band] = []
    for row in data:
        sq.append(float(np.std(row)))
        ps = np.abs(np.fft.fft(row))[:len(row)//2]
        freqs = np.fft.fftfreq(len(row), 1/sr)[:len(row)//2]
        for band, (lo, hi) in BANDS.items():
            mask = (freqs >= lo) & (freqs <= hi)
            bp[band].append(float(np.mean(ps[mask])) if mask.any() else 0.0)
    avg_bp = {b: float(np.mean(v)) for b, v in bp.items()}
    alpha, beta = avg_bp.get("alpha", 1e-9), avg_bp.get("beta", 1e-9)
    theta = avg_bp.get("theta", 1e-9)
    return {"bandpower": avg_bp, "derived": {"alpha_beta_ratio": alpha/(beta+1e-9), "theta_beta_ratio": theta/(beta+1e-9), "signal_quality": float(np.mean(sq)), "scenario": ved.scenario}}

async def stream():
    while ved.streaming:
        data = generate_eeg()
        feats = compute_bp(data)
        payload = {"timestamp": time.time(), "eeg_snapshot": [float(data[ch, -1]) for ch in range(4)], **feats}
        bad = []
        for ws in ved.clients:
            try:
                await ws.send_json(payload)
            except:
                bad.append(ws)
        for ws in bad:
            if ws in ved.clients:
                ved.clients.remove(ws)
        await asyncio.sleep(0.1)

@app.get("/api/v1/health")
def health():
    return {"status": "ok", "streaming": ved.streaming, "clients": len(ved.clients)}

@app.post("/api/v1/start")
async def start():
    if not ved.streaming:
        ved.streaming = True
        asyncio.create_task(stream())
    return {"status": "started"}

@app.post("/api/v1/stop")
async def stop():
    ved.streaming = False
    return {"status": "stopped"}

@app.post("/api/v1/scenario/{mode}")
async def scenario(mode: str):
    ved.set_scenario(mode)
    return {"scenario": mode}

@app.websocket("/ws/eeg")
async def ws(websocket: WebSocket):
    await websocket.accept()
    ved.clients.append(websocket)
    try:
        while True:
            msg = await websocket.receive_text()
            data = json.loads(msg)
            if data.get("action") == "scenario":
                ved.set_scenario(data.get("mode", "neutral"))
    except:
        pass
    finally:
        if websocket in ved.clients:
            ved.clients.remove(websocket)

if __name__ == "__main__":
    print("V.E.D. starting on http://0.0.0.0:8000")
    uvicorn.run(app, host="0.0.0.0", port=8000)
