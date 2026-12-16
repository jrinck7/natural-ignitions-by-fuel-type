# Project 2 image: the gds-base environment plus NASA Earthdata access.
#
# Built FROM the local gds-base image rather than duplicating its build, so this
# only adds a ~100 MB layer instead of a second 15.7 GB image. The trade-off is
# that `gds-base:latest` is a floating local tag: rebuilding gds-base changes
# this image's base the next time this is rebuilt. Rebuild both together if
# you ever change the base.
#
# Requires gds-base:latest to exist locally. Build it first:
#   docker build -t gds-base:latest ./gds-base
FROM gds-base:latest

# Python HTTP clients use the system certificate bundle.
ENV REQUESTS_CA_BUNDLE=/etc/ssl/certs/ca-certificates.crt \
    SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt

USER jovyan

# earthaccess (NASA Earthdata search/download) goes into the conda `gds` env --
# the env behind the default `gds` Jupyter kernel, not the system Python that
# backs the QGIS kernel.
#
# numpy has to be pinned in the same command. earthaccess's own floor is
# numpy>=1.24, which is above the 1.23.4 the base image ships, so installing it
# unpinned drags in numpy 2.x. The pandas 2.1.1 and pyarrow 10.0.1 in that env
# are conda builds compiled against the numpy 1.x C ABI, and numpy 2 breaks
# them at import time:
#   ValueError: numpy.dtype size changed, may indicate binary incompatibility.
#              Expected 96 from C header, got 88 from PyObject
#
# The upper bound is <1.25, not <2, because numba 0.57.1 refuses to import on
# anything newer ("Numba needs NumPy 1.24 or less"). Between earthaccess's
# >=1.24 floor and numba's <1.25 ceiling, 1.24.x is the only window that
# satisfies both; it resolves to 1.24.4.
#
# --cert is required, not belt-and-braces: pip does NOT use the environment's
# certifi, it uses its own vendored copy at pip/_vendor/certifi/cacert.pem.
# Patching the env certifi above fixes earthaccess at runtime but leaves pip
# itself still failing, so pip is pointed at the system bundle that
# update-ca-certificates just refreshed.
RUN /opt/conda/envs/gds/bin/python -m pip install --no-cache-dir \
        --cert /etc/ssl/certs/ca-certificates.crt \
        "numpy>=1.24,<1.25" \
        earthaccess \
        jupytext

USER root

# Pre-create the Claude Code config dir so a fresh named volume mounted here
# inherits jovyan ownership instead of root.
RUN mkdir -p /home/jovyan/.claude && chown jovyan:users /home/jovyan/.claude

USER jovyan

EXPOSE 8888

# Claude Code: native installer, baked into the image (same block in every image)
RUN curl -fsSL https://claude.ai/install.sh | bash
ENV PATH=/home/jovyan/.local/bin:$PATH
