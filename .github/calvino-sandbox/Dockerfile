# The box a CalvinoBench submission is rerun in. CI builds it with the entrant's versions from
# ENV.txt (checked against a version pattern first), then runs it with no network, no secrets,
# a read-only root, and memory, CPU, process and time limits (see calvino-submission.yml).
# Only the base branch's atelier package and tools go in; the submission is mounted read-only.
ARG PYTHON=3.12
FROM python:${PYTHON}-slim
ARG NUMPY
ARG PILLOW
ARG SCIPY
# Wheels only: a version string can name only these three PyPI projects, and no package's build
# script runs. (A bad version simply fails the build.)
RUN python -m pip install --no-cache-dir --only-binary=:all: "numpy==${NUMPY}" "Pillow==${PILLOW}" "scipy==${SCIPY}" \
    && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin painter
COPY atelier /bench/atelier
COPY tools/calvino_submission.py /bench/tools/calvino_submission.py
COPY docs/briefs/invisible-cities /bench/docs/briefs/invisible-cities
ENV PYTHONDONTWRITEBYTECODE=1 HOME=/tmp
USER painter
WORKDIR /tmp
ENTRYPOINT ["python", "/bench/tools/calvino_submission.py"]
