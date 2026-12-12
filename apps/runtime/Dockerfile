FROM python:3.13.17-slim
WORKDIR /opt/cortex
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY apps/runtime/requirements.txt /tmp/cortex-runtime.txt
RUN pip install --no-cache-dir -r /tmp/cortex-runtime.txt && pip check
COPY apps/runtime apps/runtime
COPY packages/contracts packages/contracts
COPY packages/knowledge packages/knowledge
COPY sozlesmeler/manifest.schema.json sozlesmeler/mcp-araclari.json sozlesmeler/
USER 10001:10001
ENTRYPOINT ["python", "-m", "apps.runtime"]
