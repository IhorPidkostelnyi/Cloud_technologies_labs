FROM python:3.12-slim
WORKDIR /emulator
COPY emulator.py http_client.py ./
USER 65532
ENTRYPOINT ["python", "-u", "emulator.py"]
