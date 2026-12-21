FROM python:3.12-slim
WORKDIR /srv
RUN pip install -q --no-cache-dir "fastapi==0.168.4" "uvicorn==0.58.0" "httpx>=0.27,<1" "pydantic-settings==2.16.4"
RUN useradd -u 10001 -m app && mkdir -p /data && chown app /data
COPY __init__.py main.py ./gateway/
USER app
CMD ["uvicorn", "gateway.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8080", "--no-access-log"]
