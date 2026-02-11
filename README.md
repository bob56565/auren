# AUREN - Neural Intent OS (MVP)

**Virtual EEG Device + Intent Engine + World Simulation**

## Architecture

- **V.E.D.** (`ved/`) - Virtual EEG Device streaming server + dashboard
- **AUREN Core** (`auren/`) - Intent classification + gating + action routing  
- **World** (`world/`) - Phaser.js house simulation
- **Shared** (`shared/`) - JSON configs (tokens, actions)

## Quick Start

```bash
cd ~/.openclaw/workspace/auren

# Option 1: Docker (recommended)
docker compose up --build

# Option 2: Manual
# Terminal 1: VED Backend
cd ved/backend
pip install -r requirements.txt
python ved_server.py

# Terminal 2: VED Dashboard  
cd ved/frontend
npm install
npm run dev

# Terminal 3: AUREN Core
cd auren
pip install -r requirements.txt
python -m core.auren_server

# Terminal 4: World Simulation
cd world
npm install
npm run dev
```

## URLs

- VED Dashboard: http://localhost:5173
- VED API: http://localhost:8000
- AUREN Core: http://localhost:8001
- World Sim: http://localhost:3000

## Features

### V.E.D. Phase (Complete)
- Real-time EEG streaming (BrainFlow Synthetic/Playback)
- WebSocket JSON protocol
- Bandpower computation (delta/theta/alpha/beta/gamma)
- Scenario injection (focus/relax/fatigue/neutral/artifact)
- React dashboard with live waveforms

### AUREN Core Phase (Complete)
- Rule-based state classifier (FOCUS/RELAX/FATIGUE/NEUTRAL)
- Gate engine (confidence threshold, dwell time, cooldown)
- Two-phase commit + secondary confirm for HIGH risk
- Context-aware action routing
- REST API for arming/processing/confirming

### World Phase (Complete)
- 4-room house simulation (Living/Kitchen/Bedroom/Garage)
- Interactive devices (lights, curtains, TV, car, phone)
- Brain HUD showing state/confidence/armed status
- Context switching buttons
- Command execution feedback

## How to Demo

1. Start all services (use Docker or manual)
2. Open http://localhost:5173 (VED Dashboard)
3. Click "Start" to begin EEG stream
4. Switch scenario to "Focus (High Beta)"
5. Open http://localhost:3000 (World Sim)
6. Click "ARM" button
7. Set context to "Living Room"
8. In VED dashboard, inject scenario "Focus"
9. World lights turn on automatically

## File Structure

```
auren/
├── docker-compose.yml
├── README.md
├── shared/
│   ├── neural_tokens.json    # EEG token taxonomy
│   └── actions.json          # Action bindings
├── ved/
│   └── backend/
│       ├── ved_server.py     # WebSocket streaming server
│       ├── requirements.txt
│       └── Dockerfile
│   └── frontend/
│       ├── src/
│       │   ├── App.tsx       # Dashboard UI
│       │   ├── main.tsx
│       │   └── index.css
│       ├── package.json
│       ├── vite.config.ts
│       └── Dockerfile
├── auren/
│   └── interpretation/
│       ├── state_classifier.py   # EEG -> State
│       ├── gate_engine.py        # Safety gating
│       └── action_router.py      # Context routing
│   └── core/
│       ├── auren_server.py       # Main API
│       └── requirements.txt
└── world/
    └── src/
        └── scenes/
            └── WorldScene.js     # Phaser simulation
```

## Project Status

**Phase 1 (VED):** Complete - Streaming + Dashboard working
**Phase 2 (AUREN Core):** Complete - Classification + Gating + Routing
**Phase 3 (World):** Complete - House sim + Device control
**Phase 4 (Integration):** Demo bindings configured

Next: Add training mode, neural canvas, dream report features.
