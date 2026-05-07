#!/bin/bash

# Start Production Environment with PM2
# Frontend: Port 3001
# Backend: Port 8801

echo "Starting Production Environment with PM2..."

# Check if PM2 is installed
if ! command -v pm2 &> /dev/null; then
    echo "PM2 is not installed. Installing PM2..."
    npm install -g pm2
fi

# Stop any existing PM2 processes
pm2 delete frontend-prod backend-prod 2>/dev/null || true

# Copy production environment files
cp backend/.env.prod backend/.env

# Start services using PM2
pm2 start ecosystem.config.js

# Save PM2 process list
pm2 save

echo ""
echo "Production environment started successfully!"
echo "Frontend: http://localhost:3001"
echo "Backend: http://localhost:8801"
echo "Backend API Docs: http://localhost:8801/docs"
echo ""
echo "PM2 Commands:"
echo "  pm2 list          - Show all processes"
echo "  pm2 logs          - Show logs for all processes"
echo "  pm2 logs frontend-prod - Show frontend logs"
echo "  pm2 logs backend-prod  - Show backend logs"
echo "  pm2 restart all   - Restart all processes"
echo "  pm2 stop all      - Stop all processes"
echo ""
echo "To stop: ./stop-prod.sh"
