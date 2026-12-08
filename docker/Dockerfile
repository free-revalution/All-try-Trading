# Prefer AWS public ECR when Docker Hub is unreachable (common in CN networks).
# Override: --build-arg BASE_IMAGE=python:3.10-slim-bookworm
ARG BASE_IMAGE=public.ecr.aws/docker/library/python:3.10-slim-bookworm
FROM ${BASE_IMAGE}

ENV TZ=Asia/Shanghai \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_DEFAULT_TIMEOUT=120
# Tip: if bridge-network SSL to PyPI fails, build with: docker build --network=host ...
# Optional mirror: --build-arg PIP_INDEX_URL=https://mirrors.aliyun.com/pypi/simple/

RUN apt-get update && apt-get install -y --no-install-recommends \
      build-essential git curl tzdata libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && ln -snf /usr/share/zoneinfo/$TZ /etc/localtime && echo $TZ > /etc/timezone

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
COPY configs ./configs
COPY scripts ./scripts
COPY tests/fixtures ./tests/fixtures
COPY docker/entrypoint.sh /app/docker/entrypoint.sh

# Install package; if pyqlib has no linux/arm64 wheel, fall back to GitHub source.
RUN pip install -U pip setuptools wheel \
    && (pip install --no-cache-dir . \
        || (pip install --no-cache-dir "pyqlib @ git+https://github.com/microsoft/qlib.git" \
            && pip install --no-cache-dir --no-deps . \
            && pip install --no-cache-dir \
                 "pandas>=1.5,<2.3" "numpy>=1.23,<2.3" "pyyaml>=6.0" \
                 "pyarrow>=14.0,<19" "lightgbm>=3.3,<5" "mlflow>=2.10,<3" \
                 "fire>=0.5" "ruamel.yaml>=0.17,<0.19")) \
    && useradd -m -u 1000 appuser \
    && chmod +x /app/docker/entrypoint.sh /app/scripts/*.sh \
    && mkdir -p /data /artifacts \
    && chown -R appuser:appuser /app /data /artifacts

USER appuser
ENTRYPOINT ["/app/docker/entrypoint.sh"]
CMD ["once"]
