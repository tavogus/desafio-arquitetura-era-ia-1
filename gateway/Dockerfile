FROM ghcr.io/berriai/litellm:v1.102.1

COPY config.yaml /app/config.yaml
COPY serve.py /bootstrap/serve.py

EXPOSE 4000
ENTRYPOINT ["/app/.venv/bin/python", "/bootstrap/serve.py"]
