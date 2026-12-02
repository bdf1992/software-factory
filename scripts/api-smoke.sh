#!/usr/bin/env bash
# Starts the ASP.NET Core API, posts the same job the CLI prices, and requires the same total.
set -euo pipefail
cd "$(dirname "$0")/.."
dotnet build modern/Estimator.Api/Estimator.Api.csproj -c Release -o .factory/bin/api --nologo -v q >/dev/null
ASPNETCORE_URLS=http://127.0.0.1:5077 dotnet .factory/bin/api/Estimator.Api.dll >/tmp/api.log 2>&1 &
pid=$!; trap 'kill $pid' EXIT
for _ in $(seq 1 50); do curl -sf http://127.0.0.1:5077/health >/dev/null && break; sleep 0.2; done
body='{"id":"J1","qty":500,"finishedWidth":3.5,"finishedHeight":2,"sheetWidth":19,"sheetHeight":13,"stockPerThousand":42.5,"colorsFront":4,"colorsBack":0,"bleed":0.125,"makereadyMinutes":15,"pressRatePerHour":85.3,"sheetsPerHour":6000,"spoilagePercent":3,"markupPercent":40,"rush":false,"cuts":4}'
resp=$(curl -sf -H 'content-type: application/json' -d "$body" http://127.0.0.1:5077/estimate)
echo "$resp"
python3 -c "import json,sys; d=json.loads(sys.argv[1]); assert d['total']==129.56, d; print('api matches legacy: total 129.56')" "$resp"
