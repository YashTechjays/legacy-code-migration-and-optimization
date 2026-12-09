# ruff: noqa: E501 - PowerShell templates keep their natural line length
"""PowerShell run on the Windows VM: the startup script, the golden-image bake, and the
jobs (build, legacy tests, serve under IIS). Plain text, built here so tests can read it.

Every download comes from a Microsoft / NuGet URL that answered 200 on 2026-12-08 (HEAD
check; the files themselves were not run here). Installer arguments follow the vendors'
documented silent-install switches; a bake that fails prints LMA-BAKE-FAILED and the
image is not made.
"""

from __future__ import annotations

import re

READY = "LMA-READY"
BAKE_DONE = "LMA-BAKE-DONE"
BAKE_FAILED = "LMA-BAKE-FAILED"
# what the GCE Windows agent prints on the serial port when the startup script has ended
SCRIPT_ENDED = "Finished running startup script"
SITE_PORT = 8080  # IIS site on the VM, bound to 127.0.0.1 only (reached through SSH -L)
SSH_USER = "lma"

URLS = {
    "buildtools": "https://aka.ms/vs/17/release/vs_buildtools.exe",
    "devpack48": "https://go.microsoft.com/fwlink/?linkid=2088517",  # NDP48-DevPack-ENU.exe
    "nuget": "https://dist.nuget.org/win-x86-commandline/latest/nuget.exe",
    "urlrewrite": "https://download.microsoft.com/download/1/2/8/"
    "128E2E22-C1B9-44A4-BE2A-5859ED1D4592/rewrite_amd64_en-US.msi",
    # SQL Server 2019 Express (SQL2019-SSEI-Expr.exe). Pinned to 2019 on purpose: the
    # "current Express" link moved to 2025 (checked 9 Dec 2026), and the 2025 LocalDB MSI
    # failed in the bake.
    "sqlexpress": "https://go.microsoft.com/fwlink/?linkid=866658",
}
SQL_INSTANCE = "localhost"  # default instance, Windows authentication, reached on the VM only
# Build Tools 2022 workloads / components: MSBuild for web projects, .NET Framework 4.8 SDK
# and targeting packs 4.6.2-4.8.1, the test platform (vstest.console).
BUILDTOOLS_ADD = (
    "Microsoft.VisualStudio.Workload.MSBuildTools",
    "Microsoft.VisualStudio.Workload.WebBuildTools",
    "Microsoft.Net.Component.4.8.SDK",
    "Microsoft.Net.Component.4.8.TargetingPack",
    "Microsoft.Net.Component.4.8.1.TargetingPack",
    "Microsoft.Net.Component.4.7.2.TargetingPack",
    "Microsoft.Net.Component.4.7.1.TargetingPack",
    "Microsoft.Net.Component.4.7.TargetingPack",
    "Microsoft.Net.Component.4.6.2.TargetingPack",
    "Microsoft.VisualStudio.Component.TestTools.BuildTools",
)
# Older targets (4.5-4.6.1) are not in Build Tools 2022: their reference assemblies come
# from Microsoft's NuGet packages, copied where MSBuild looks for them.
REF_ASSEMBLIES = {"v4.5": "net45", "v4.5.1": "net451", "v4.5.2": "net452", "v4.6": "net46",
                  "v4.6.1": "net461"}  # fmt: skip
REF_ASSEMBLIES_VERSION = "1.0.3"
IIS_FEATURES = (
    "Web-Server",
    "Web-Asp-Net45",
    "Web-Net-Ext45",
    "Web-ISAPI-Ext",
    "Web-ISAPI-Filter",
    "Web-Mgmt-Console",
    "NET-Framework-45-ASPNET",
)

_SAFE = re.compile(r"^[\w.\- /\\]+$")


def ps_quote(s: str) -> str:
    """A PowerShell single-quoted literal."""
    return "'" + s.replace("'", "''") + "'"


def win_path(rel: str) -> str:
    """A repo-relative path under C:\\lma\\src, refusing anything that climbs out."""
    p = rel.replace("/", "\\").strip("\\")
    if p in ("", "."):
        return "C:\\lma\\src"
    if ".." in p.split("\\") or ":" in p or not _SAFE.match(p):
        raise ValueError(f"unsafe path for the Windows host: {rel!r}")
    return "C:\\lma\\src\\" + p


