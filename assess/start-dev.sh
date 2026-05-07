#!/bin/bash
set -e

echo "========================================"
echo "Starting LLM Assessment System (Development Mode)"
echo "========================================"

# Check if .env.dev exists
if [ ! -f backend/.env.dev ]; then
    echo "Creating backend/.env.dev from .env.example..."
    cp backend/.env.example backend/.env.dev
    echo "⚠️  Please edit backend/.env.dev with your configuration"
fi

# Start backend
echo ""
echo "Starting backend..."
cd backend
if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
fi
source venv/bin/activate
pip install -q -r requirements.txt
echo "Backend dependencies installed"
cd ..

# Start frontend
echo ""
echo "Installing frontend dependencies..."
cd frontend
if [ ! -d "node_modules" ]; then
    npm install
fi
cd ..

echo ""
echo "========================================"
echo "Setup complete! Starting services..."
echo "========================================"
echo ""
echo "Backend will run on: http://localhost:8800"
echo "Frontend will run on: http://localhost:3008"
echo "API Docs: http://localhost:8800/docs"
echo ""
echo "Press Ctrl+C to stop both services"
echo ""

# Start backend in background
cd backend
source venv/bin/activate
uvicorn app.main:app --reload --port 8800 &
BACKEND_PID=$!
cd ..

# Start frontend
cd frontend
npm run dev &
FRONTEND_PID=$!
cd ..

# Wait for both processes
wait $BACKEND_PID $FRONTEND_PID
