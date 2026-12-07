# lma-yarp-check:1 - loads an lma-generated YARP config with the real YARP (.NET 10) and
# replays probe requests through it. Build needs the NuGet feed once; runs offline
# (`docker run --network none`). Build: make yarp-check
FROM mcr.microsoft.com/dotnet/sdk:10.0 AS build
WORKDIR /src
COPY YarpCheck.csproj .
RUN dotnet restore
COPY Program.cs .
RUN dotnet publish -c Release -o /app --no-restore

FROM mcr.microsoft.com/dotnet/sdk:10.0
WORKDIR /app
COPY --from=build /app .
ENTRYPOINT ["dotnet", "/app/YarpCheck.dll"]
