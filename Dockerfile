FROM python:3.13.12-slim-bookworm@sha256:a58daefb915e1e03ad48f3ca4df8832065412c5c35cacb9d39f4229184de12b6 AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY requirements.txt requirements-lock.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt && python -m pip check
COPY app ./app
COPY main.py ./
RUN useradd --create-home --uid 10001 prepiq && mkdir -p logs data/demo models/saved_models && chown -R prepiq:prepiq /app
USER prepiq
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]

FROM runtime AS test
USER root
COPY requirements-test.txt ./
RUN python -m pip install --no-cache-dir -r requirements-test.txt && python -m pip check
COPY tests ./tests
COPY scripts ./scripts
COPY fixtures ./fixtures
COPY docs ./docs
COPY pytest.ini ./
USER prepiq
CMD ["python", "-m", "pytest", "tests/", "-q", "-ra", "-p", "no:cacheprovider"]

# The default build is the runtime image, never the test image.
FROM runtime AS production
