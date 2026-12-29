FROM docker.io/library/python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers
WORKDIR /app

COPY requirements-runtime.txt requirements-pdf.txt ./
RUN python -m pip install --no-cache-dir --disable-pip-version-check -r requirements-pdf.txt \
    && python -m playwright install --with-deps --only-shell chromium \
    && apt-get install -y --no-install-recommends fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/* \
    && chmod -R a+rX /opt/pw-browsers

LABEL org.opencontainers.image.title="MissedSignal" \
      org.opencontainers.image.version="1.1.0" \
      org.opencontainers.image.authors="Adrian Choy (@adrianckc)" \
      org.opencontainers.image.licenses="PolyForm-Noncommercial-1.0.0" \
      org.opencontainers.image.source="https://github.com/adrianckc/MissedSignal-Public"

# Use the checked-in frontend. CI rebuilds it with the locked Node dependencies.
COPY LICENSE NOTICE THIRD_PARTY_NOTICES.md ./
COPY adapters.py app.py assurance.py benchmark.py corpus.py coverage_demo.py coverage_report.py \
     diagnostics.py doctor.py engine.py lifecycle.py readiness.py \
     reporting.py rulebook.py rules_api.py rule_checks.py rule_report.py showcase.py \
     sigma_rules.py stage_exchange.py trends.py trends_api.py trend_demo.py trend_evidence.py trend_labels.py trend_report.py \
     coverage_report.css report.css rule_report.css trend_report.css ./
COPY attack_data/ attack_data/
COPY benchmarks/ benchmarks/
COPY examples/ examples/
COPY rules/authentication/ rules/authentication/
COPY static/ static/
COPY samples/portfolio/ samples/portfolio/

ENV HOME=/tmp
USER 10001:10001
RUN python doctor.py
EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=6s --start-period=10s --retries=3 \
  CMD ["python", "-c", "import urllib.request as u; u.build_opener(u.ProxyHandler({})).open('http://127.0.0.1:8765/health/ready', timeout=4).close()"]
CMD ["python", "-m", "uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8765", "--no-proxy-headers", "--no-server-header", "--no-access-log"]
