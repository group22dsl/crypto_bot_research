FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends git libgomp1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt install.sh ./
RUN sh install.sh
COPY *.py settings.json lab ./
ENV LAB_CONTAINER=1 LAB_STATE=/data PATH="/app/.venv/bin:$PATH"
CMD ["./lab","start"]
