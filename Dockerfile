FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home tattva && mkdir /app/data && chown tattva:tattva /app/data
COPY *.py ./
COPY static ./static
COPY examples/Factory-drill.xlsx ./examples/Factory-drill.xlsx
USER tattva
ENV DATA_DIR=/app/data
EXPOSE 8000
CMD ["sh","-c","exec python -m uvicorn app:create_app --factory --host 0.0.0.0 --port ${PORT:-8000}"]
