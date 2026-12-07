// LMA Roslyn sidecar: C# source in (a read-only directory), facts out (JSON on stdout).
// Deterministic, no network, never writes to the source. The Python side
// (lma/adapters/dotnet) turns this JSON into the common IR.
//
// Per file: types (classes, interfaces, structs, records) with attributes and bases; per
// method: its signature (one entry per overload), attributes, calls resolved to the in-source
// overload the compiler binds, outbound HTTP calls, SQL-shaped strings (C# constants folded
// by Roslyn) and stored-procedure names.
// Protocol 2: methods carry `signature`; call targets are "Ns.Type::Method(T1,T2)" ids.
using System.Text.Json;
using System.Text.RegularExpressions;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;

const int ProtocolVersion = 2;

// Semantic mode: per-project compilations with real references (Semantic.cs)
if (args.Length > 0 && args[0] == "--plan")
    return Semantic.Run(Console.In, Console.OpenStandardOutput());

var root = Path.GetFullPath(args.Length > 0 ? args[0] : "/src");
var skipDirs = new HashSet<string>(StringComparer.OrdinalIgnoreCase) { "bin", "obj", ".git", "packages", "node_modules" };
// case-insensitive like MSBuild on Windows: Foo.CS is C# too
var enumeration = new EnumerationOptions { RecurseSubdirectories = true, MatchCasing = MatchCasing.CaseInsensitive };
var paths = Directory.EnumerateFiles(root, "*.cs", enumeration)
    .Select(p => Path.GetRelativePath(root, p).Replace('\\', '/'))
    .Where(rel => !rel.Split('/').Any(skipDirs.Contains))
    .OrderBy(rel => rel, StringComparer.Ordinal)
    .ToList();

var trees = paths
    .Select(rel => CSharpSyntaxTree.ParseText(File.ReadAllText(Path.Combine(root, rel)), path: rel))
    .ToList();
var compilation = CSharpCompilation.Create(
    "lma-scan", trees,
    new[] { MetadataReference.CreateFromFile(typeof(object).Assembly.Location) },
    new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary));

var output = new
{
    version = ProtocolVersion,
    files = trees.Select(t => Extractor.File(t, compilation.GetSemanticModel(t))).ToList(),
};
using var stdout = Console.OpenStandardOutput();
JsonSerializer.Serialize(stdout, output, new JsonSerializerOptions { WriteIndented = false });
return 0;

static class Extractor
{
    const string Placeholder = "__lma_var__"; // same token as lma.adapters.sql.PLACEHOLDER
    static readonly Regex SqlStart = new(@"^\s*\(?\s*(select|insert|update|delete|with|merge|exec|execute|call|replace)\b",
        RegexOptions.IgnoreCase | RegexOptions.Compiled);
    static readonly Regex Identifier = new(@"^[A-Za-z_][\w.\[\]]*$", RegexOptions.Compiled);
    static readonly HashSet<string> HttpMethods = new(StringComparer.Ordinal)
    {
        "GetAsync", "PostAsync", "PutAsync", "DeleteAsync", "PatchAsync", "GetStringAsync",
        "GetByteArrayAsync", "GetStreamAsync", "GetFromJsonAsync", "PostAsJsonAsync",
        "PutAsJsonAsync", "DownloadString", "DownloadStringTaskAsync", "UploadString",
        "UploadStringTaskAsync", "DownloadData", "UploadValues", "Create",
    };
    static readonly HashSet<string> CommandTypes = new(StringComparer.Ordinal)
    {
        "SqlCommand", "OleDbCommand", "OdbcCommand", "MySqlCommand", "OracleCommand", "NpgsqlCommand",
    };

    static int Line(SyntaxNode n) => n.GetLocation().GetLineSpan().StartLinePosition.Line + 1;
    static int EndLine(SyntaxNode n) => n.GetLocation().GetLineSpan().EndLinePosition.Line + 1;

