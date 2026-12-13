FROM python:3.13.1-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --system --uid 10001 app
COPY app.py ./
ENV PORT=8080 STORE_BACKEND=firestore PYTHONUNBUFFERED=1
USER app
CMD ["python", "app.py"]