INSTALL_HELPERS = r"""function Step($m) { $global:LmaStep = $m; $global:lmaStepStart = Get-Date; Write-Host "LMA-STEP: $m" }
function Get-File($url, $dest) {
  [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
  Invoke-WebRequest -Uri $url -OutFile $dest -UseBasicParsing
}
function Run-Installer($exe, $argList) {
  $p = Start-Process -FilePath $exe -ArgumentList $argList -Wait -PassThru
  if ($p.ExitCode -ne 0 -and $p.ExitCode -ne 3010) {
    throw "step $($global:LmaStep): $exe exited $($p.ExitCode)"
  }
}
"""


def sqlserver_install() -> str:
    """SQL Server Express as the default instance: engine only, Windows authentication,
    local Administrators are sysadmin (jobs run as an administrator over SSH). The setup
    media is deleted afterwards. Must run as SYSTEM (the bake, or a scheduled task): SQL
    Server setup fails inside a plain SSH session."""
    media = "C:\\lma\\tools\\sql"
    return f"""Step 'sqlserver'
New-Item -ItemType Directory -Force -Path {media} | Out-Null
Get-File {ps_quote(URLS["sqlexpress"])} {media}\\ssei.exe
Run-Installer {media}\\ssei.exe '/ACTION=Download /MEDIAPATH={media} /MEDIATYPE=Core /QUIET'
$sqlexe = Get-ChildItem {media} -Filter 'SQLEXPR*.exe' | Select-Object -First 1
if (-not $sqlexe) {{ throw "step sqlserver: the Express media was not downloaded" }}
Run-Installer $sqlexe.FullName '/Q /x:{media}\\setup'
Run-Installer {media}\\setup\\setup.exe ('/Q /ACTION=Install /FEATURES=SQLEngine /INSTANCENAME=MSSQLSERVER ' +
  '/SQLSYSADMINACCOUNTS="BUILTIN\\Administrators" /TCPENABLED=1 /UPDATEENABLED=0 /IACCEPTSQLSERVERLICENSETERMS')
Write-Host "LMA-INFO: sql server setup finished in $([int]((Get-Date) - $lmaStepStart).TotalSeconds)s"
Remove-Item -Recurse -Force {media} -ErrorAction SilentlyContinue
$c = New-Object System.Data.SqlClient.SqlConnection 'Server={SQL_INSTANCE};Integrated Security=true;Connect Timeout=60'
$c.Open(); $q = $c.CreateCommand(); $q.CommandText = "SELECT CAST(SERVERPROPERTY('ProductVersion') AS nvarchar(40))"
$lmaSql = [string]$q.ExecuteScalar(); $c.Close()
Write-Host "LMA-INFO: sql server $lmaSql"
"""


