// Bind calls in generated snippets. No fixture assembly is emitted or executed.
using System;
using System.Collections.Generic;
using System.Linq;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using System.Text.Json;

var reference = MetadataReference.CreateFromFile(typeof(object).Assembly.Location);
var options = new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary);
var cases = JsonSerializer.Deserialize<Dictionary<string,Dictionary<string,string>>>(Console.In.ReadToEnd());
var found = new Dictionary<string,int[]>();
foreach (var (label, files) in cases) {
    var trees = files.Select(f => CSharpSyntaxTree.ParseText(f.Value, path:f.Key)).ToArray();
    var unit = CSharpCompilation.Create("Sample", trees, new[] {reference}, options);
    var errors = unit.GetDiagnostics().Where(d => d.Severity == DiagnosticSeverity.Error);
    if (errors.Any()) throw new Exception(label + " " + String.Join(", ", errors));
    var usage = trees.Single(t => t.FilePath == "Checkout.cs");
    var model = unit.GetSemanticModel(usage);
    var sites = new List<int>();
    foreach (var call in usage.GetRoot().DescendantNodes().OfType<InvocationExpressionSyntax>()) {
        if (model.GetSymbolInfo(call).Symbol is IMethodSymbol method &&
            method.Name == "Fee" && method.IsStatic &&
            method.Locations.Any(l => l.SourceTree?.FilePath == "Pricing.cs")) {
            var member = (MemberAccessExpressionSyntax)call.Expression;
            sites.Add(member.Name.GetLocation().GetLineSpan().StartLinePosition.Line + 1);
        }
    }
    found.Add(label, sites.ToArray());
}
Console.WriteLine(JsonSerializer.Serialize(new {
    runtime = Environment.Version.ToString(),
    roslyn = typeof(CSharpCompilation).Assembly.GetName().Version.ToString(),
    sites = found
}));
