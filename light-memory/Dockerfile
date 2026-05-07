FROM 958358486685.dkr.ecr.us-east-2.amazonaws.com/light-ai-mem0-base:dev
ENV APP_PATH=/app

COPY . ${APP_PATH}/

WORKDIR ${APP_PATH}

RUN echo "=== DEBUG AFTER COPY ===" && \
    ls -al /app || true && \
    ls -al /app/services/light-mem0 || true


COPY pyproject.toml poetry.lock* ./

RUN poetry install --no-root

COPY . .