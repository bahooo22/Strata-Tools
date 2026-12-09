#!/usr/bin/env bash
# Regenerates the per-service Dockerfiles with a correct, cache-friendly
# multi-stage build. Run from the repo root.
set -euo pipefail

# Production projects only: test projects are excluded from the build
# context via .dockerignore, so they must not appear here either.
PROJ_LIST=$(find . -name '*.csproj' \
  -not -path '*/bin/*' -not -path '*/obj/*' \
  | sed 's|^\./||' | sort \
  | grep -viE '(^|/)[^/]*Tests/|BotEmulator|PipelineTests|BotGate\.Tests')

# service_key | folder | port | dll | extras
SERVICES=$(cat <<'EOF'
identity|Tezam.Parser.Identity|10001|Tezam.Parser.Identity.Web.dll|none
core|Tezam.Parser.Core|10002|Tezam.Parser.Core.Web.dll|playwright
aiservice|Tezam.Parser.AIService|10003|Tezam.Parser.AIService.Web.dll|none
moderation|Tezam.Parser.ModerationService|10004|Tezam.Parser.ModerationService.Web.dll|none
publishing|Tezam.Parser.PublishingService|10005|Tezam.Parser.PublishingService.Web.dll|none
sources|Tezam.Parser.Sources|10006|Tezam.Parser.Sources.Web.dll|none
workflow|Tezam.Parser.WorkflowService|10007|Tezam.Parser.WorkflowService.Web.dll|none
botgate|Tezam.Parser.TelegramBotGate|10008|Tezam.Parser.TelegramBotGate.Web.dll|none
analytics|Tezam.Parser.AnalyticsService|10009|Tezam.Parser.AnalyticsService.Web.dll|none
EOF
)

while IFS='|' read -r key folder port dll extras; do
  [ -z "$key" ] && continue
  proj="$folder/$folder.Web/$folder.Web.csproj"
  out="$folder/$folder.Web/Dockerfile"

  {
    cat <<HEADER
# $key — .NET 10 minimal API service
# Build context is the repository root (see docker-compose.yml).
FROM mcr.microsoft.com/dotnet/sdk:10.0 AS build
WORKDIR /src

# Root build configuration is evaluated during restore.
COPY Directory.Build.props NuGet.Config ./

# Project files first so that the restore layer is reused whenever only
# .cs sources change.
HEADER

    while read -r p; do
      echo "COPY $p $(dirname "$p")/"
    done <<<"$PROJ_LIST"

    [ "$extras" = "playwright" ] && PLAYWRIGHT_STEPS='
# ParserWorker renders pages through the chromium-headless-shell channel,
# which is neither present in the aspnet base image nor restorable via NuGet.
ENV PLAYWRIGHT_BROWSERS_PATH=/root/.cache/ms-playwright
RUN /app/.playwright/node/linux-x64/node /app/.playwright/package/cli.js install-deps chromium \
 && /app/.playwright/node/linux-x64/node /app/.playwright/package/cli.js install --only-shell chromium \
 && rm -rf /var/lib/apt/lists/*' || PLAYWRIGHT_STEPS=''

    cat <<FOOTER

RUN dotnet restore "$proj"

COPY . .
RUN dotnet publish "$proj" -c Release -o /app/publish --no-restore

FROM mcr.microsoft.com/dotnet/aspnet:10.0 AS runtime
WORKDIR /app
COPY --from=build /app/publish .${PLAYWRIGHT_STEPS}
EXPOSE $port
ENV ASPNETCORE_URLS=http://0.0.0.0:$port
ENTRYPOINT ["dotnet", "$dll"]
FOOTER
  } > "$out"

  echo "generated $out (port $port)"
done <<<"$SERVICES"
