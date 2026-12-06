FROM python:3.11-slim

WORKDIR /app

COPY bouncer.py .

RUN pip install --no-cache-dir fastapi uvicorn httpx

EXPOSE 8000

CMD ["uvicorn", "bouncer:app", "--host", "0.0.0.0", "--port", "8000"]