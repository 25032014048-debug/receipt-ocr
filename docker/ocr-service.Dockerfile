# Bobot PP-OCRv4 diunduh saat build (butuh internet) dan dibakar ke image: runtime tidak perlu internet.
FROM python:3.10-slim-bookworm AS build
ARG OCR_ENGINE=paddle
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*
RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
COPY app/ocr-service/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
ENV HOME=/opt/modelhome
RUN mkdir -p /opt/modelhome/.paddleocr
RUN if [ "$OCR_ENGINE" = "paddle" ]; then \
      python -c "import urllib.request,tarfile; urllib.request.urlretrieve('https://paddleocr.bj.bcebos.com/PP-OCRv4/chinese/ch_PP-OCRv4_det_infer.tar','/tmp/d.tar'); tarfile.open('/tmp/d.tar').extractall('/opt/modelhome/.paddleocr')" \
      && FLAGS_use_mkldnn=0 python -c "from paddleocr import PaddleOCR; PaddleOCR(use_angle_cls=True, lang='en', det_model_dir='/opt/modelhome/.paddleocr/ch_PP-OCRv4_det_infer', ocr_version='PP-OCRv4', use_gpu=False, enable_mkldnn=False, show_log=False)" \
      && find /opt/modelhome/.paddleocr -type f -exec sha256sum {} + > /opt/model-checksums.txt; \
    else \
      echo "stub-mode-no-model" > /opt/model-checksums.txt; \
    fi

FROM python:3.10-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/* && useradd --uid 10001 --create-home app
ENV PATH=/opt/venv/bin:$PATH PYTHONUNBUFFERED=1 HOME=/home/app MODEL_VERSION=ppocrv4-latin
COPY --from=build /opt/venv /opt/venv
COPY --from=build --chown=10001:10001 /opt/modelhome/.paddleocr /home/app/.paddleocr
COPY --from=build /opt/model-checksums.txt /srv/model-checksums.txt
WORKDIR /srv
COPY --chown=10001:10001 app/ocr-service/main.py .
USER 10001
EXPOSE 8001
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8001"]
