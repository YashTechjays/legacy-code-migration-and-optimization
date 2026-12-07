// Semantic mode (`lma-roslyn --plan`, plan JSON on stdin): one compilation PER PROJECT with
// real references (.NET Framework reference assemblies baked into the image, the project's
// restored NuGet DLLs and binary references, and its project references), as listed by the
// Python side, which parses .sln / .csproj / packages.config. No MSBuild, no build, no network.
//
// Out: per project, the external types each type and method references (for triage), how
// many names bound, and every invocation with the method it resolves to (for graph
// verification). Type names are metadata names (System.Collections.Generic.List`1).
// Methods and in-source invocation targets are per overload: "Ns.Type::Method(int,string)",
// the same id the syntax scan (Program.cs) gives the graph's Function nodes.
using System.Reflection.Metadata;
using System.Text.Json;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;

sealed record RefPlan(string path, string origin, string? package);

sealed record ProjectPlan(
    string name, string path, List<string> files, List<RefPlan> references,
    List<string> project_refs, List<string> defines);

sealed record Plan(int version, string root, string refs_dir, string framework, List<ProjectPlan> projects);

sealed record ExtInfo(string assembly, string origin, string? package, bool? net10);

static class Semantic
{
    const int PlanVersion = 1;  // the plan read on stdin
    const int ProtocolVersion = 2;  // the output; 2: methods and call targets carry the overload signature
    static readonly JsonSerializerOptions Opts = new() { PropertyNameCaseInsensitive = true };

