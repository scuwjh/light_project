# LLM Assessment System

A full-stack system for evaluating and iterating LLM judgments through human review and few-shot learning.

## Features

1. **Manual Annotation**: Human annotators review and grade ctx+response pairs
2. **Auto Evaluation Review**: Review and correct LLM judgments
3. **One-click Evaluate**: Automatically evaluate new responses using few-shot learning
4. **Mock Test Judger**: Test and compare different judger configurations

## Technology Stack

### Frontend
- Vue 3 + Element Plus + ECharts + Vite
- State management: Pinia
- HTTP client: Axios

### Backend
- FastAPI + SQLAlchemy + MySQL
- LLM integration: OpenAI-compatible API
- Template engine: Jinja2

### Deployment
- Docker + Docker Compose
- Nginx reverse proxy

## Quick Start

### Development Mode

1. **Start Backend**:
```bash
cd backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env.dev
# Edit .env.dev with your configuration
alembic upgrade head
uvicorn app.main:app --reload --port 8800
```

2. **Start Frontend**:
```bash
cd frontend
npm install
npm run dev
```

Frontend: http://localhost:3008
Backend API: http://localhost:8800
API Docs: http://localhost:8800/docs

### Production Mode (Docker)

```bash
# Create .env file
cp .env.example .env
# Edit .env with your configuration

# Start all services
docker-compose up -d

# Check logs
docker-compose logs -f

# Stop services
docker-compose down
```

Frontend: http://localhost:3008
Backend API: http://localhost:8800

## Project Structure

```
assess/
├── backend/
│   ├── app/
│   │   ├── core/          # Configuration and database
│   │   ├── models/        # SQLAlchemy models
│   │   ├── schemas/       # Pydantic schemas
│   │   ├── routers/       # API endpoints
│   │   ├── services/      # Business logic
│   │   └── utils/         # Utilities
│   ├── alembic/           # Database migrations
│   ├── requirements.txt
│   └── Dockerfile
│
└── frontend/
    ├── src/
    │   ├── views/         # Page components
    │   ├── components/    # Reusable components
    │   ├── api/           # API client services
    │   ├── store/         # Pinia stores
    │   ├── router/        # Vue Router
    │   └── utils/         # Utilities
    ├── package.json
    └── Dockerfile
```

## Database Schema

5 core tables:
- `tasks`: Evaluation task definitions
- `contexts`: Conversation contexts to evaluate
- `responses`: Model responses to evaluate
- `judgers`: LLM judger configurations (prompts + models)
- `evaluations`: Evaluation records with machine grades and human reviews

## API Endpoints

- `/api/v1/tasks` - Task CRUD
- `/api/v1/contexts` - Context CRUD
- `/api/v1/responses` - Response CRUD
- `/api/v1/judgers` - Judger CRUD
- `/api/v1/evaluations` - Evaluation CRUD
- `/api/v1/annotation` - Manual annotation endpoints
- `/api/v1/review` - Review endpoints
- `/api/v1/evaluate` - One-click evaluate endpoints
- `/api/v1/mock-test` - Mock test endpoints

## Development

See [Implementation Plan](/.claude/plans/dynamic-spinning-wren.md) for detailed development guide.

## License

MIT