def install_tools() -> str:
    """Everything the golden image holds. Also run at boot when no golden image is set."""
    add = " ".join(f"--add {c}" for c in BUILDTOOLS_ADD)
    feats = ",".join(IIS_FEATURES)
    refs = "\n".join(
        f"  Install-RefAssemblies {ps_quote(v)} {ps_quote(n)}" for v, n in REF_ASSEMBLIES.items()
    )
    return f"""
{INSTALL_HELPERS}function Install-RefAssemblies($ver, $pkg) {{
  $dest = "${{env:ProgramFiles(x86)}}\\Reference Assemblies\\Microsoft\\Framework\\.NETFramework\\$ver"
  if (Test-Path "$dest\\mscorlib.dll") {{ return }}
  & C:\\lma\\tools\\nuget.exe install "Microsoft.NETFramework.ReferenceAssemblies.$pkg" `
    -Version {REF_ASSEMBLIES_VERSION} -OutputDirectory C:\\lma\\tools\\refasm -NonInteractive | Out-Null
  $from = Get-ChildItem C:\\lma\\tools\\refasm -Directory -Filter "*$pkg*" | Select-Object -First 1
  New-Item -ItemType Directory -Force -Path $dest | Out-Null
  Copy-Item -Recurse -Force "$($from.FullName)\\build\\.NETFramework\\$ver\\*" $dest
}}
New-Item -ItemType Directory -Force -Path C:\\lma\\tools | Out-Null
Step 'iis'
Install-WindowsFeature -Name {feats} -IncludeManagementTools | Out-Null
Step 'openssh'
if (-not (Get-Service sshd -ErrorAction SilentlyContinue)) {{
  Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0 | Out-Null
}}
googet -noconfirm=true install google-compute-engine-ssh
Step 'devpack48'
Get-File {ps_quote(URLS["devpack48"])} C:\\lma\\tools\\ndp48-devpack.exe
Run-Installer C:\\lma\\tools\\ndp48-devpack.exe '/install /quiet /norestart'
Step 'buildtools'
Get-File {ps_quote(URLS["buildtools"])} C:\\lma\\tools\\vs_buildtools.exe
Run-Installer C:\\lma\\tools\\vs_buildtools.exe '--quiet --wait --norestart --nocache {add}'
Write-Host "LMA-INFO: buildtools installer finished in $([int]((Get-Date) - $lmaStepStart).TotalSeconds)s"
Step 'nuget'
Get-File {ps_quote(URLS["nuget"])} C:\\lma\\tools\\nuget.exe
Step 'reference-assemblies'
{refs}
Step 'urlrewrite'
Get-File {ps_quote(URLS["urlrewrite"])} C:\\lma\\tools\\rewrite.msi
Run-Installer msiexec.exe '/i C:\\lma\\tools\\rewrite.msi /qn /norestart'
{sqlserver_install()}Step 'manifest'
$vswhere = "${{env:ProgramFiles(x86)}}\\Microsoft Visual Studio\\Installer\\vswhere.exe"
$msb = $null
if (Test-Path $vswhere) {{
  $msb = & $vswhere -latest -products * -requires Microsoft.Component.MSBuild `
    -find MSBuild\\**\\Bin\\MSBuild.exe | Select-Object -First 1
}}
if (-not $msb) {{
  $msb = Get-ChildItem "${{env:ProgramFiles(x86)}}\\Microsoft Visual Studio", "$env:ProgramFiles\\Microsoft Visual Studio" `
    -Recurse -Filter MSBuild.exe -ErrorAction SilentlyContinue |
    Where-Object {{ $_.FullName -like '*\\Bin\\MSBuild.exe' }} | Select-Object -First 1 -ExpandProperty FullName
}}
if (-not $msb) {{
  # say why before failing: what the installer registered, and the end of its logs
  if (Test-Path $vswhere) {{
    & $vswhere -all -products * -format text | Select-String 'installationPath|isComplete|state|productId' |
      ForEach-Object {{ Write-Host "LMA-DIAG: vswhere $($_.Line)" }}
  }} else {{ Write-Host "LMA-DIAG: no vswhere.exe" }}
  Get-ChildItem $env:TEMP -Filter 'dd_*.log' -ErrorAction SilentlyContinue | Sort-Object LastWriteTime |
    Select-Object -Last 2 | ForEach-Object {{
      $log = $_.Name
      Get-Content $_.FullName -Tail 12 | ForEach-Object {{ Write-Host "LMA-DIAG: $log $_" }}
    }}
  throw "step manifest: MSBuild.exe not found after the Build Tools install"
}}
@{{ msbuild = (& $msb -version -nologo | Select-Object -Last 1); built = (Get-Date -Format o);
   nuget = (Get-Item C:\\lma\\tools\\nuget.exe).VersionInfo.FileVersion; sqlserver = $lmaSql }} |
  ConvertTo-Json | Set-Content C:\\lma\\golden.json
"""


def startup_script(*, bootstrap: bool) -> str:
    """Per-run startup (windows-startup-script-ps1). With the golden image it only makes
    sure sshd runs; without it, it installs the tools first (slow; see the runbook)."""
    tools = install_tools() if bootstrap else ""
    return f"""$ErrorActionPreference = 'Stop'
try {{
New-Item -ItemType Directory -Force -Path C:\\lma\\src, C:\\lma\\out, C:\\lma\\run | Out-Null
# No RDP inside the VM either (the firewall denies all ingress but SSH from the operator).
Set-ItemProperty 'HKLM:\\System\\CurrentControlSet\\Control\\Terminal Server' -Name fDenyTSConnections -Value 1
{tools}
if (-not (Get-Service sshd -ErrorAction SilentlyContinue)) {{
  Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0 | Out-Null
}}
Set-Service sshd -StartupType Automatic
Start-Service sshd
Write-Host '{READY}'
}} catch {{ Write-Host "LMA-STARTUP-FAILED: $_" }}
"""


