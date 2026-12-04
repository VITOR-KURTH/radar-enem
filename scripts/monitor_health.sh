#!/bin/sh
# Monitor simples do /health (alerta operacional do RUNBOOK, seção 11).
# Uso: sh scripts/monitor_health.sh [URL] [intervalo_s] [falhas_para_alertar]
# Dispara ALERTA quando N checagens seguidas falham (não-200 ou > 2 s).
URL="${1:-http://localhost:8080/health}"
INTERVALO="${2:-5}"
LIMIAR="${3:-3}"
falhas=0
while true; do
    r=$(curl -s -o /dev/null -m 2 -w "%{http_code} %{time_total}" "$URL")
    code=${r%% *}; t=${r##* }
    agora=$(date "+%H:%M:%S")
    if [ "$code" = "200" ]; then
        [ "$falhas" -ge "$LIMIAR" ] && echo "$agora RECUPERADO HTTP $code (${t}s) após $falhas falhas"
        falhas=0
        echo "$agora ok HTTP $code ${t}s"
    else
        falhas=$((falhas + 1))
        echo "$agora FALHA $falhas/$LIMIAR HTTP $code ${t}s"
        [ "$falhas" -eq "$LIMIAR" ] && echo "$agora *** ALERTA: Radar ENEM /health indisponível há $((falhas * INTERVALO))s ***"
    fi
    sleep "$INTERVALO"
done
