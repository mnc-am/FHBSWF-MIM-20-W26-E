# Runner: Python mit den Datenbank-Treibern, matplotlib für die Abbildungen
# und die Docker-CLI für `docker stats` (RAM und CPU der Datenbank-Container).
# Alle Versionen sind fest vorgegeben, damit jeder Lauf dieselbe Umgebung hat.
FROM docker:27-cli AS dockercli

FROM python:3.12-slim-bookworm

COPY --from=dockercli /usr/local/bin/docker /usr/local/bin/docker

RUN pip install --no-cache-dir \
        pymongo==4.11.1 \
        "psycopg[binary]==3.2.3" \
        matplotlib==3.9.2

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    MPLCONFIGDIR=/tmp/matplotlib

WORKDIR /work
CMD ["bash"]