def bake_script() -> str:
    """Golden image: install everything, then shut down (no GCESysprep, see below)."""
    return f"""$ErrorActionPreference = 'Stop'
try {{
{install_tools()}
Write-Host '{BAKE_DONE}'
# Plain shutdown, no GCESysprep: measured 8 Dec, GCESysprep did not shut the builder down
# within 30 min after these installs. Run VMs are single-use and never join a domain, and
# the GCE agent sets the host name and SSH users from metadata on each boot.
Stop-Computer -Force
}} catch {{ Write-Host "{BAKE_FAILED}: $_" }}
"""


_TOOLS_PS = r"""$ErrorActionPreference = 'Continue'
$out = 'C:\lma\out'
New-Item -ItemType Directory -Force -Path $out | Out-Null
# vswhere first; on the golden image it lists no MSBuild (measured 8 Dec), so search the
# install folders as well. A tool that is not found stays $null and the job records rc 127.
function Find-Tool($pattern, $filter, $like) {
  $vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
  $hit = $null
  if (Test-Path $vswhere) { $hit = & $vswhere -latest -products * -find $pattern | Select-Object -First 1 }
  if (-not $hit) {
    $hit = Get-ChildItem "${env:ProgramFiles(x86)}\Microsoft Visual Studio", "$env:ProgramFiles\Microsoft Visual Studio" `
      -Recurse -Filter $filter -ErrorAction SilentlyContinue |
      Where-Object { $_.FullName -like $like } | Select-Object -First 1 -ExpandProperty FullName
  }
  return $hit
}
$msbuild = Find-Tool 'MSBuild\**\Bin\MSBuild.exe' 'MSBuild.exe' '*\Bin\MSBuild.exe'
$vstest = Find-Tool '**\vstest.console.exe' 'vstest.console.exe' '*\vstest.console.exe'
"""

TOOL_MISSING_RC = 127


def build_job(
    solution: str,
    configuration: str = "Release",
    *,
    targets: list[str] | None = None,
    package_restore: dict[str, bool] | None = None,
) -> str:
    """nuget restore + MSBuild; logs (UTF-8), exit codes and the list of assemblies the
    build wrote land in C:\\lma\\out. No MSBuild = rc 127, never a stale 0.

    targets: what MSBuild builds (default: the solution). package_restore: legacy projects
    with PackageReference items -> MSBuild /t:Restore; True forces the PackageReference
    style because a packages.config sits beside the project (measured on eShop, 8 Dec)."""
    sln = ps_quote(win_path(solution))
    builds = ", ".join(ps_quote(win_path(x)) for x in (targets or [solution]))
    restores = "\n".join(
        f"& $msbuild {ps_quote(win_path(proj))} /t:Restore "
        + ("/p:RestoreProjectStyle=PackageReference " if force else "")
        + '/nologo /v:m /nr:false 2>&1 | Out-File -Append -Encoding utf8 "$out\\restore.log"\n'
        "if ($LASTEXITCODE -ne 0) { $restoreRc = $LASTEXITCODE }"
        for proj, force in sorted((package_restore or {}).items())
    )
    return (
        _TOOLS_PS
        + f"""$sln = {sln}
$started = Get-Date
& C:\\lma\\tools\\nuget.exe restore $sln -NonInteractive 2>&1 | Out-File -Encoding utf8 "$out\\restore.log"
$restoreRc = $LASTEXITCODE
if (-not $msbuild) {{
  Set-Content "$out\\restore.rc" $restoreRc
  Set-Content "$out\\build.rc" {TOOL_MISSING_RC}
  'MSBuild.exe not found on the host' | Out-File -Encoding utf8 "$out\\build.log"
  exit {TOOL_MISSING_RC}
}}
{restores}
Set-Content "$out\\restore.rc" $restoreRc
$rc = 0
'' | Out-File -Encoding utf8 "$out\\build.log"
foreach ($target in @({builds})) {{
  $global:LASTEXITCODE = {TOOL_MISSING_RC}
  & $msbuild $target /p:Configuration={configuration} /m /nologo /v:m /nr:false 2>&1 |
    Out-File -Append -Encoding utf8 "$out\\build.log"
  if ($LASTEXITCODE -ne 0 -and $rc -eq 0) {{ $rc = $LASTEXITCODE }}
}}
Set-Content "$out\\build.rc" $rc
Get-ChildItem -Recurse -File -Path C:\\lma\\src -Include *.dll, *.exe -ErrorAction SilentlyContinue |
  Where-Object {{ $_.LastWriteTime -ge $started -and $_.FullName -match '\\\\(bin|obj)\\\\' -and
                 $_.FullName -notmatch '\\\\packages\\\\' }} |
  ForEach-Object {{ $_.FullName }} | Sort-Object | Out-File -Encoding utf8 "$out\\build.outputs"
& $msbuild -version -nologo 2>&1 | Select-Object -Last 1 | Out-File -Encoding utf8 "$out\\msbuild.version"
exit $rc
"""
    )


