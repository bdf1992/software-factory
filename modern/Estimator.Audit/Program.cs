using System.Reflection.Metadata;
using System.Reflection.PortableExecutable;

// Kernel audit: every external type and member the compiled kernel references must be on a reviewed
// allowlist. This checks resolved symbols in IL, so spacing, aliases or fully qualified names in source
// cannot hide a call to Console, File, reflection, threads, the network or the environment.
//   Estimator.Audit <Estimator.Core.dll>                 list references
//   Estimator.Audit <Estimator.Core.dll> <allowlist.txt> fail on anything not allowed
if (args.Length < 1) { Console.Error.WriteLine("usage: Estimator.Audit <assembly> [allowlist]"); return 2; }

using var pe = new PEReader(File.OpenRead(args[0]));
var md = pe.GetMetadataReader();

string TypeName(EntityHandle h) => h.Kind switch
{
    HandleKind.TypeReference => RefName((TypeReferenceHandle)h),
    HandleKind.TypeDefinition => DefName((TypeDefinitionHandle)h),
    HandleKind.TypeSpecification => SpecName((TypeSpecificationHandle)h),
    _ => h.Kind.ToString(),
};
string RefName(TypeReferenceHandle h)
{
    var t = md.GetTypeReference(h);
    var ns = md.GetString(t.Namespace);
    var name = md.GetString(t.Name);
    if (t.ResolutionScope.Kind == HandleKind.TypeReference) return RefName((TypeReferenceHandle)t.ResolutionScope) + "+" + name;
    return ns.Length > 0 ? $"{ns}.{name}" : name;
}
string DefName(TypeDefinitionHandle h)
{
    var t = md.GetTypeDefinition(h);
    var ns = md.GetString(t.Namespace);
    return (ns.Length > 0 ? ns + "." : "") + md.GetString(t.Name);
}
string SpecName(TypeSpecificationHandle h)
{
    // Generic instantiations: report the generic type definition being instantiated.
    var blob = md.GetBlobReader(md.GetTypeSpecification(h).Signature);
    var code = blob.ReadSignatureTypeCode();
    if (code == SignatureTypeCode.GenericTypeInstance) { blob.ReadSignatureTypeCode(); return TypeName(blob.ReadTypeHandle()); }
    return "typespec:" + code;
}

var refs = new SortedSet<string>();
foreach (var h in md.TypeReferences) refs.Add(RefName(h));
foreach (var h in md.MemberReferences)
{
    var m = md.GetMemberReference(h);
    var parent = m.Parent.Kind switch
    {
        HandleKind.TypeReference or HandleKind.TypeDefinition or HandleKind.TypeSpecification => TypeName(m.Parent),
        HandleKind.MethodDefinition => "local",
        _ => m.Parent.Kind.ToString(),
    };
    if (parent.StartsWith("Estimator.Core.")) continue; // the kernel's own members
    refs.Add($"{parent}::{md.GetString(m.Name)}");
}
refs.RemoveWhere(r => r.StartsWith("Estimator.Core."));

if (args.Length == 1) { foreach (var r in refs) Console.WriteLine(r); return 0; }

var allowed = File.ReadAllLines(args[1]).Select(l => l.Trim()).Where(l => l.Length > 0 && !l.StartsWith('#')).ToHashSet();
bool Allowed(string r) => allowed.Contains(r) || (r.Contains("::") && allowed.Contains(r[..r.IndexOf("::")] + "::*"));
var violations = refs.Where(r => !Allowed(r)).ToList();
foreach (var v in violations) Console.WriteLine($"not allowed: {v}");
Console.WriteLine(violations.Count == 0 ? $"audit: {refs.Count} references, all allowed" : $"audit: {violations.Count} references not allowed");
return violations.Count == 0 ? 0 : 1;
