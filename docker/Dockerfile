FROM rust:1.85-slim AS builder
WORKDIR /build
COPY Cargo.toml ./
COPY src ./src
COPY assets ./assets
RUN cargo build --release --no-default-features

FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
    openjdk-21-jre-headless curl unzip ca-certificates libcurl4 && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY --from=builder /build/target/release/bedrockforge /app/bedrockforge
COPY docker/docker-entrypoint.sh /app/docker-entrypoint.sh
COPY addons/ /app/addons/
RUN chmod +x /app/bedrockforge /app/docker-entrypoint.sh

EXPOSE 19132/udp 19133/udp 8080/tcp
ENTRYPOINT ["/app/docker-entrypoint.sh"]