def trx_name(name: str) -> str:
    return re.sub(r"[^\w.-]", "_", name)


ADAPTER_MISSING_RC = 126
ADAPTERS_DIR = "C:\\lma\\adapters"  # outside the pushed source
_PKG = re.compile(r"^[\w.\-]{1,100}$")
# an adapter package ships one build per runtime: only a .NET Framework one is loaded
_NOT_NETFX = r"\\(netcoreapp|netstandard|net\d+\.\d|uap)[^\\]*\\"


def tests_job(
    tests: dict[str, tuple[str, str]], adapters: dict[str, tuple[str, str]] | None = None
) -> str:
    """vstest.console per test project: name -> (repo-relative project folder, assembly).
    The assembly is looked up under the project's bin folder (Release first). One TRX each;
    a missing assembly is recorded as rc 404, never skipped silently. `adapters`: name ->
    (package id, version) installed under C:\\lma\\adapters and passed to vstest; rc 126
    when the package holds no .NET Framework adapter."""
    lines = []
    for name, (folder, assembly) in sorted(tests.items()):
        safe = trx_name(name)
        dll = ps_quote(f"{assembly}.dll")
        bin_dir = ps_quote(win_path(folder) + "\\bin")
        install = "$adapterArgs = @(); $adapterOk = $true\n"
        pkg = (adapters or {}).get(name)
        if pkg:
            pid, version = pkg
            if not (_PKG.match(pid) and _PKG.match(version)):
                raise ValueError(f"unsafe adapter package for the Windows host: {pkg!r}")
            pdir = ps_quote(f"{ADAPTERS_DIR}\\{pid}.{version}")
            install += (
                f"& C:\\lma\\tools\\nuget.exe install {ps_quote(pid)} -Version "
                f"{ps_quote(version)} -OutputDirectory {ps_quote(ADAPTERS_DIR)} -NonInteractive "
                f'-DependencyVersion Ignore 2>&1 | Out-File -Encoding utf8 "$out\\adapter-{safe}.log"\n'
                f"$ad = Get-ChildItem -Recurse -File -Path {pdir} -Filter '*TestAdapter.dll' "
                "-ErrorAction SilentlyContinue |\n"
                f"  Where-Object {{ $_.FullName -notmatch {ps_quote(_NOT_NETFX)} }} | "
                "Select-Object -First 1\n"
                "if ($ad) { $adapterArgs = @('/TestAdapterPath:' + $ad.DirectoryName) } "
                "else { $adapterOk = $false }\n"
            )
        lines.append(
            install + f"$dll = Get-ChildItem -Recurse -File -Path {bin_dir} "
            f"-Filter {dll} -ErrorAction SilentlyContinue | Sort-Object "
            "{ $_.FullName -notmatch '\\\\Release\\\\' } | Select-Object -First 1\n"
            f'if (-not $dll) {{ Set-Content "$out\\test-{safe}.rc" 404 }}\n'
            f'elseif (-not $vstest) {{ Set-Content "$out\\test-{safe}.rc" {TOOL_MISSING_RC} }}\n'
            f'elseif (-not $adapterOk) {{ Set-Content "$out\\test-{safe}.rc" '
            f"{ADAPTER_MISSING_RC} }} else {{\n"
            f"  & $vstest $dll.FullName @adapterArgs /Logger:'trx;LogFileName={safe}.trx' "
            f'/ResultsDirectory:"$out\\trx" 2>&1 | Out-File -Encoding utf8 "$out\\test-{safe}.log"\n'
            f'  Set-Content "$out\\test-{safe}.rc" $LASTEXITCODE }}'
        )
    return _TOOLS_PS + "\n".join(lines) + "\nexit 0\n"


