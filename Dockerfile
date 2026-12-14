FROM python:3.14.4-slim
WORKDIR /app
COPY agentlab_refunds ./agentlab_refunds
COPY tests ./tests
COPY fixtures ./fixtures
COPY docs ./docs
COPY examples ./examples
COPY LICENSE pyproject.toml README.md SECURITY.md CONTRIBUTING.md CHANGELOG.md requirements-dev.txt ./
ENV PYTHONDONTWRITEBYTECODE=1
RUN mkdir reports && chown 65534:65534 reports
USER 65534:65534
RUN python -m unittest
ENTRYPOINT ["python", "-m", "agentlab_refunds"]
