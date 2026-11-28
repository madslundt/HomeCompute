FROM node:24.22.3-bookworm-slim@sha256:873f586f3794f52281bd039bf02c048a0be08fde619338f9941bad1eb6b34530 AS build
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
# Build the reviewed upstream main commit with its committed npm lockfile.
RUN git init . && git remote add origin https://github.com/olgasafonova/tilbudstrolden-mcp.git \
    && git fetch --depth 1 origin fcc9c179b755e751d09f476a8427fa3da80bc64b \
    && git checkout --detach FETCH_HEAD && rm -rf .git
COPY tilbudstrolden-security.patch /tmp/tilbudstrolden-security.patch
RUN git apply --check /tmp/tilbudstrolden-security.patch \
    && git apply /tmp/tilbudstrolden-security.patch
RUN npm ci && npm run build && npm prune --omit=dev

FROM node:24.22.3-bookworm-slim@sha256:873f586f3794f52281bd039bf02c048a0be08fde619338f9941bad1eb6b34530 AS gateway
WORKDIR /gateway
COPY tilbudstrolden-gateway/package.json tilbudstrolden-gateway/package-lock.json ./
RUN npm ci --omit=dev

FROM node:24.22.3-bookworm-slim@sha256:873f586f3794f52281bd039bf02c048a0be08fde619338f9941bad1eb6b34530
WORKDIR /app
COPY --from=build --chown=1000:1000 /app/package.json ./package.json
COPY --from=build --chown=1000:1000 /app/dist ./dist
COPY --from=build --chown=1000:1000 /app/node_modules ./node_modules
COPY --from=gateway --chown=1000:1000 /gateway/node_modules /gateway/node_modules
USER 1000:1000
EXPOSE 8000
CMD ["node", "/gateway/node_modules/supergateway/dist/index.js", "--stdio", "node /app/dist/server.js", "--outputTransport", "streamableHttp", "--port", "8000", "--host", "0.0.0.0", "--stateful", "--sessionTimeout", "60000", "--healthEndpoint", "/healthz", "--logLevel", "none"]
