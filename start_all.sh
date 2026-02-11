#!/bin/bash
set -e
cd ~/.openclaw/workspace/auren

# Kill old processes
pkill -f ved_server 2>/dev/null || true
pkill -f auren_server 2>/dev/null || true

echo "Starting VED Backend..."
source venv/bin/activate
python ved/backend/ved_server_simple.py &
VED_PID=$!
echo "VED PID: $VED_PID"
sleep 3

echo "Checking VED health..."
curl -s http://localhost:8000/api/v1/health || echo "VED not responding"

echo "Starting AUREN Core..."
python -m auren.core.auren_server &
AUREN_PID=$!
echo "AUREN PID: $AUREN_PID"
sleep 2

echo ""
echo "Services started!"
echo "VED:     http://localhost:8000"
echo "AUREN:   http://localhost:8001"
echo ""
echo "Run these manually for frontend/world:"
echo "  cd ved/frontend && npm install && npm run dev  # Port 5173"
echo "  cd world && npm install && npm run dev        # Port 3000"
echo ""
read -p "Press Enter to stop services..."
kill $VED_PID $AUREN_PID 2>/dev/null || true
