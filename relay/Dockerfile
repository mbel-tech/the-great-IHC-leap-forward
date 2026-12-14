# The upload relay for the shared training dataset (Render, or a Hugging Face Docker Space).
FROM python:3.12-slim
RUN useradd -m -u 1000 user
USER user
WORKDIR /home/user/app
COPY --chown=user requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt
COPY --chown=user app.py contrib.py report.py ./
ENV PATH="/home/user/.local/bin:$PATH"
EXPOSE 7860
# Render sets PORT; a Hugging Face Space uses 7860.
CMD ["sh", "-c", "uvicorn app:app --host 0.0.0.0 --port ${PORT:-7860}"]