    public static object File(SyntaxTree tree, SemanticModel model)
    {
        var root = tree.GetRoot();
        var types = root.DescendantNodes().OfType<TypeDeclarationSyntax>()
            .Select(t => Type(t, model)).ToList();
        // Entity Framework table mappings: builder.ToTable("X") on EntityTypeConfiguration<T>,
        // modelBuilder.Entity<T>().ToTable("X"), EF Core snapshots Entity("Ns.T", b => b.ToTable("X"))
        var efTables = new List<object>();
        foreach (var inv in root.DescendantNodes().OfType<InvocationExpressionSyntax>())
        {
            if (inv.Expression is not MemberAccessExpressionSyntax { Name.Identifier.ValueText: "ToTable" } ma
                || inv.ArgumentList.Arguments.Count == 0) continue;
            var entity = EntityOf(ma.Expression, model);
            var (table, literal) = StringValue(inv.ArgumentList.Arguments[0].Expression, model);
            if (entity is not null && table is not null && literal)
                efTables.Add(new { entity, table, line = Line(inv) });
        }
        return new
        {
            path = tree.FilePath,
            lines = tree.GetText().Lines.Count,
            parse_errors = tree.GetDiagnostics().Count(d => d.Severity == DiagnosticSeverity.Error),
            types,
            ef_tables = efTables,
        };
    }

    static object Type(TypeDeclarationSyntax t, SemanticModel model)
    {
        var symbol = model.GetDeclaredSymbol(t);
        var ns = symbol?.ContainingNamespace is { IsGlobalNamespace: false } n ? n.ToDisplayString() : "";
        var containing = symbol?.ContainingType?.Name;
        var name = containing is null ? t.Identifier.ValueText : $"{containing}.{t.Identifier.ValueText}";
        var members = t.Members.OfType<BaseMethodDeclarationSyntax>()
            .Select(m => Method(m, model)).Where(m => m is not null).ToList();
        return new
        {
            name,
            @namespace = ns,
            kind = t switch
            {
                InterfaceDeclarationSyntax => "interface",
                StructDeclarationSyntax => "struct",
                RecordDeclarationSyntax => "record",
                _ => "class",
            },
            line_start = Line(t),
            line_end = EndLine(t),
            bases = t.BaseList?.Types.Select(b => b.Type.ToString()).ToList() ?? new List<string>(),
            attributes = Attributes(t.AttributeLists, model),
            methods = members,
        };
    }

