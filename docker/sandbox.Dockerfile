# Isolated image used ONLY to run LLM-generated tests (no network is given at run time).
FROM python:3.12-slim
RUN pip install --no-cache-dir pytest && useradd -m runner
USER runner
WORKDIR /work
