FROM node:24-alpine AS web
WORKDIR /web
COPY web/package*.json ./
RUN npm ci
COPY web .
RUN npm run build

FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY docchat docchat
COPY --from=web /web/out web/out
USER nobody
CMD ["uvicorn", "docchat.app:main", "--factory", "--host", "0.0.0.0", "--port", "8080"]
