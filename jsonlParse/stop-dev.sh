#!/bin/bash

# Stop Development Environment

echo "Stopping Development Environment..."

# Read PIDs from files
if [ -f .dev-backend.pid ]; then
    BACKEND_PID=$(cat .dev-backend.pid)
    echo "Stopping backend (PID: $BACKEND_PID)..."
    kill $BACKEND_PID 2>/dev/null || echo "Backend process not found or already stopped"
    rm .dev-backend.pid
fi

if [ -f .dev-frontend.pid ]; then
    FRONTEND_PID=$(cat .dev-frontend.pid)
    echo "Stopping frontend (PID: $FRONTEND_PID)..."
    kill $FRONTEND_PID 2>/dev/null || echo "Frontend process not found or already stopped"
    rm .dev-frontend.pid
fi

# Also try to kill by port (backup method)
echo "Cleaning up any remaining processes on ports 8800 and 3000..."
lsof -ti:8800 | xargs kill -9 2>/dev/null || true
lsof -ti:3000 | xargs kill -9 2>/dev/null || true

echo "Development environment stopped."
