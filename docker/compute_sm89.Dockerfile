# Compute PC Layer 2 OCI Image (Debian 12 + CUDA 12.4+ + Python 3.12 + CMake/Ninja)
# Implements REQ-ENV-001 & T-08 section 3.1/3.2.
# Pin BASE_IMAGE with an explicit @sha256:... digest on Compute PC before building,
# then record the resulting local image ID (or repo digest) in docker/oci_pin.json.

ARG BASE_IMAGE=nvidia/cuda:12.4.1-devel-debian12
FROM ${BASE_IMAGE}

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    MILCY_ENABLE_CUDA=ON \
    CMAKE_CUDA_ARCHITECTURES=89-real \
    NVIDIA_TF32_OVERRIDE=0

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    binutils \
    cmake \
    ninja-build \
    git \
    curl \
    libeigen3-dev \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Install reproducible Python 3.12.8 toolchain via standalone uv on Debian 12
COPY --from=ghcr.io/astral-sh/uv:0.6.6 /uv /usr/local/bin/uv
ENV UV_PYTHON_INSTALL_DIR=/opt/python \
    VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:${PATH}"

RUN uv python install 3.12.8 \
    && uv venv --python 3.12.8 /opt/venv \
    && uv pip install --no-cache \
       pytest==9.2.0 \
       ruff==0.17.6 \
       nanobind==2.5.0 \
       numpy==2.2.3 \
       scikit-build-core==0.11.1 \
    && python3 -c "import sys; assert sys.version_info[:2] == (3, 12), sys.version"

WORKDIR /workspace