_DB_NAME = re.compile(r"^[\w.\-]{1,100}$")

# Connection strings in the Web.config COPY are pointed at SQL Server on the VM: same
# database name, Windows authentication; credentials and file attachments are dropped. Only
# names are written to the outputs, never a connection string (it may hold a password).
_SERVE_DB_PS = r"""
$dbs = [ordered]@{}; $dbNotes = @()
function Rewrite-Sql($text, $fallback) {
  $b = New-Object System.Data.Common.DbConnectionStringBuilder
  $b.set_ConnectionString($text)
  $name = $null
  foreach ($k in 'Initial Catalog', 'Database') { if ($b.ContainsKey($k)) { $name = [string]$b[$k] } }
  if (-not $name -and $b.ContainsKey('AttachDbFilename')) {
    $name = [IO.Path]::GetFileNameWithoutExtension([string]$b['AttachDbFilename'])
  }
  if (-not $name) { $name = $fallback }
  $name = $name -replace '[^\w.\-]', '_'
  $n = New-Object System.Data.Common.DbConnectionStringBuilder
  $n['Data Source'] = '__INSTANCE__'; $n['Initial Catalog'] = $name; $n['Integrated Security'] = 'True'
  if ($b.ContainsKey('MultipleActiveResultSets')) { $n['MultipleActiveResultSets'] = $b['MultipleActiveResultSets'] }
  return @($n.ConnectionString, $name)
}
$cs = $cfg.configuration.connectionStrings
if ($cs -and $cs.configSource) { $dbNotes += "connectionStrings are in $($cs.configSource): not rewritten" }
foreach ($a in @($cs.add)) {
  if (-not $a) { continue }
  $prov = [string]$a.providerName
  if ($prov -eq 'System.Data.EntityClient') {
    $o = New-Object System.Data.Common.DbConnectionStringBuilder
    $o.set_ConnectionString($a.connectionString)
    if ([string]$o['provider'] -ne 'System.Data.SqlClient') { $dbNotes += "$($a.name): provider $($o['provider']) left as is"; continue }
    $r = Rewrite-Sql ([string]$o['provider connection string']) $a.name
    $o['provider connection string'] = $r[0]; $a.connectionString = $o.ConnectionString
  } elseif ($prov -eq '' -or $prov -eq 'System.Data.SqlClient') {
    $r = Rewrite-Sql $a.connectionString $a.name; $a.connectionString = $r[0]
  } else { $dbNotes += "$($a.name): provider $prov left as is"; continue }
  $dbs[$a.name] = $r[1]
}
""".replace("__INSTANCE__", SQL_INSTANCE)

_SQL_PS = r"""
function Sql-Rows($db, $sql) {
  $c = New-Object System.Data.SqlClient.SqlConnection "Server=__INSTANCE__;Database=$db;Integrated Security=true;Connect Timeout=60"
  $c.Open()
  try {
    $q = $c.CreateCommand(); $q.CommandText = $sql; $q.CommandTimeout = 300
    $t = New-Object System.Data.DataTable; $t.Load($q.ExecuteReader()); return ,$t
  } finally { $c.Close() }
}
""".replace("__INSTANCE__", SQL_INSTANCE)

# The app pool's own account may create its databases (EF initialisers do) and owns any
# database that already exists under one of the names. The VM is single-use.
_GRANT_PS = r"""
$login = 'IIS APPPOOL\lma'
Sql-Rows 'master' "IF SUSER_ID(N'$login') IS NULL CREATE LOGIN [$login] FROM WINDOWS; ALTER SERVER ROLE dbcreator ADD MEMBER [$login]; SELECT 1 AS ok" | Out-Null
foreach ($d in $dbs.Values) {
  Sql-Rows 'master' "IF DB_ID(N'$d') IS NOT NULL EXEC('USE [$d]; IF USER_ID(N''$login'') IS NULL CREATE USER [$login] FOR LOGIN [$login]; ALTER ROLE db_owner ADD MEMBER [$login]'); SELECT 1 AS ok" | Out-Null
}
@{ databases = $dbs; notes = $dbNotes } | ConvertTo-Json -Depth 4 | Out-File -Encoding utf8 "$out\serve.databases"
"""


