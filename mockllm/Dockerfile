FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MOCKLLM_MODEL_DIR=/models
WORKDIR /srv

COPY requirements.txt /srv/mockllm/requirements.txt
RUN pip install --no-cache-dir -r /srv/mockllm/requirements.txt

# Bake both embedding models into the image and check their dimensions match,
# so the container never needs the network at runtime.
COPY __init__.py embeddings.py /srv/mockllm/
RUN python -m mockllm.embeddings

COPY . /srv/mockllm
ENV HF_HUB_OFFLINE=1 MOCKLLM_PRELOAD=1

EXPOSE 8001
CMD ["uvicorn", "mockllm.main:app", "--host", "0.0.0.0", "--port", "8001", "--no-access-log"]
