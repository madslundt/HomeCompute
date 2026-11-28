FROM node:24.22.3-bookworm-slim@sha256:873f586f3794f52281bd039bf02c048a0be08fde619338f9941bad1eb6b34530
# Frozen Debian archive; npm artifacts have integrity hashes in package-lock.
RUN rm -f /etc/apt/sources.list.d/debian.sources && \
    printf 'deb [check-valid-until=no] http://snapshot.debian.org/archive/debian/20260317T000000Z bookworm main\n' > /etc/apt/sources.list && \
    apt-get update && apt-get install -y --no-install-recommends git python3 ca-certificates squid && \
    rm -rf /var/lib/apt/lists/*
WORKDIR /opt/worker
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts && ln -s /opt/worker/node_modules/.bin/codex /usr/local/bin/codex && codex --version
COPY *.py ./
# Build contexts can originate from private operator files (mode0600).
# Runtime broker/proxy users must be able to read the public implementation.
RUN chmod 0444 /opt/worker/*.py
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 1000:1000
CMD ["python3", "/opt/worker/worker.py"]
