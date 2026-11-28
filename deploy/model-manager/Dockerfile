FROM node:22.23.5-bookworm-slim@sha256:be979e5523c76fa4d5ca4ebd3099078f220aa47ec39c48ad5b5df9314debd6eb AS frontend-build
WORKDIR /src
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY index.html tsconfig.json vite.config.ts ./
COPY src ./src
RUN npm run build

FROM python:3.12.16-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MODEL_MANAGER_CATALOG=/app/config/model-catalog.json \
    MODEL_MANAGER_USERNAME_FILE=/run/model-manager/username \
    MODEL_MANAGER_PASSWORD_FILE=/run/model-manager/password \
    MODEL_MANAGER_SSH_KEY=/run/model-manager/spark_key \
    MODEL_MANAGER_KNOWN_HOSTS=/run/model-manager/known_hosts
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates openssh-client gosu \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 manager \
    && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin manager
WORKDIR /app
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --requirement requirements.txt
COPY backend/app.py ./app.py
COPY docker-entrypoint.sh ./docker-entrypoint.sh
COPY --from=frontend-build /src/dist ./dist
RUN chmod 0555 /app/docker-entrypoint.sh
EXPOSE 8080
ENTRYPOINT ["/app/docker-entrypoint.sh"]
