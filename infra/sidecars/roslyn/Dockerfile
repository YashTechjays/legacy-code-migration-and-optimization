# LMA Roslyn sidecar. Build: make roslyn. Run (what lma does):
#   docker run --rm --network none -v <repo>:/src:ro lma-roslyn:1 /src
FROM mcr.microsoft.com/dotnet/sdk:10.0 AS build
WORKDIR /app
COPY RoslynSidecar.csproj .
RUN dotnet restore
COPY Program.cs .
RUN dotnet publish -c Release -o /out --no-restore

FROM mcr.microsoft.com/dotnet/runtime:10.0
WORKDIR /app
COPY --from=build /out .
USER app
ENTRYPOINT ["dotnet", "/app/lma-roslyn.dll"]
