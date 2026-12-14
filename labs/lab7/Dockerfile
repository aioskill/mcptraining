FROM python:3.12-slim
WORKDIR /workshop
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY lab2/local_server.py .
COPY lab7/deployment.py .
USER 65532:65532
