FROM python:3.14.4-slim
WORKDIR /app
COPY agentlab ./agentlab
COPY tests ./tests
COPY fixtures ./fixtures
ENV PYTHONDONTWRITEBYTECODE=1
RUN mkdir reports && chown 65534:65534 reports
USER 65534:65534
RUN python -m unittest
ENTRYPOINT ["python", "-m", "agentlab"]
