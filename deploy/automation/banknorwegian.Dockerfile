# Digest matches the tracked python slim base used by ttlock-webhook; no PyPI
# dependencies are installed, so the runtime is stdlib-only by construction.
FROM python:3.15.3-slim-bookworm@sha256:703fe652e2a2e47adbeaad9e7513221004a80f013c7c2e01a5ddccf2854c43cc

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN groupadd --system --gid 1000 app \
    && useradd --system --uid 1000 --gid app --home-dir /nonexistent --shell /usr/sbin/nologin app

WORKDIR /app
COPY banknorwegian-mcp/server.py ./server.py
RUN python -m py_compile server.py && rm -rf __pycache__

USER 1000:1000
EXPOSE 8090
CMD ["python", "server.py"]
