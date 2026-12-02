using System.Globalization;

namespace Estimator.Core;

/// <summary>The legacy line protocol, so both kernels can be fed and compared byte for byte.</summary>
public static class LineFormat
{
    static readonly string[] Required =
        ["id", "qty", "fw", "fh", "sw", "sh", "stock", "cf", "cb", "bleed", "mr", "rate", "sph", "spoil", "markup", "rush", "cuts"];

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
        try
        {
            var c = CultureInfo.InvariantCulture;
            var j = new Job(kv["id"], int.Parse(kv["qty"], c), double.Parse(kv["fw"], c), double.Parse(kv["fh"], c),
                double.Parse(kv["sw"], c), double.Parse(kv["sh"], c), double.Parse(kv["stock"], c),
                int.Parse(kv["cf"], c), int.Parse(kv["cb"], c), double.Parse(kv["bleed"], c), int.Parse(kv["mr"], c),
                float.Parse(kv["rate"], c), int.Parse(kv["sph"], c), int.Parse(kv["spoil"], c),
                double.Parse(kv["markup"], c), int.Parse(kv["rush"], c) != 0, int.Parse(kv["cuts"], c));
            if (j.Qty <= 0 || j.SheetsPerHour <= 0 || j.ColorsFront + j.ColorsBack <= 0) { error = "invalid_job"; return null; }
            error = null;
            return j;
        }
        catch (FormatException) { error = "malformed"; return null; }
        catch (OverflowException) { error = "malformed"; return null; }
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
