# One image with the built screens and the backend, used for the online demo.
FROM node:20-alpine AS web
WORKDIR /web
COPY frontend/package*.json frontend/.npmrc ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend/ backend/
COPY --from=web /web/dist frontend/dist
WORKDIR /app/backend
# The demo starts with made-up data. Set ADMIN_PASSWORD_HASH and SECRET_KEY in the hosting dashboard.
ENV PEEJAY_ENV=production DEMO_SEED=1 DATABASE_URL=sqlite:///./demo.db
CMD ["sh", "-c", "uvicorn server:site --host 0.0.0.0 --port ${PORT:-8000}"]
