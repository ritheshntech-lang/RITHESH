FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 APP_HOST=0.0.0.0 APP_PORT=8080
WORKDIR /app
COPY app.py .
USER 65532:65532
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=3s --retries=3 CMD ["python","-c","from urllib.request import urlopen; urlopen('http://127.0.0.1:8080/health', timeout=2).close()"]
ENTRYPOINT ["python","app.py"]