SQL_PORT = 1433
_LOGIN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,60}$")
_PASSWORD = re.compile(r"^[A-Za-z0-9]{16,128}$")


def sql_login_job(databases: list[str], login: str, password: str) -> str:
    """A SQL login for this run (Mode B's case driver and the migrated app connect over
    the tunnel, where Windows authentication is not available): mixed mode on, the login
    created, db_owner on the app's databases and nothing else. A database that does not
    exist is named in sql.login and the job fails. The script deletes itself: it holds
    the password."""
    bad = [d for d in databases if not _DB_NAME.match(d)]
    if bad or not _LOGIN.match(login) or not _PASSWORD.match(password):
        raise ValueError(f"unsafe database, login or password for the SQL login: {bad or login}")
    names = ", ".join(ps_quote(d) for d in databases)
    # names, login and password are checked above (letters, digits, _ . - only)
    return (
        "$ErrorActionPreference = 'Stop'\n$out = 'C:\\lma\\out'\n"
        "New-Item -ItemType Directory -Force -Path $out | Out-Null\n"
        + _SQL_PS
        + f"$login = '{login}'; $pw = '{password}'; $missing = @()\ntry {{"
        + r"""
  $only = (Sql-Rows 'master' "SELECT CAST(SERVERPROPERTY('IsIntegratedSecurityOnly') AS int) AS m").Rows[0].m
  if ($only -eq 1) {
    Sql-Rows 'master' "EXEC xp_instance_regwrite N'HKEY_LOCAL_MACHINE', N'Software\Microsoft\MSSQLServer\MSSQLServer', N'LoginMode', REG_DWORD, 2; SELECT 1 AS ok" | Out-Null
    Restart-Service MSSQLSERVER -Force
    $up = $false
    for ($i = 0; $i -lt 45 -and -not $up; $i++) {
      try { Sql-Rows 'master' 'SELECT 1 AS ok' | Out-Null; $up = $true } catch { Start-Sleep 2 }
    }
    if (-not $up) { throw 'SQL Server did not come back after the restart' }
    Import-Module WebAdministration
    if (Test-Path IIS:\AppPools\lma) { Restart-WebAppPool -Name lma }
  }
  Sql-Rows 'master' "IF SUSER_ID(N'$login') IS NOT NULL DROP LOGIN [$login]; CREATE LOGIN [$login] WITH PASSWORD = N'$pw', CHECK_POLICY = OFF; SELECT 1 AS ok" | Out-Null
"""
        + f"  foreach ($d in @({names})) {{"
        + r"""
    $id = (Sql-Rows 'master' "SELECT DB_ID(N'$d') AS id").Rows[0].id
    if ($id -is [DBNull]) { $missing += $d; continue }
    Sql-Rows $d "IF USER_ID(N'$login') IS NULL CREATE USER [$login] FOR LOGIN [$login]; ALTER ROLE db_owner ADD MEMBER [$login]; SELECT 1 AS ok" | Out-Null
  }
} finally {
  Set-Content "$out\sql.login" ($missing -join ',')
  Remove-Item -Force $PSCommandPath -ErrorAction SilentlyContinue
}
if ($missing.Count) { exit 3 }
exit 0
"""
    )


