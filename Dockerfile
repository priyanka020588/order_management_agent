# Dockerfile — beginner notes (each step is a layer)
#
# 1) FROM  — start from a small official Python 3.12 image (no extra OS junk).
# 2) WORKDIR — all later commands run inside /app in the container.
# 3) COPY requirements.txt + RUN pip — install Python packages first so Docker
#    can reuse this layer when only app code changes.
# 4) COPY src/, server/, config/, ui/ — app code only. .env is NOT copied
#    (keep secrets on the host; pass them with: docker run --env-file .env).
# 5) ENV PYTHONPATH=src — same as local: Python can import the order_agent package.
# 6) EXPOSE 5050 — Flask UI (map with -p 5050:5050). 5051 is MCP HTTP if that process is started.
# 7) CMD — Flask UI only. MCP is a separate process: python -m order_agent.mcp_server

FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ src/
COPY server/ server/
COPY config/ config/
COPY ui/ ui/

ENV PYTHONPATH=src
ENV PYTHONUNBUFFERED=1

EXPOSE 5050
EXPOSE 5051

CMD ["python", "server/order_agent_server.py"]
