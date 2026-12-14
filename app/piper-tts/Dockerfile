# Local text-to-speech server (Piper). Runs as its own service so the GPL-licensed engine
# stays out of the bot image, and so the red team's voice provider can reuse it.
ARG BASE_IMAGE=public.ecr.aws/docker/library/python:3.13-slim
FROM ${BASE_IMAGE}
RUN pip install --no-cache-dir "piper-tts[http]==1.9.1" \
 && mkdir -p /voices \
 && python -m piper.download_voices --data-dir /voices en_US-lessac-medium
RUN useradd -u 10001 piper
USER 10001
EXPOSE 5000
CMD ["python", "-m", "piper.http_server", "--host", "0.0.0.0", "--port", "5000", "--data-dir", "/voices", "-m", "en_US-lessac-medium"]
