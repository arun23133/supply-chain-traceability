FROM python:3.12-slim
WORKDIR /app
COPY supply_chain ./supply_chain
COPY pyproject.toml README.md ./
ENV SCT_HOST=0.0.0.0 SCT_PORT=8765 SCT_DATA=/data/traceability.json
VOLUME ["/data"]
EXPOSE 8765
# Set SCT_QR_SECRET in production; the default is for local demo only.
CMD ["python","-m","supply_chain","serve","--seed-demo"]
