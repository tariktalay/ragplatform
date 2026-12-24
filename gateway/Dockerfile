FROM python:3.12-slim
WORKDIR /srv
COPY requirements.txt ./
RUN pip install -q --no-cache-dir --require-hashes -r requirements.txt
RUN useradd -u 10001 -m app && mkdir -p /data && chown app /data
COPY __init__.py main.py ./gateway/
USER app
CMD ["uvicorn", "gateway.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8080", "--no-access-log"]
