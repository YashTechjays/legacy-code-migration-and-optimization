---
name: config-and-sqlclient
description: Build errors around ConfigurationManager, Web.config / App.config settings, or System.Data.SqlClient.
version: 1
scope: dotnet
---
Two APIs that every data-access project uses and that moved.

Configuration
1. `System.Configuration.ConfigurationManager` is not in .NET 10 itself. Add the NuGet
   package `System.Configuration.ConfigurationManager` (explicit version) and keep the
   calls: that is the smallest change and keeps behaviour.
2. Do not rewrite the code to `IConfiguration` / appsettings.json in a library unit. That
   changes how every caller supplies settings and belongs to the web project's unit.
3. The package reads `<exe name>.dll.config`, not Web.config. Say in your summary which
   keys and connection strings the unit reads, so the host project can supply them.

SqlClient
4. Replace `System.Data.SqlClient` with the package `Microsoft.Data.SqlClient` and change
   the `using`. Type names stay the same (SqlConnection, SqlCommand, SqlParameter).
5. Do not mix the two in one unit: a `System.Data.SqlClient.SqlParameter` cannot be added
   to a `Microsoft.Data.SqlClient.SqlCommand`.
6. One behaviour change you cannot fix in code: the new client encrypts connections by
   default, so a server without a trusted certificate refuses to connect. Do not edit
   connection strings to hide this; name it in your summary for the person who deploys.
7. SQL text, parameter names, command timeouts and transaction use stay exactly as they
   were.
