FROM python:3.11-slim

WORKDIR /app

RUN pip install --no-cache-dir fastapi uvicorn numpy pydantic requests python-multipart

COPY . .

EXPOSE 8001

CMD ["python", "-m", "core.auren_server"]
