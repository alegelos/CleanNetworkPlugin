# Build from the repository root:
# docker build -f project_tools/Dockerfile -t cleannetwork-projects .
# Local only: docker run --rm -p 127.0.0.1:8000:8000 cleannetwork-projects
# Hosting: supply PUBLIC_BASE_URL=https://your-authorized-domain.example.
FROM python:3.14.6-slim-bookworm@sha256:4c92ffcde4dd6f1ff72a24518f49fd4990b27134987dfa31a733badde66df9f8

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HOST=0.0.0.0 \
    PORT=8000

WORKDIR /app
COPY project_tools/requirements.txt /app/project_tools/requirements.txt
RUN python -m pip install --no-cache-dir --only-binary=:all: -r project_tools/requirements.txt

# Copy only the runtime and its templates, never a checkout, caches or .env files.
COPY project_tools/server.py project_tools/planner.py project_tools/inputs.py project_tools/origins.py project_tools/render.py /app/project_tools/
COPY project_tools/templates /app/project_tools/templates

USER 65532:65532
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.environ.get('PORT', '8000') + '/healthz', timeout=2).read()"
CMD ["python", "-m", "project_tools.server"]
