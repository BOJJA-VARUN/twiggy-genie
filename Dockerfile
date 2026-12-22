FROM python:3.14-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 AGENT_MODE=mock
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY backend/ backend/
COPY agent/ agent/
COPY mcp_server/ mcp_server/
COPY dataset/ dataset/
COPY web/ web/
COPY import_dataset.py start.py ./
EXPOSE 8002
CMD ["python","start.py"]
