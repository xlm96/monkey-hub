FROM python:3.12-slim

WORKDIR /app

COPY shared /app/shared
COPY server/requirements.txt /app/server/requirements.txt

RUN pip install --no-cache-dir -e /app/shared -r /app/server/requirements.txt

COPY server /app/server

WORKDIR /app/server
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
