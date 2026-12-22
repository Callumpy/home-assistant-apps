ARG BUILD_FROM=alpine:3.25.1
# hadolint ignore=DL3006
FROM ${BUILD_FROM}

RUN \
    apk add --no-cache \
        python3=3.14.11-r0 \
        smartmontools=7.5-r0

COPY rootfs /

EXPOSE 9634

# The first read finishes before the page is served.
HEALTHCHECK --start-period=2m \
    CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1:9634/metrics"]

CMD ["python3", "-u", "/usr/local/bin/disk-health.py"]

ARG BUILD_ARCH
ARG BUILD_DATE
ARG BUILD_DESCRIPTION
ARG BUILD_NAME
ARG BUILD_REF
ARG BUILD_REPOSITORY
ARG BUILD_VERSION

LABEL \
    io.hass.name="${BUILD_NAME}" \
    io.hass.description="${BUILD_DESCRIPTION}" \
    io.hass.arch="${BUILD_ARCH}" \
    io.hass.type="addon" \
    io.hass.version=${BUILD_VERSION} \
    maintainer="Callumpy" \
    org.opencontainers.image.title="${BUILD_NAME}" \
    org.opencontainers.image.description="${BUILD_DESCRIPTION}" \
    org.opencontainers.image.licenses="MIT" \
    org.opencontainers.image.source="https://github.com/${BUILD_REPOSITORY}" \
    org.opencontainers.image.created=${BUILD_DATE} \
    org.opencontainers.image.revision=${BUILD_REF} \
    org.opencontainers.image.version=${BUILD_VERSION}
