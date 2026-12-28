# OpenCode's release image with sqlite3.
ARG VERSION
FROM ghcr.io/anomalyco/opencode:${VERSION}
RUN apk add --no-cache sqlite