    static object? Method(BaseMethodDeclarationSyntax m, SemanticModel model)
    {
        string name = MemberName(m);
        if (name == "") return null;
        var declared = model.GetDeclaredSymbol(m) as IMethodSymbol;
        SyntaxNode? body = (SyntaxNode?)m.Body ?? m.ExpressionBody;
        var calls = new List<object>();
        var external = new SortedSet<string>(StringComparer.Ordinal);
        var http = new List<object>();
        var sql = new List<object>();
        var ef = new List<object>();
        if (body is not null)
        {
            foreach (var inv in body.DescendantNodes().OfType<InvocationExpressionSyntax>())
            {
                var called = inv.Expression switch
                {
                    MemberAccessExpressionSyntax ma => ma.Name.Identifier.ValueText,
                    IdentifierNameSyntax id => id.Identifier.ValueText,
                    GenericNameSyntax g => g.Identifier.ValueText,
                    _ => inv.Expression.ToString(),
                };
                var (binding, targets) = Targets(model.GetSymbolInfo(inv), inv.ArgumentList.Arguments.Count);
                if (targets.Count == 1)
                    calls.Add(new { target = (string?)targets[0], binding, candidates = new List<string>(), line = Line(inv) });
                else if (targets.Count > 1)  // overloads the compiler could not choose between
                    calls.Add(new { target = (string?)null, binding, candidates = targets, line = Line(inv) });
                else
                    external.Add(called);
                if (HttpMethods.Contains(called) && inv.ArgumentList.Arguments.Count > 0
                    && (called != "Create" || inv.Expression.ToString().EndsWith("WebRequest.Create")))
                {
                    var (url, literal) = StringValue(inv.ArgumentList.Arguments[0].Expression, model);
                    if (url is not null)
                        http.Add(new { method = Verb(called), url, literal, line = Line(inv) });
                }
            }
            foreach (var oc in body.DescendantNodes().OfType<BaseObjectCreationExpressionSyntax>())
            {
                var type = oc is ObjectCreationExpressionSyntax o ? o.Type.ToString().Split('.').Last() : "";
                var first = oc.ArgumentList?.Arguments.FirstOrDefault();
                if (!CommandTypes.Contains(type) || first is null) continue;
                var (text, literal) = StringValue(first.Expression, model);
                if (text is not null && literal && Identifier.IsMatch(text.Trim()) && !SqlStart.IsMatch(text))
                    sql.Add(new { text = $"EXEC {text.Trim()}", literal, line = Line(oc) });
            }
            // Entity Framework: db.Orders.Where(...) reads; db.Orders.Add/Remove(...) writes;
            // db.Entry(order).State = EntityState.Modified writes the entity's table
            foreach (var ma in body.DescendantNodes().OfType<MemberAccessExpressionSyntax>())
            {
                if (model.GetSymbolInfo(ma).Symbol is not IPropertySymbol prop) continue;
                var entity = DbSetEntity(prop);
                if (entity is null) continue;
                var write = ma.Parent is MemberAccessExpressionSyntax outer && outer.Expression == ma
                    && outer.Parent is InvocationExpressionSyntax
                    && EfWriteOps.Contains(outer.Name.Identifier.ValueText);
                ef.Add(new { entity, set = prop.Name, access = write ? "W" : "R", line = Line(ma) });
            }
            foreach (var asg in body.DescendantNodes().OfType<AssignmentExpressionSyntax>())
            {
                if (asg.Left is MemberAccessExpressionSyntax { Name.Identifier.ValueText: "State" } st
                    && st.Expression is InvocationExpressionSyntax
                    {
                        Expression: MemberAccessExpressionSyntax { Name.Identifier.ValueText: "Entry" },
                        ArgumentList.Arguments.Count: 1,
                    } entry)
                {
                    var arg = entry.ArgumentList.Arguments[0].Expression;
                    var t = model.GetTypeInfo(arg).Type;
                    var entity = t is not null && t.TypeKind != TypeKind.Error ? t.Name : EntityOfValue(arg, model);
                    if (entity is not null)
                        ef.Add(new { entity, set = "", access = "W", line = Line(asg) });
                }
            }
            foreach (var expr in body.DescendantNodes().OfType<ExpressionSyntax>())
            {
                if (!IsStringRoot(expr)) continue;
                var (text, literal) = StringValue(expr, model);
                if (text is not null && SqlStart.IsMatch(text))
                    sql.Add(new { text, literal, line = Line(expr) });
            }
        }
        return new
        {
            name,
            signature = declared is null ? $"{name}(?)" : Signature(declared),
            line_start = Line(m),
            line_end = EndLine(m),
            is_public = m.Modifiers.Any(SyntaxKind.PublicKeyword),
            is_static = m.Modifiers.Any(SyntaxKind.StaticKeyword),
            attributes = Attributes(m.AttributeLists, model),
            parameters = m.ParameterList.Parameters.Select(p => p.Identifier.ValueText).ToList(),
            calls,
            external_calls = external.ToList(),
            http,
            sql,
            ef,
        };
    }

    static readonly HashSet<string> DbSetTypes = new(StringComparer.Ordinal) { "DbSet", "IDbSet" };
    static readonly HashSet<string> EfWriteOps = new(StringComparer.Ordinal)
    {
        "Add", "AddRange", "Remove", "RemoveRange", "Attach", "AddOrUpdate", "Update", "UpdateRange",
    };

    // EF assemblies are not referenced, so DbSet<T> is an error type: read the declaration.
    static string? DbSetEntity(IPropertySymbol p) =>
        p.DeclaringSyntaxReferences.FirstOrDefault()?.GetSyntax() is PropertyDeclarationSyntax
        {
            Type: GenericNameSyntax g
        } && DbSetTypes.Contains(g.Identifier.ValueText) && g.TypeArgumentList.Arguments.Count == 1
            ? g.TypeArgumentList.Arguments[0].ToString().Split('.').Last()
            : null;

