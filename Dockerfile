# One image, two processes: API (uvicorn) and the LiveKit voice worker.
#   docker run ... carmen api      |   docker run ... carmen voice
FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY carmen ./carmen
RUN pip install --no-cache-dir ".[llm,voice]"
ENV CARMEN_DB=/data/carmen.db
VOLUME /data
EXPOSE 8000
CMD ["sh", "-c", "if [ \"$0\" = voice ]; then python -m carmen.voice_agent start; else uvicorn carmen.api:app --host 0.0.0.0 --port 8000; fi"]
