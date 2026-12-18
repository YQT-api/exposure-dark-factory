FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080 \
    STATE_PATH=/var/lib/exposure/state.json

RUN useradd --create-home --uid 10001 exposure \
    && mkdir -p /var/lib/exposure \
    && chown -R exposure:exposure /var/lib/exposure

WORKDIR /srv/exposure
COPY --chown=exposure:exposure exposure_service ./exposure_service

USER exposure
EXPOSE 8080
VOLUME ["/var/lib/exposure"]
CMD ["python3", "-m", "exposure_service"]
