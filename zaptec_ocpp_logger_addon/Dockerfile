FROM python:3.12-alpine
WORKDIR /app
COPY logger.py /app/logger.py
COPY run.sh /app/run.sh
RUN apk add --no-cache jq bash && pip install --no-cache-dir requests && chmod +x /app/run.sh
CMD ["/app/run.sh"]
