// lma YARP check: load a generated `ReverseProxy` config with the real YARP, put two stub
// backends behind it (legacy, migrated) and replay probe requests through the proxy.
// Usage: YarpCheck <config.json> <probes.json> <out.json>
// The cluster addresses in the config are replaced by the stubs (loopback only); routes,
// matches and order are used exactly as generated. Startup fails if YARP rejects the config.
using System.Net.Http;
using System.Text.Json;
using System.Text.Json.Nodes;

var (configPath, probesPath, outPath) = (args[0], args[1], args[2]);
var config = JsonNode.Parse(File.ReadAllText(configPath))!;
var clusters = config["ReverseProxy"]!["Clusters"]!.AsObject();
var ports = new Dictionary<string, int> { ["legacy"] = 5101, ["migrated"] = 5102 };
foreach (var (name, cluster) in clusters)
{
    var port = ports[name];
    cluster!["Destinations"] = new JsonObject
    {
        [name] = new JsonObject { ["Address"] = $"http://127.0.0.1:{port}/" },
    };
}
var patched = Path.Combine(Path.GetTempPath(), "yarp-config.json");
File.WriteAllText(patched, config.ToJsonString());

async Task<WebApplication> Stub(string name, int port)
{
    var b = WebApplication.CreateSlimBuilder();
    b.WebHost.UseUrls($"http://127.0.0.1:{port}");
    b.Logging.ClearProviders();
    var app = b.Build();
    app.Run(ctx =>
    {
        ctx.Response.Headers["X-Lma-Upstream"] = name;
        return ctx.Response.WriteAsync(name);
    });
    await app.StartAsync();
    return app;
}

var legacy = await Stub("legacy", 5101);
var migrated = await Stub("migrated", 5102);

WebApplication? proxy = null;
string? startError = null;
try
{
    var pb = WebApplication.CreateBuilder(new WebApplicationOptions { Args = Array.Empty<string>() });
    pb.Configuration.AddJsonFile(patched, optional: false);
    pb.WebHost.UseUrls("http://127.0.0.1:5100");
    pb.Logging.ClearProviders();
    pb.Services.AddReverseProxy().LoadFromConfig(pb.Configuration.GetSection("ReverseProxy"));
    proxy = pb.Build();
    proxy.MapReverseProxy();  // YARP validates the routes and clusters here
    await proxy.StartAsync();
}
catch (Exception e)
{
    startError = e.GetType().Name + ": " + e.Message;
}

var results = new JsonArray();
if (startError is null)
{
    var probes = JsonNode.Parse(File.ReadAllText(probesPath))!.AsArray();
    using var http = new HttpClient
    {
        BaseAddress = new Uri("http://127.0.0.1:5100"), Timeout = TimeSpan.FromSeconds(10),
    };
    foreach (var p in probes)
    {
        var req = new HttpRequestMessage(new HttpMethod((string)p!["method"]!), (string)p["path"]!);
        var row = new JsonObject
        {
            ["id"] = (string)p["id"]!, ["method"] = (string)p["method"]!,
            ["path"] = (string)p["path"]!,
        };
        try
        {
            var resp = await http.SendAsync(req);
            row["status"] = (int)resp.StatusCode;
            row["upstream"] = resp.Headers.TryGetValues("X-Lma-Upstream", out var v)
                ? v.First() : null;
        }
        catch (Exception e) { row["error"] = e.Message; }
        results.Add(row);
    }
}
var outDoc = new JsonObject
{
    ["yarp_loaded"] = startError is null,
    ["start_error"] = startError,
    ["routes"] = config["ReverseProxy"]!["Routes"]!.AsObject().Count,
    ["results"] = results,
};
File.WriteAllText(outPath, outDoc.ToJsonString(new JsonSerializerOptions { WriteIndented = true }));
try
{
    if (proxy is not null && startError is null) await proxy.StopAsync();
    await legacy.StopAsync();
    await migrated.StopAsync();
}
finally
{
    Environment.Exit(startError is null ? 0 : 3);  // never linger on host threads
}
return 0;
