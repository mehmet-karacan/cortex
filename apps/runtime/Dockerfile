FROM python:3.13.17-slim@sha256:d98cc29d3266e535dd9da1099688d9cb3ca4753813571e071763d17725460962
WORKDIR /opt/cortex
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY apps/runtime/requirements.txt /tmp/cortex-runtime.txt
RUN pip install --no-cache-dir -r /tmp/cortex-runtime.txt && pip check
COPY apps/runtime apps/runtime
COPY packages/contracts packages/contracts
COPY packages/knowledge packages/knowledge
COPY sozlesmeler/manifest.schema.json sozlesmeler/mcp-araclari.json sozlesmeler/knowledge.sql sozlesmeler/
USER 10001:10001
ENTRYPOINT ["python", "-m", "apps.runtime"]