def db_snapshot_job(databases: list[str], name: str = "db") -> str:
    """Tables, row counts and a per-table checksum of each database -> <name>.snapshot.json.
    The checksum (CHECKSUM_AGG over BINARY_CHECKSUM) shows that rows changed; it is not a
    row-by-row diff and skips columns SQL Server cannot checksum (text, xml, image)."""
    bad = [d for d in databases if not _DB_NAME.match(d)]
    if bad or not _DB_NAME.match(name):
        raise ValueError(f"unsafe database or snapshot name: {bad or name}")
    names = ", ".join(ps_quote(d) for d in databases)
    # names are checked against _DB_NAME above and quoted for PowerShell
    return (
        "$ErrorActionPreference = 'Stop'\n"  # noqa: S608
        + _SQL_PS
        + f"$snap = [ordered]@{{}}\nforeach ($db in @({names})) {{"
        + r"""
  $id = (Sql-Rows 'master' "SELECT DB_ID(N'$db') AS id").Rows[0].id
  if ($id -is [DBNull]) { $snap[$db] = [ordered]@{ exists = $false; tables = @{} }; continue }
  $tables = [ordered]@{}
  $list = Sql-Rows $db "SELECT s.name AS s, t.name AS t FROM sys.tables t JOIN sys.schemas s ON s.schema_id = t.schema_id WHERE t.is_ms_shipped = 0 ORDER BY s.name, t.name"
  foreach ($r in $list.Rows) {
    $full = "[$($r.s)].[$($r.t)]"
    $n = (Sql-Rows $db "SELECT COUNT_BIG(*) AS n FROM $full").Rows[0].n
    $sum = $null
    try {
      $v = (Sql-Rows $db "SELECT CHECKSUM_AGG(BINARY_CHECKSUM(*)) AS c FROM $full").Rows[0].c
      if ($v -isnot [DBNull]) { $sum = [long]$v }
    } catch { $sum = 'unavailable' }
    $tables["$($r.s).$($r.t)"] = [ordered]@{ rows = [long]$n; checksum = $sum }
  }
  $snap[$db] = [ordered]@{ exists = $true; tables = $tables }
}
New-Item -ItemType Directory -Force -Path C:\lma\out | Out-Null
"""
        + f"$snap | ConvertTo-Json -Depth 6 | Out-File -Encoding utf8 C:\\lma\\out\\{name}.snapshot.json\nexit 0\n"
    )


def serve_job(
    project_dir: str, settings: dict[str, str], port: int = SITE_PORT, *, database: bool = False
) -> str:
    """The built web project under IIS on 127.0.0.1:<port>. appSettings overrides (e.g. the
    app's own mock-data switch) go into a copy of Web.config, never the source. With
    `database`, the copy's SQL Server connection strings point at SQL Server on the VM."""
    rewrite = _SERVE_DB_PS if database else ""
    grant = (_SQL_PS + _GRANT_PS) if database else ""
    site = "C:\\lma\\site"
    sets = "\n".join(
        f"Set-AppSetting $cfg {ps_quote(k)} {ps_quote(v)}" for k, v in sorted(settings.items())
    )
    return f"""$ErrorActionPreference = 'Stop'
Import-Module WebAdministration
$out = 'C:\\lma\\out'
New-Item -ItemType Directory -Force -Path $out | Out-Null
if (Test-Path {site}) {{ Remove-Item -Recurse -Force {site} }}
Copy-Item -Recurse {ps_quote(win_path(project_dir))} {site}
function Set-AppSetting($cfg, $k, $v) {{
  $node = $cfg.configuration.appSettings.add | Where-Object {{ $_.key -eq $k }}
  if ($node) {{ $node.value = $v }} else {{
    $n = $cfg.CreateElement('add'); $n.SetAttribute('key', $k); $n.SetAttribute('value', $v)
    $cfg.configuration.appSettings.AppendChild($n) | Out-Null }}
}}
[xml]$cfg = Get-Content {site}\\Web.config
{sets}
{rewrite}
$cfg.Save('{site}\\Web.config')
if (Get-Website -Name lma) {{ Remove-Website -Name lma }}
if (Test-Path IIS:\\AppPools\\lma) {{ Remove-WebAppPool -Name lma }}
New-WebAppPool -Name lma | Out-Null
{grant}
Set-ItemProperty IIS:\\AppPools\\lma -Name managedRuntimeVersion -Value v4.0
New-Website -Name lma -PhysicalPath {site} -IPAddress 127.0.0.1 -Port {port} -ApplicationPool lma | Out-Null
Start-Website -Name lma
$code = 0
for ($i = 0; $i -lt 30 -and $code -eq 0; $i++) {{
  try {{ $code = (Invoke-WebRequest "http://127.0.0.1:{port}/" -UseBasicParsing -TimeoutSec 60).StatusCode }}
  catch {{ if ($_.Exception.Response) {{ $code = [int]$_.Exception.Response.StatusCode }} else {{ Start-Sleep 5 }} }}
}}
Set-Content "$out\\serve.status" $code
Set-Content "$out\\serve.host" $env:COMPUTERNAME
if ($code -ge 500 -or $code -eq 0) {{ exit 1 }}
exit 0
"""
