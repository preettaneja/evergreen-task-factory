FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
WORKDIR /factory
COPY . .
RUN pip install --no-cache-dir -e .
ENTRYPOINT ["evergreen"]
CMD ["run"]
