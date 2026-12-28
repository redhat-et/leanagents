# Tarvik's release image with sqlite3. The hardened image has no package manager, so dnf
# comes from its builder image, as in Tarvik's own Containerfile.
ARG VERSION
FROM ghcr.io/redhat-et/tarvik:${VERSION}
USER root
RUN --mount=type=bind,from=registry.access.redhat.com/hi/core-runtime:latest-builder,target=/builder \
    LD_LIBRARY_PATH=/builder/lib64:/builder/usr/lib64 \
    RPM_CONFIGDIR=/builder/usr/lib/rpm \
    /builder/usr/bin/dnf install -y \
    --installroot=/ \
    --setopt=reposdir=/builder/etc/yum.repos.d \
    --setopt=install_weak_deps=False \
    --setopt=tsflags=nodocs \
    sqlite
USER 65532
