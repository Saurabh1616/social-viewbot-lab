FROM node:22-slim AS dashboard
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Keep in step with the playwright version in requirements.txt.
FROM mcr.microsoft.com/playwright/python:v1.63.0-noble
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY automation/ automation/
COPY backend/ backend/
COPY detection/ detection/
COPY test_environment/ test_environment/
COPY --from=dashboard /build/dist frontend/dist
EXPOSE 8000
# All interfaces inside the container; publish on 127.0.0.1 (see docs/deployment.md).
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
