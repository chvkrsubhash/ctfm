FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

# Not as root
RUN adduser --system --group ctf && mkdir -p storage_files && chown ctf:ctf storage_files
USER ctf

EXPOSE 8000
# Render and similar hosts choose the port. One process is right for small servers.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers ${WEB_CONCURRENCY:-1}"]
