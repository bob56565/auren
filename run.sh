#!/bin/bash
cd ~/.openclaw/workspace/auren
source venv/bin/activate

# Kill any existing
pkill -f ved_server 2>/dev/null
pkill -f auren_server 2>/dev/null
sleep 1

# Start VED
echo "Starting VED on 8000..."
python ved/backend/ved_server_simple.py &
VED_PID=$!
sleep 2

# Start AUREN
echo "Starting AUREN on 8001..."
python -m auren.core.auren_server &
AUREN_PID=$!
sleep 2

echo ""
echo "Started processes:"
echo "VED PID: $VED_PID"
echo "AUREN PID: $AUREN_PID"
echo ""
echo "Test with:"
echo "curl http://localhost:8000/api/v1/health"
echo "curl http://localhost:8001/api/v1/health"
