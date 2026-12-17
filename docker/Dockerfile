FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    openjdk-21-jre-headless curl unzip libcurl4 openssl && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt gui.py ./
COPY docker/docker-entrypoint.sh /app/docker-entrypoint.sh
COPY addons/ /app/addons/
RUN pip install --no-cache-dir -r requirements.txt && chmod +x /app/docker-entrypoint.sh

EXPOSE 19132/udp 19133/udp 8080/tcp
ENTRYPOINT ["/app/docker-entrypoint.sh"]
