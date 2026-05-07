#!/bin/bash

# Stop Production Environment (PM2)

echo "Stopping Production Environment..."

# Stop PM2 processes
pm2 stop frontend-prod backend-prod 2>/dev/null || true
pm2 delete frontend-prod backend-prod 2>/dev/null || true

# Save PM2 process list
pm2 save

echo "Production environment stopped."
echo ""
echo "To view PM2 status: pm2 list"
