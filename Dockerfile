FROM python:3.13-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp HOSTED_WORKSPACE=1 STREAMLIT_BROWSER_GATHER_USAGE_STATS=false
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libgomp1 && rm -rf /var/lib/apt/lists/*
COPY Requirements.txt .
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch && pip install --no-cache-dir -r Requirements.txt
COPY app.py main.py workspace_ui.py style.css ./
COPY core/ core/
COPY utils/ utils/
COPY .streamlit/ .streamlit/
EXPOSE 80
CMD ["python","-m","streamlit","run","app.py","--server.address=0.0.0.0","--server.port=80","--server.maxUploadSize=4"]
