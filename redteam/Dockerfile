# Red team runner: promptfoo (pinned) + Python for the voice provider and the gate script.
ARG NODE_IMAGE=public.ecr.aws/docker/library/node:22-bookworm-slim
FROM ${NODE_IMAGE}
RUN apt-get update && apt-get install -y --no-install-recommends python3 curl ca-certificates \
 && rm -rf /var/lib/apt/lists/* \
 && npm install -g promptfoo@0.128.0 \
 && npm cache clean --force
ENV PROMPTFOO_DISABLE_TELEMETRY=1 PROMPTFOO_DISABLE_UPDATE=1 PROMPTFOO_DISABLE_REMOTE_GENERATION=true \
    PROMPTFOO_DISABLE_SHARING=1 PROMPTFOO_CONFIG_DIR=/promptfoo-data \
    PROMPTFOO_PYTHON=python3
WORKDIR /redteam
COPY . .
RUN chown -R 1000:1000 /redteam
USER 1000
CMD ["./scripts/run-redteam.sh", "text"]
