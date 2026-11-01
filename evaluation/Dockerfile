# Throwaway image for the evaluation harness. The app image (backend/Dockerfile) is not touched.
# Build from the repo root:  docker build -f evaluation/Dockerfile -t fyp-eval .
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
WORKDIR /build
# the app's dependencies come from backend/pyproject.toml; the code itself is mounted at run time, so the harness
# always runs the current branch (PYTHONPATH=/work/backend:/work shadows this install)
COPY backend /build/backend
RUN pip install --no-cache-dir /build/backend "pytest>=8,<9"
COPY evaluation/requirements.txt /build/requirements.txt
RUN pip install --no-cache-dir -r /build/requirements.txt
WORKDIR /work
