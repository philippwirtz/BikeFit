# BikeFit studio for a home server (x86-64 mini PC or Raspberry Pi 4/5 with 64-bit OS).
#   docker compose up -d        then open http://<server>:8501
FROM python:3.12-slim

# OpenCV and MediaPipe need these shared libraries even in headless mode.
RUN apt-get update \
 && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Fits, setups and studies live on a volume so an image update never touches them.
ENV BIKEFIT_DATA_DIR=/data \
    BIKEFIT_HOST=0.0.0.0 \
    BIKEFIT_PORT=8501 \
    PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8501/api/health', timeout=4).status == 200 else 1)"

# One process: analysis jobs live in memory, so several workers would lose track of them.
CMD ["python", "app.py", "--no-browser"]
