FROM python:3.13-slim
WORKDIR /app
COPY service.py benchmark.py external.py ./
USER 65532:65532
EXPOSE 8080
ENTRYPOINT ["python", "-u", "service.py", "--host", "0.0.0.0"]
