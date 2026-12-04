FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 \
    HOST=0.0.0.0 \
    PORT=8765 \
    SAKLAZKOBI_VERI=/var/data \
    SAKLAZKOBI_PROXY=1 \
    TZ=Europe/Istanbul
RUN apt-get update && apt-get install -y --no-install-recommends tzdata && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY erp ./erp
COPY static ./static
COPY SaklazKobi.py ./
RUN useradd -m skobi && mkdir -p /var/data && chown skobi /var/data
USER skobi
EXPOSE 8765
CMD ["python", "SaklazKobi.py", "--tarayicisiz"]
