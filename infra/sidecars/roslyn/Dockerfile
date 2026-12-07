# LMA Roslyn sidecar. Build: make roslyn. Run (what lma does):
#   docker run --rm --network none -v <repo>:/src:ro lma-roslyn:2 /src          (syntax + in-source calls)
#   docker run -i --rm --network none -v <repo>:/src:ro [-v <pkgs>:/pkgs:ro] lma-roslyn:2 --plan < plan.json
#                                                                              (semantic: per project, real references)
FROM mcr.microsoft.com/dotnet/sdk:10.0 AS build
WORKDIR /app
COPY RoslynSidecar.csproj .
RUN dotnet restore
COPY *.cs .
RUN dotnet publish -c Release -o /out --no-restore
# Reference assemblies for semantic mode, downloaded by `dotnet restore` (PackageDownload in the
# csproj) at image build only; analysis itself runs with --network none.
#   /refs/net48  .NET Framework 4.8 reference assemblies: compile legacy projects without Windows
#   /refs/net10  .NET 10 + Windows Desktop reference assemblies: probe "is this API still there?"
RUN set -e; \
    fw=/root/.nuget/packages/microsoft.netframework.referenceassemblies.net48/1.0.3/build/.NETFramework/v4.8; \
    mkdir -p /refs/net48/Facades /refs/net10/core /refs/net10/desktop; \
    cp "$fw"/*.dll /refs/net48/; cp "$fw"/Facades/*.dll /refs/net48/Facades/; \
    cp /usr/share/dotnet/packs/Microsoft.NETCore.App.Ref/*/ref/net10.0/*.dll /refs/net10/core/; \
    cp /root/.nuget/packages/microsoft.windowsdesktop.app.ref/10.0.0/ref/net10.0/*.dll /refs/net10/desktop/

FROM mcr.microsoft.com/dotnet/runtime:10.0
WORKDIR /app
COPY --from=build /out .
COPY --from=build /refs /refs
USER app
ENTRYPOINT ["dotnet", "/app/lma-roslyn.dll"]
