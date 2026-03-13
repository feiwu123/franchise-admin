FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple/ --trusted-host pypi.tuna.tsinghua.edu.cn -r backend/requirements.txt \
    && pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple/ --trusted-host pypi.tuna.tsinghua.edu.cn gunicorn==21.2.0

COPY backend/ backend/
COPY frontend/ frontend/

# Create data directory for SQLite (will be overridden by volume mount)
RUN mkdir -p /app/data/db /app/data/uploads

WORKDIR /app/backend

EXPOSE 6210

# Default: SQLite in /app/data/db/franchise.db
# Override with DATABASE_URL env for MySQL/PostgreSQL
CMD ["gunicorn", "-w", "4", "-b", "0.0.0.0:6210", "--timeout", "120", "app:app"]
