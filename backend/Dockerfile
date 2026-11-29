# Club-it API 서버 이미지 (오라클 ARM 서버, 일반 x86 서버 모두 사용 가능)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=Asia/Seoul

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app
COPY db ./db

# root가 아닌 사용자로 실행 (컨테이너가 뚫려도 피해를 줄이기 위함)
RUN useradd --create-home --uid 1000 clubit && mkdir -p /app/logs && chown -R clubit /app/logs
USER clubit

EXPOSE 8001

# Docker가 30초마다 /health 를 확인 → 실패하면 unhealthy 표시 (deploy.sh가 이걸 보고 롤백)
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8001/health', timeout=4).status == 200 else 1)"

# --proxy-headers: Caddy 뒤에서 실제 접속자 IP를 받기 위함 (로그인 시도 제한에 필요)
# 로그인 시도 제한이 서버 메모리를 쓰므로 프로세스는 1개(--workers 1)
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001", "--proxy-headers", "--forwarded-allow-ips", "*", "--workers", "1"]