    public static int Run(TextReader input, Stream output)
    {
        var plan = JsonSerializer.Deserialize<Plan>(input.ReadToEnd(), Opts);
        if (plan is null || plan.version != PlanVersion)
        {
            Console.Error.WriteLine($"plan protocol {plan?.version}, expected {PlanVersion}");
            return 2;
        }
        var fwDir = Path.Combine(plan.refs_dir, plan.framework);
        if (!Directory.Exists(fwDir))
        {
            Console.Error.WriteLine($"no reference assemblies for {plan.framework} in {plan.refs_dir}");
            return 2;
        }
        var origins = new Dictionary<MetadataReference, (string Origin, string? Package)>();
        var framework = Dlls(fwDir).Select(p =>
        {
            var r = (MetadataReference)MetadataReference.CreateFromFile(p);
            origins[r] = ("framework", null);
            return r;
        }).ToList();
        var probe = new Net10Probe(Path.Combine(plan.refs_dir, "net10"));

        var byName = plan.projects.ToDictionary(p => p.name, StringComparer.Ordinal);
        var compilations = new Dictionary<string, CSharpCompilation>(StringComparer.Ordinal);
        var trees = new Dictionary<string, SyntaxTree>(StringComparer.Ordinal);
        var external = new SortedDictionary<string, ExtInfo>(StringComparer.Ordinal);
        var projects = new List<object>();

        foreach (var p in TopoOrder(plan.projects))
        {
            var parse = new CSharpParseOptions(LanguageVersion.Latest, preprocessorSymbols: p.defines);
            var defs = string.Join(";", p.defines);
            var missingFiles = new List<string>();
            var ptrees = new List<SyntaxTree>();
            foreach (var f in p.files.Distinct().OrderBy(f => f, StringComparer.Ordinal))
            {
                var full = Path.Combine(plan.root, f);
                if (!File.Exists(full)) { missingFiles.Add(f); continue; }
                var key = f + "|" + defs;
                if (!trees.TryGetValue(key, out var tree))
                    trees[key] = tree = CSharpSyntaxTree.ParseText(File.ReadAllText(full), parse, path: f);
                ptrees.Add(tree);
            }
            var refs = new List<MetadataReference>(framework);
            var missingRefs = new List<string>();
            foreach (var r in p.references)
            {
                if (!File.Exists(r.path)) { missingRefs.Add(r.path); continue; }
                if (!IsAssembly(r.path)) continue;
                var mr = MetadataReference.CreateFromFile(r.path);
                origins[mr] = (r.origin, r.package);
                refs.Add(mr);
            }
            var missingProjects = new List<string>();
            foreach (var pr in p.project_refs)
            {
                if (compilations.TryGetValue(pr, out var other)) refs.Add(other.ToMetadataReference());
                else missingProjects.Add(pr);
            }
            var comp = CSharpCompilation.Create(p.name, ptrees, refs,
                new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary, allowUnsafe: true)
                    // csc on .NET Framework unifies retargetable portable references
                    // (mscorlib 2.0.5.0, Retargetable=Yes) with the 4.x framework; the
                    // default comparer does not, and every PCL type then fails with CS0012.
                    .WithAssemblyIdentityComparer(DesktopAssemblyIdentityComparer.Default));
            compilations[p.name] = comp;
            projects.Add(Analyze(p, comp, ptrees, origins, probe, external, missingFiles, missingRefs, missingProjects));
        }
        var result = new { version = ProtocolVersion, mode = "semantic", framework = plan.framework, projects, external };
        JsonSerializer.Serialize(output, result);
        return 0;
    }

    // Managed assemblies only: reference folders and packages also ship native DLLs.
    static IEnumerable<string> Dlls(string dir) =>
        Directory.EnumerateFiles(dir, "*.dll", SearchOption.AllDirectories)
            .Where(IsAssembly).OrderBy(p => p, StringComparer.Ordinal);

    static bool IsAssembly(string path)
    {
        try
        {
            using var pe = new System.Reflection.PortableExecutable.PEReader(File.OpenRead(path));
            return pe.HasMetadata && pe.GetMetadataReader().IsAssembly;
        }
        catch (Exception e) when (e is IOException or BadImageFormatException or InvalidOperationException)
        {
            return false;
        }
    }

    // Referenced projects first; a cycle (invalid in MSBuild) falls back to name order.
    static List<ProjectPlan> TopoOrder(List<ProjectPlan> projects)
    {
        var names = projects.Select(p => p.name).ToHashSet(StringComparer.Ordinal);
        var done = new HashSet<string>(StringComparer.Ordinal);
        var order = new List<ProjectPlan>();
        var pending = projects.OrderBy(p => p.name, StringComparer.Ordinal).ToList();
        while (pending.Count > 0)
        {
            var ready = pending.FirstOrDefault(p => p.project_refs.All(r => done.Contains(r) || !names.Contains(r)))
                        ?? pending[0];
            order.Add(ready);
            done.Add(ready.name);
            pending.Remove(ready);
        }
        return order;
    }

    static object Analyze(ProjectPlan p, CSharpCompilation comp, List<SyntaxTree> trees,
        Dictionary<MetadataReference, (string Origin, string? Package)> origins, Net10Probe probe,
        SortedDictionary<string, ExtInfo> external, List<string> missingFiles, List<string> missingRefs,
        List<string> missingProjects)
    {
        var counter = new BindCounter();
        var types = new List<object>();
        var invocations = new List<object>();
        foreach (var tree in trees)
        {
            var model = comp.GetSemanticModel(tree);
            foreach (var t in tree.GetRoot().DescendantNodes().OfType<TypeDeclarationSyntax>())
            {
                var symbol = model.GetDeclaredSymbol(t);
                var ns = symbol?.ContainingNamespace is { IsGlobalNamespace: false } n ? n.ToDisplayString() : "";
                var containing = symbol?.ContainingType?.Name;
                var name = containing is null ? t.Identifier.ValueText : $"{containing}.{t.Identifier.ValueText}";
                var qtype = ns == "" ? name : $"{ns}.{name}";
                var declExt = new SortedSet<string>(StringComparer.Ordinal);
                var memberExt = new SortedSet<string>(StringComparer.Ordinal);
                if (t.BaseList is not null) Collect(t.BaseList, model, comp, declExt, counter);
                foreach (var al in t.AttributeLists) Collect(al, model, comp, declExt, counter);
                var methods = new List<object>();
                foreach (var member in t.Members)
                {
                    if (member is BaseTypeDeclarationSyntax or DelegateDeclarationSyntax) continue;
                    var mname = member is BaseMethodDeclarationSyntax bm ? Extractor.MemberName(bm) : "";
                    if (member is not BaseMethodDeclarationSyntax m || mname == "")
                    {
                        Collect(member, model, comp, memberExt, counter);
                        continue;
                    }
                    var mext = new SortedSet<string>(StringComparer.Ordinal);
                    Collect(m, model, comp, mext, counter);
                    var sig = model.GetDeclaredSymbol(m) is IMethodSymbol ds ? Extractor.Signature(ds) : $"{mname}(?)";
                    methods.Add(new { name = mname, signature = sig, line_start = Line(m), line_end = EndLine(m), ext = mext.ToList() });
                    SyntaxNode? body = (SyntaxNode?)m.Body ?? m.ExpressionBody;
                    if (body is null) continue;
                    foreach (var inv in body.DescendantNodes().OfType<InvocationExpressionSyntax>())
                        invocations.Add(Invocation(inv, model, $"{qtype}::{sig}", tree.FilePath));
                }
                types.Add(new
                {
                    name = qtype, path = tree.FilePath, line_start = Line(t), line_end = EndLine(t),
                    decl_ext = declExt.ToList(), member_ext = memberExt.ToList(), methods,
                });
            }
        }
        foreach (var full in counter.Seen.Keys) Register(full, comp, origins, probe, external, counter);
        var errors = comp.GetDiagnostics().Where(d => d.Severity == DiagnosticSeverity.Error).ToList();
        return new
        {
            name = p.name,
            path = p.path,
            files = trees.Count,
            missing_files = missingFiles,
            missing_references = missingRefs,
            missing_project_refs = missingProjects,
            bound = counter.Bound,
            unbound = counter.Unbound,
            errors = errors.Count,
            error_ids = errors.GroupBy(d => d.Id).OrderByDescending(g => g.Count()).ThenBy(g => g.Key, StringComparer.Ordinal)
                .Take(10).ToDictionary(g => g.Key, g => g.Count()),
            error_samples = errors.GroupBy(d => d.Id).OrderBy(g => g.Key, StringComparer.Ordinal)
                .Take(10).ToDictionary(g => g.Key, g => g.First().GetMessage()),
            types,
            invocations,
        };
    }

    static object Invocation(InvocationExpressionSyntax inv, SemanticModel model, string caller, string path)
    {
        var info = model.GetSymbolInfo(inv);
        string status;
        string? target = null, targetPath = null;
        if (info.Symbol is IMethodSymbol ms)
        {
            var def = (ms.ReducedFrom ?? ms).OriginalDefinition;
            if (def.DeclaringSyntaxReferences.Length > 0)
            {
                status = "src";
                target = Extractor.MethodId(def);  // the overload: "Ns.Type::M(int,string)"
                targetPath = def.DeclaringSyntaxReferences[0].SyntaxTree.FilePath;
            }
            else
            {
                status = "ext";
                target = $"{FullName(def.ContainingType)}::{def.Name}";
            }
        }
        else status = info.CandidateSymbols.Length > 0 ? "ambiguous" : "none";
        return new { caller, path, line = Line(inv), status, target, target_path = targetPath };
    }

    // Every name in `node`: bound or not, and the external (metadata) types it depends on.
    static void Collect(SyntaxNode node, SemanticModel model, CSharpCompilation comp, SortedSet<string> ext,
        BindCounter counter)
    {
        foreach (var n in node.DescendantNodesAndSelf().OfType<SimpleNameSyntax>())
        {
            if (n.Identifier.ValueText == "nameof" || IsCascade(n, model)) continue;
            var info = model.GetSymbolInfo(n);
            var s = info.Symbol ?? (info.CandidateSymbols.Length > 0 ? info.CandidateSymbols[0] : null);
            if (s is null)
            {
                // an implicitly declared name (lambda parameter in some forms, discard): not a dependency
                if (n.Parent is NameColonSyntax or NameEqualsSyntax) continue;
                counter.Unbound++;
                continue;
            }
            var type = TypeOf(s);
            if (type is null) { counter.Bound++; continue; }
            if (type.TypeKind == TypeKind.Error) { counter.Unbound++; continue; }
            counter.Bound++;
            if (type.IsAnonymousType || type.DeclaringSyntaxReferences.Length > 0) continue;
            var full = FullName(type);
            ext.Add(full);
            counter.Seen.TryAdd(full, type);
        }
    }

    // `Unknown.Member`: only the unknown root counts as unbound, not every name after it.
    static bool IsCascade(SimpleNameSyntax n, SemanticModel model)
    {
        ExpressionSyntax? receiver = n.Parent switch
        {
            MemberAccessExpressionSyntax ma when ma.Name == n => ma.Expression,
            _ => null,
        };
        if (receiver is not null)
        {
            var t = model.GetTypeInfo(receiver).Type;
            if (t is { TypeKind: TypeKind.Error or TypeKind.Dynamic }) return true;
            var rs = model.GetSymbolInfo(receiver);
            return t is null && rs.Symbol is null && rs.CandidateSymbols.Length == 0;
        }
        if (n.Parent is QualifiedNameSyntax q && q.Right == n)
            return model.GetSymbolInfo(q.Left).Symbol is null or ITypeSymbol { TypeKind: TypeKind.Error };
        return false;
    }

    static INamedTypeSymbol? TypeOf(ISymbol s) => s switch
    {
        IArrayTypeSymbol a => TypeOf(a.ElementType),
        IPointerTypeSymbol p => TypeOf(p.PointedAtType),
        ITypeParameterSymbol or IDynamicTypeSymbol => null,
        INamedTypeSymbol t => t.OriginalDefinition,
        IMethodSymbol m => (m.ReducedFrom ?? m).ContainingType?.OriginalDefinition,
        IPropertySymbol or IFieldSymbol or IEventSymbol => s.ContainingType?.OriginalDefinition,
        _ => null,
    };

    static string FullName(INamedTypeSymbol t)
    {
        var name = t.MetadataName;
        while (t.ContainingType is not null)
        {
            t = t.ContainingType;
            name = $"{t.MetadataName}+{name}";
        }
        return t.ContainingNamespace is { IsGlobalNamespace: false } n ? $"{n.ToDisplayString()}.{name}" : name;
    }

    static void Register(string full, CSharpCompilation comp,
        Dictionary<MetadataReference, (string Origin, string? Package)> origins, Net10Probe probe,
        SortedDictionary<string, ExtInfo> external, BindCounter counter)
    {
        if (external.ContainsKey(full) || !counter.Seen.TryGetValue(full, out var type)) return;
        var asm = type.ContainingAssembly;
        var mref = asm is null ? null : comp.GetMetadataReference(asm);
        var (origin, package) = mref is not null && origins.TryGetValue(mref, out var o) ? o : ("unknown", null);
        external[full] = new ExtInfo(asm?.Name ?? "", origin, package, probe.Has(full));
    }

    static int Line(SyntaxNode n) => n.GetLocation().GetLineSpan().StartLinePosition.Line + 1;
    static int EndLine(SyntaxNode n) => n.GetLocation().GetLineSpan().EndLinePosition.Line + 1;

    sealed class BindCounter
    {
        public int Bound;
        public int Unbound;
        public readonly Dictionary<string, INamedTypeSymbol> Seen = new(StringComparer.Ordinal);
    }

    // Is a public type with this metadata name in .NET 10 (Microsoft.NETCore.App.Ref +
    // Microsoft.WindowsDesktop.App.Ref)? null when the probe assemblies are not in the image.
    sealed class Net10Probe
    {
        readonly List<IAssemblySymbol> assemblies = new();
        readonly Dictionary<string, bool> cache = new(StringComparer.Ordinal);

        public Net10Probe(string dir)
        {
            if (!Directory.Exists(dir)) return;
            var refs = Dlls(dir).Select(p => (MetadataReference)MetadataReference.CreateFromFile(p)).ToList();
            var comp = CSharpCompilation.Create("net10-probe", references: refs);
            foreach (var r in refs)
                if (comp.GetAssemblyOrModuleSymbol(r) is IAssemblySymbol a) assemblies.Add(a);
        }

        public bool? Has(string metadataName)
        {
            if (assemblies.Count == 0) return null;
            if (!cache.TryGetValue(metadataName, out var has))
                cache[metadataName] = has = assemblies.Any(a =>
                    a.GetTypeByMetadataName(metadataName) is { DeclaredAccessibility: Accessibility.Public });
            return has;
        }
    }
}
