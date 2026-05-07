#!/bin/bash

# Start Development Environment
# Frontend: Port 3000
# Backend: Port 8800

echo "Starting Development Environment..."

# Navigate to backend directory and start backend
cd backend
echo "Starting backend on port 8800..."
cp .env.dev .env
/data/wangjiahao/miniconda3/envs/jsonl_parse_env/bin/python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8800 --reload &
BACKEND_PID=$!
echo "Backend started with PID: $BACKEND_PID"

# Navigate to frontend directory and start frontend
cd ../frontend
echo "Starting frontend on port 3000..."
npm run dev &
FRONTEND_PID=$!
echo "Frontend started with PID: $FRONTEND_PID"

# Save PIDs to file for easy stopping
cd ..
echo $BACKEND_PID > .dev-backend.pid
echo $FRONTEND_PID > .dev-frontend.pid

echo ""
echo "Development environment started successfully!"
echo "Frontend: http://localhost:3000"
echo "Backend: http://localhost:8800"
echo "Backend API Docs: http://localhost:8800/docs"
echo ""
echo "To stop: ./stop-dev.sh"
