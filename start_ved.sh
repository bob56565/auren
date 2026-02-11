#!/bin/bash
cd ~/.openclaw/workspace/auren
source venv/bin/activate
cd ved/backend
exec python ved_server.py
