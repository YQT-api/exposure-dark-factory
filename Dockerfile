# Offline-buildable: standard library only, no package downloads at build
# or run time. The base image is the only thing pulled, and only once.
FROM python:3.12-slim

WORKDIR /srv
COPY app/ ./app/

ENV PORT=8080
EXPOSE 8080

HEALTHCHECK --interval=10s --timeout=3s --retries=3 \
  CMD python3 -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8080/healthz', timeout=2).status == 200 else 1)"

USER nobody
CMD ["python3", "app/server.py"]
