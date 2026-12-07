FROM node:22-bookworm-slim AS ui
WORKDIR /ui
COPY web/package*.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir uv==0.11.26 && uv pip install --system --no-cache -r requirements.txt
RUN pip uninstall -y uv
COPY server/ ./server/
COPY --from=ui /ui/dist ./dist/
CMD ["sh", "-c", "python -m server.migrate && exec uvicorn server.app:app --host 0.0.0.0 --port 8000"]
