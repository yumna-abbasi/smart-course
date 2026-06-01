FROM python:3.11-slim

WORKDIR /app

RUN pip install --no-cache-dir aiosmtpd==1.4.6

COPY smtp_server.py .

EXPOSE 1025

CMD ["python", "smtp_server.py"]
