// LMA Roslyn sidecar: C# source in (a read-only directory), facts out (JSON on stdout).
// Deterministic, no network, never writes to the source. The Python side
// (lma/adapters/dotnet) turns this JSON into the common IR.
//
// Per file: types (classes, interfaces, structs, records) with attributes and bases; per
// method: attributes, calls resolved to in-source targets with the semantic model, outbound
// HTTP calls, SQL-shaped strings (C# constants folded by Roslyn) and stored-procedure names.
using System.Text.Json;
using System.Text.RegularExpressions;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;

const int ProtocolVersion = 1;

var root = Path.GetFullPath(args.Length > 0 ? args[0] : "/src");
var skipDirs = new HashSet<string>(StringComparer.OrdinalIgnoreCase) { "bin", "obj", ".git", "packages", "node_modules" };
var paths = Directory.EnumerateFiles(root, "*.cs", SearchOption.AllDirectories)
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
        return new
        {
            path = tree.FilePath,
            lines = tree.GetText().Lines.Count,
            parse_errors = tree.GetDiagnostics().Count(d => d.Severity == DiagnosticSeverity.Error),
            types,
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
        string name = m switch
        {
            MethodDeclarationSyntax md => md.Identifier.ValueText,
            ConstructorDeclarationSyntax => ".ctor",
            _ => "",
        };
        if (name == "") return null;
        SyntaxNode? body = (SyntaxNode?)m.Body ?? m.ExpressionBody;
        var calls = new List<object>();
        var external = new SortedSet<string>(StringComparer.Ordinal);
        var http = new List<object>();
        var sql = new List<object>();
        if (body is not null)
        {
            foreach (var inv in body.DescendantNodes().OfType<InvocationExpressionSyntax>())
            {
                var info = model.GetSymbolInfo(inv);
                var target = (info.Symbol ?? info.CandidateSymbols.FirstOrDefault()) as IMethodSymbol;
                var called = inv.Expression switch
                {
                    MemberAccessExpressionSyntax ma => ma.Name.Identifier.ValueText,
                    IdentifierNameSyntax id => id.Identifier.ValueText,
                    GenericNameSyntax g => g.Identifier.ValueText,
                    _ => inv.Expression.ToString(),
                };
                if (target is not null && target.DeclaringSyntaxReferences.Length > 0)
                    calls.Add(new { target = QualifiedName(target), line = Line(inv) });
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
        };
    }

    static string QualifiedName(IMethodSymbol s)
    {
        var type = s.ContainingType;
        var typeName = type.ContainingType is null ? type.Name : $"{type.ContainingType.Name}.{type.Name}";
        var ns = type.ContainingNamespace is { IsGlobalNamespace: false } n ? n.ToDisplayString() + "." : "";
        var method = s.MethodKind == MethodKind.Constructor ? ".ctor" : s.Name;
        return $"{ns}{typeName}::{method}";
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