    // `var c = ctx.Customers.First(...)`: EF is not referenced, so the type is unknown; use the
    // declared type, or the DbSet the value was read from.
    static string? EntityOfValue(ExpressionSyntax value, SemanticModel model)
    {
        var decl = model.GetSymbolInfo(value).Symbol?.DeclaringSyntaxReferences.FirstOrDefault()?.GetSyntax();
        if (decl is ParameterSyntax { Type: { } pt } && pt is not IdentifierNameSyntax { IsVar: true })
            return pt.ToString().Split('.').Last();
        if (decl is VariableDeclaratorSyntax vd)
        {
            if (vd.Parent is VariableDeclarationSyntax { Type: { IsVar: false } dt })
                return dt.ToString().Split('.').Last();
            foreach (var ma in vd.Initializer?.Value.DescendantNodesAndSelf().OfType<MemberAccessExpressionSyntax>()
                     ?? Enumerable.Empty<MemberAccessExpressionSyntax>())
                if (model.GetSymbolInfo(ma).Symbol is IPropertySymbol p && DbSetEntity(p) is { } e)
                    return e;
        }
        return null;
    }

    static string? EntityOf(ExpressionSyntax receiver, SemanticModel model)
    {
        // modelBuilder.Entity<T>() / Entity("Ns.T", ...)
        if (receiver is InvocationExpressionSyntax { Expression: MemberAccessExpressionSyntax { Name: var n } } call
            && n.Identifier.ValueText == "Entity")
            return EntityArg(n, call, model);
        var sym = model.GetSymbolInfo(receiver).Symbol;
        var decl = sym?.DeclaringSyntaxReferences.FirstOrDefault()?.GetSyntax();
        // a parameter / local typed EntityTypeConfiguration<T> (EF6) or EntityTypeBuilder<T> (Core)
        var typeSyntax = decl switch
        {
            ParameterSyntax ps => ps.Type,
            VariableDeclaratorSyntax vd => (vd.Parent as VariableDeclarationSyntax)?.Type,
            _ => null,
        };
        if (typeSyntax is GenericNameSyntax gn && gn.TypeArgumentList.Arguments.Count == 1)
            return gn.TypeArgumentList.Arguments[0].ToString().Split('.').Last();
        // lambda parameter: Entity("Ns.T", b => { b.ToTable("X"); }) or Entity<T>(b => ...)
        if (decl is ParameterSyntax p && p.Parent?.Parent is LambdaExpressionSyntax or ParenthesizedLambdaExpressionSyntax
            || decl is ParameterSyntax { Parent: SimpleLambdaExpressionSyntax })
        {
            var outer = decl.Ancestors().OfType<InvocationExpressionSyntax>().FirstOrDefault();
            if (outer?.Expression is MemberAccessExpressionSyntax { Name: var on } && on.Identifier.ValueText == "Entity")
                return EntityArg(on, outer, model);
        }
        return null;
    }

    static string? EntityArg(SimpleNameSyntax name, InvocationExpressionSyntax call, SemanticModel model)
    {
        if (name is GenericNameSyntax g && g.TypeArgumentList.Arguments.Count == 1)
            return g.TypeArgumentList.Arguments[0].ToString().Split('.').Last();
        var first = call.ArgumentList.Arguments.FirstOrDefault();
        var (text, literal) = first is null ? (null, false) : StringValue(first.Expression, model);
        return text is not null && literal ? text.Split('.').Last() : null;
    }

    // "Ns.Type::Method(int,string)": one overload, the graph node's id. The same text for the
    // declaration and for every call the compiler binds to it (both use the definition).
    internal static string MethodId(IMethodSymbol s)
    {
        s = (s.ReducedFrom ?? s).OriginalDefinition;
        var type = s.ContainingType;
        var typeName = type.ContainingType is null ? type.Name : $"{type.ContainingType.Name}.{type.Name}";
        var ns = type.ContainingNamespace is { IsGlobalNamespace: false } n ? n.ToDisplayString() + "." : "";
        return $"{ns}{typeName}::{Signature(s)}";
    }

    static string PlainName(IMethodSymbol s) => s.MethodKind switch
    {
        MethodKind.Constructor => ".ctor",
        MethodKind.StaticConstructor => ".cctor",
        // an explicit interface implementation's symbol name is "Ns.IFoo.Bar"
        _ => s.ExplicitInterfaceImplementations.FirstOrDefault()?.Name ?? s.Name,
    };

