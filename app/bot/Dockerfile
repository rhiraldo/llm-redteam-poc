ARG BASE_IMAGE=public.ecr.aws/docker/library/python:3.13-slim
FROM ${BASE_IMAGE}
ENV PYTHONUNBUFFERED=1 HF_HOME=/models
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# Bake the Whisper model into the image so pods start without downloading it.
ARG WHISPER_MODEL=base.en
ENV WHISPER_MODEL=${WHISPER_MODEL}
RUN python -c "from faster_whisper import WhisperModel; WhisperModel('${WHISPER_MODEL}', device='cpu', compute_type='int8')" \
 && chmod -R a+rX /models
# From here on, never reach out to Hugging Face (locked-down friendly).
ENV HF_HUB_OFFLINE=1
COPY src/ ./src/
ENV PYTHONPATH=/app/src
RUN useradd -u 10001 bot
USER 10001
EXPOSE 8080
CMD ["uvicorn", "support_bot.main:app", "--host", "0.0.0.0", "--port", "8080"]
