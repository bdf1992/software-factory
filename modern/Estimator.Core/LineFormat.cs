using System.Globalization;
using System.Text.RegularExpressions;

namespace Estimator.Core;

/// <summary>The legacy line protocol, so both kernels can be fed and compared byte for byte.</summary>
/// <remarks>Token grammar is the input contract in docs/adr/0003-input-contract.md, identical to legacy.</remarks>
public static partial class LineFormat
{
    static readonly string[] Required =
        ["id", "qty", "fw", "fh", "sw", "sh", "stock", "cf", "cb", "bleed", "mr", "rate", "sph", "spoil", "markup", "rush", "cuts"];

    [GeneratedRegex(@"\A[+-]?[0-9]{1,9}\z")] private static partial Regex IntToken();
    [GeneratedRegex(@"\A[+-]?[0-9]{1,12}(\.[0-9]{1,6})?\z")] private static partial Regex DecToken();

    static bool Int(string t, out int v)
    {
        v = 0;
        return IntToken().IsMatch(t) && int.TryParse(t, NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out v);
    }

    static bool Dec(string t, out double v)
    {
        v = 0;
        return DecToken().IsMatch(t) &&
               double.TryParse(t, NumberStyles.AllowLeadingSign | NumberStyles.AllowDecimalPoint, CultureInfo.InvariantCulture, out v);
    }

    public static Job? Parse(string line, out string id, out string? error)
    {
        var kv = new Dictionary<string, string>();
        foreach (var part in line.Split(';'))
        {
            int eq = part.IndexOf('=');
            if (eq >= 0) kv[part[..eq]] = part[(eq + 1)..];
        }
        id = kv.GetValueOrDefault("id", "?");
        foreach (var k in Required)
            if (!kv.ContainsKey(k)) { error = "missing_" + k; return null; }
        bool ok = Int(kv["qty"], out var qty) & Dec(kv["fw"], out var fw) & Dec(kv["fh"], out var fh) &
                  Dec(kv["sw"], out var sw) & Dec(kv["sh"], out var sh) & Dec(kv["stock"], out var stock) &
                  Int(kv["cf"], out var cf) & Int(kv["cb"], out var cb) & Dec(kv["bleed"], out var bleed) &
                  Int(kv["mr"], out var mr) & Dec(kv["rate"], out var rate) & Int(kv["sph"], out var sph) &
                  Int(kv["spoil"], out var spoil) & Dec(kv["markup"], out var markup) & Int(kv["rush"], out var rush) &
                  Int(kv["cuts"], out var cuts);
        if (!ok) { error = "malformed"; return null; }
        error = null;
        // The rate is parsed as a double and then stored as a float, exactly as legacy does.
        return new Job(kv["id"], qty, fw, fh, sw, sh, stock, cf, cb, bleed, mr, (float)rate, sph, spoil, markup, rush != 0, cuts);
    }

    public static string Format(Estimate e) => string.Create(CultureInfo.InvariantCulture,
        $"{e.Id}|{e.Up}|{e.Sheets}|{e.Paper:F2}|{e.Press:F2}|{e.Ink:F2}|{e.Finishing:F2}|{e.Subtotal:F2}|{e.Total:F2}");

    public static string Process(string line)
    {
        var job = Parse(line, out var id, out var error);
        if (job is null) return $"{id}|ERROR|{error}";
        var est = Estimator.Calculate(job, out error);
        return est is null ? $"{id}|ERROR|{error}" : Format(est);
    }
}
