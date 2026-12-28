FROM mcr.microsoft.com/dotnet/sdk:8.0@sha256:1b955f179b02df4f0eb5fadedaa898cbe44d620a64aab52eec72c8e91d1355b5
WORKDIR /study
ENV DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_NOLOGO=1 NUGET_PACKAGES=/study/packages
COPY source/ .
COPY Probe.csproj probe/
RUN dotnet restore probe/Probe.csproj
COPY Program.cs probe/
# Skip downloading browser assets. The test server exercises scoped services.
RUN --network=none mv src/Web/libman.json /tmp/ && dotnet build probe/Probe.csproj --no-restore
RUN ln -s src/Web Web
ENV UseOnlyInMemoryDatabase=true ASPNETCORE_ENVIRONMENT=Development
ENTRYPOINT ["dotnet","probe/bin/Debug/net8.0/Probe.dll"]
