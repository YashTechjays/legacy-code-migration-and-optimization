# Target runtime for Mode B (B2/B3): FastAPI + SQLAlchemy, pinned.
FROM python:3.12-slim
RUN pip install --no-cache-dir fastapi==0.115.6 uvicorn==0.34.0 sqlalchemy==2.0.36 \
    pymysql==1.1.1 pymssql==2.3.2 bcrypt==5.1.0 jinja2==3.1.4 python-multipart==0.0.20 httpx==0.28.1 pytest==8.3.4 >/dev/null