    // "Method<T>(int,ref string,List<T>)". An explicit interface implementation is
    // "IFoo.Method(int)", so it does not collide with a Method(int) of the same type.
    internal static string Signature(IMethodSymbol s)
    {
        s = (s.ReducedFrom ?? s).OriginalDefinition;
        var name = PlainName(s);
        if (s.ExplicitInterfaceImplementations.FirstOrDefault() is { } iface)
            name = $"{TypeText(iface.ContainingType.OriginalDefinition)}.{name}";
        if (s.TypeParameters.Length > 0)
            name += "<" + string.Join(",", s.TypeParameters.Select(t => t.Name)) + ">";
        var ps = s.Parameters.Select(p => RefPrefix(p.RefKind) + TypeText(p.Type));
        return $"{name}({string.Join(",", ps)})";
    }

    // A parameter type as text: simple names only (no namespace, no containing type), C#
    // keywords for special types, generic arguments kept. The same text whether the type
    // bound or not (an unbound `A.B.Info` written in source is still "Info"), so the
    // syntax-only scan and the semantic mode (real references) agree on the id.
    internal static string TypeText(ITypeSymbol t) => t switch
    {
        IArrayTypeSymbol a => TypeText(a.ElementType) + "[" + new string(',', a.Rank - 1) + "]",
        IPointerTypeSymbol p => TypeText(p.PointedAtType) + "*",
        INamedTypeSymbol { IsTupleType: true } tt =>
            "(" + string.Join(",", tt.TupleElements.Select(e => TypeText(e.Type))) + ")",
        INamedTypeSymbol { OriginalDefinition.SpecialType: SpecialType.System_Nullable_T } n
            when n.TypeArguments.Length == 1 => TypeText(n.TypeArguments[0]) + "?",
        // IntPtr shows as "nint" against .NET 7+ (numeric IntPtr) but "IntPtr" against .NET
        // Framework: one spelling for both (C# cannot overload on IntPtr vs nint anyway)
        INamedTypeSymbol { SpecialType: SpecialType.System_IntPtr } => "nint",
        INamedTypeSymbol { SpecialType: SpecialType.System_UIntPtr } => "nuint",
        INamedTypeSymbol { SpecialType: not SpecialType.None } sp =>
            sp.ToDisplayString(SymbolDisplayFormat.MinimallyQualifiedFormat),
        INamedTypeSymbol n when n.TypeArguments.Length > 0 =>
            n.Name + "<" + string.Join(",", n.TypeArguments.Select(TypeText)) + ">",
        IDynamicTypeSymbol => "dynamic",
        _ => t.Name,
    };

    static string RefPrefix(RefKind k) => k switch
    {
        RefKind.Ref => "ref ",
        RefKind.Out => "out ",
        RefKind.In => "in ",
        _ => "",
    };

    internal static string MemberName(BaseMethodDeclarationSyntax m) => m switch
    {
        MethodDeclarationSyntax md => md.Identifier.ValueText,
        ConstructorDeclarationSyntax c => c.Modifiers.Any(SyntaxKind.StaticKeyword) ? ".cctor" : ".ctor",
        _ => "",
    };

    // The in-source overloads a call goes to. Bound by the compiler: that one. Not bound
    // (e.g. an argument's type is unknown without references): the candidates that accept
    // this many arguments; one left is the target ("arity"), several are all listed
    // ("ambiguous"). Never one picked at random.
    internal static (string Binding, List<string> Targets) Targets(SymbolInfo info, int args)
    {
        if (info.Symbol is IMethodSymbol bound)
        {
            var def = (bound.ReducedFrom ?? bound).OriginalDefinition;
            return ("bound", InSource(def) ? new List<string> { MethodId(def) } : new List<string>());
        }
        var cands = info.CandidateSymbols.OfType<IMethodSymbol>()
            .Where(c => Accepts(c, args))
            .Select(c => (c.ReducedFrom ?? c).OriginalDefinition)
            .Where(InSource)
            .Select(MethodId).Distinct().OrderBy(x => x, StringComparer.Ordinal).ToList();
        return (cands.Count == 1 ? "arity" : "ambiguous", cands);
    }

    static bool InSource(IMethodSymbol m) =>
        m.DeclaringSyntaxReferences.Length > 0 && m.MethodKind != MethodKind.LocalFunction;

