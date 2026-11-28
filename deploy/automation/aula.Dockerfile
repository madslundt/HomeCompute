FROM oven/bun:1.4-debian@sha256:3dddea58e1f8f2240eca906b023fedb944f9a8352515a35309fd0c879fe00aaa AS bun
FROM node:24.22.3-bookworm-slim@sha256:873f586f3794f52281bd039bf02c048a0be08fde619338f9941bad1eb6b34530 AS build
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
# Pinned upstream base plus reviewed local patches, frozen dependencies, and digest-pinned runtimes.
RUN git init . && git remote add origin https://github.com/Casperjuel/aula-mcp.git \
    && git fetch --depth 1 origin d9a27d84933446783c89446ba3e9d799fd47ea2c \
    && git checkout --detach FETCH_HEAD && rm -rf .git
COPY aula-n8n.patch /tmp/aula-n8n.patch
COPY aula-profile-context.patch /tmp/aula-profile-context.patch
COPY aula-attachment-extract.patch /tmp/aula-attachment-extract.patch
RUN git apply --unidiff-zero --check /tmp/aula-profile-context.patch \
    && git apply --unidiff-zero /tmp/aula-profile-context.patch \
    && git apply --unidiff-zero --check /tmp/aula-n8n.patch \
    && git apply --unidiff-zero /tmp/aula-n8n.patch
RUN git apply --unidiff-zero --check /tmp/aula-attachment-extract.patch \
    && git apply --unidiff-zero /tmp/aula-attachment-extract.patch
RUN corepack enable && corepack prepare pnpm@11.1.3 --activate \
    && pnpm install --frozen-lockfile

FROM node:24.22.3-bookworm-slim@sha256:873f586f3794f52281bd039bf02c048a0be08fde619338f9941bad1eb6b34530
COPY --from=bun /usr/local/bin/bun /usr/local/bin/bun
RUN apt-get update && apt-get install -y --no-install-recommends catdoc=1:0.95-6~deb12u1 tesseract-ocr tesseract-ocr-dan \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY --from=build /app /app
USER 1000:1000
CMD ["bun", "packages/mcp-server/src/server.ts"]