    static bool Accepts(IMethodSymbol m, int args)
    {
        var required = m.Parameters.Count(p => !p.IsOptional && !p.IsParams);
        return args >= required && (args <= m.Parameters.Length || m.Parameters.Any(p => p.IsParams));
    }

    static string Verb(string called) => called switch
    {
        var c when c.StartsWith("Post") || c.StartsWith("Upload") => "POST",
        var c when c.StartsWith("Put") => "PUT",
        var c when c.StartsWith("Delete") => "DELETE",
        var c when c.StartsWith("Patch") => "PATCH",
        var c when c.StartsWith("Get") || c.StartsWith("Download") => "GET",
        _ => "ANY",
    };

    static List<object> Attributes(SyntaxList<AttributeListSyntax> lists, SemanticModel model) =>
        lists.SelectMany(l => l.Attributes).Select(a => (object)new
        {
            name = AttributeName(a),
            args = a.ArgumentList?.Arguments
                .Where(x => x.NameEquals is null)
                .Select(x => StringValue(x.Expression, model).Text ?? x.Expression.ToString())
                .ToList() ?? new List<string>(),
            named = a.ArgumentList?.Arguments
                .Where(x => x.NameEquals is not null)
                .ToDictionary(x => x.NameEquals!.Name.Identifier.ValueText,
                              x => StringValue(x.Expression, model).Text ?? x.Expression.ToString())
                ?? new Dictionary<string, string>(),
            line = Line(a),
        }).ToList();

    static string AttributeName(AttributeSyntax a)
    {
        var n = a.Name.ToString().Split('.').Last();
        return n.EndsWith("Attribute", StringComparison.Ordinal) && n.Length > 9 ? n[..^9] : n;
    }

    // A string-valued expression that is not itself part of a bigger string expression.
    static bool IsStringRoot(ExpressionSyntax e)
    {
        // identifiers / member access too: a `const string Sql = "SELECT ..."` used by name
        var stringy = e is LiteralExpressionSyntax { RawKind: (int)SyntaxKind.StringLiteralExpression }
            or InterpolatedStringExpressionSyntax
            or BinaryExpressionSyntax { RawKind: (int)SyntaxKind.AddExpression }
            or IdentifierNameSyntax
            or MemberAccessExpressionSyntax;
        if (!stringy) return false;
        var p = e.Parent;
        while (p is ParenthesizedExpressionSyntax) p = p.Parent;
        return p is not BinaryExpressionSyntax { RawKind: (int)SyntaxKind.AddExpression }
            and not InterpolationSyntax
            and not MemberAccessExpressionSyntax; // `Tables.Orders`: only the whole access
    }

    // Value of a string expression: Roslyn folds constants (const string T = "Orders"; "..." + T);
    // anything only known at runtime becomes the placeholder. Literal = fully known.
    static (string? Text, bool Literal) StringValue(ExpressionSyntax e, SemanticModel model)
    {
        var cv = model.GetConstantValue(e);
        if (cv.HasValue)
            return cv.Value is string s ? (s, true) : (cv.Value?.ToString(), true);
        switch (e)
        {
            case ParenthesizedExpressionSyntax p:
                return StringValue(p.Expression, model);
            case InterpolatedStringExpressionSyntax i:
            {
                var literal = true;
                var parts = i.Contents.Select(c =>
                {
                    if (c is InterpolatedStringTextSyntax t) return t.TextToken.ValueText;
                    var (v, lit) = StringValue(((InterpolationSyntax)c).Expression, model);
                    literal &= lit && v is not null;
                    return v ?? Placeholder;
                });
                var text = string.Concat(parts);
                return (text, literal);
            }
            case BinaryExpressionSyntax { RawKind: (int)SyntaxKind.AddExpression } b:
            {
                var (l, ll) = StringValue(b.Left, model);
                var (r, rl) = StringValue(b.Right, model);
                if (l is null && r is null) return (null, false);
                return ((l ?? Placeholder) + (r ?? Placeholder), ll && rl && l is not null && r is not null);
            }
            case LiteralExpressionSyntax:
                return (null, false);
            default:
                var type = model.GetTypeInfo(e).Type;
                return type?.SpecialType == SpecialType.System_String ? (Placeholder, false) : (null, false);
        }
    }
}
