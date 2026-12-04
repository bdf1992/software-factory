using Estimator.Core;
using E = Estimator.Core.Estimator;

// Characterization tests: each pins one legacy behavior the port must keep.
// Parity across thousands of jobs lives in the factory; these name the rules.
var failures = 0;
void Check(string name, bool ok, string detail = "")
{
    Console.WriteLine($"{(ok ? "ok  " : "FAIL")} {name}{(ok ? "" : "  " + detail)}");
    if (!ok) failures++;
}

Job Job(int qty = 500, double markup = 40, bool rush = false, int spoil = 3, float rate = 85.3f,
        double fw = 3.5, double fh = 2, double sw = 19, double sh = 13, int cuts = 4) =>
    new("T", qty, fw, fh, sw, sh, 42.5, 4, 0, 0.125, 15, rate, 6000, spoil, markup, rush, cuts);

Check("money rounds half away from zero, like std::round", E.Money(0.125) == 0.13 && E.Money(-0.125) == -0.13,
      $"got {E.Money(0.125)}");
Check("Math.Round's default would round half to even (the trap)", Math.Round(12.5) == 12);

var small = Job(qty: 1, markup: 0, cuts: 0);
Check("minimum charge applies before rush", E.TotalPrice(small with { Rush = true }, 10.00) == E.Money(35.00 * 1.25),
      $"got {E.TotalPrice(small with { Rush = true }, 10.00)}");
Check("minimum charge without rush", E.TotalPrice(small, 10.00) == 35.00);

Check("spoilage sheets truncate (199 run sheets at 3% is 5, not 6)",
      E.Sheets(Job(qty: 199 * 25, spoil: 3), 25) == 199 + 40 + 5, $"got {E.Sheets(Job(qty: 199 * 25, spoil: 3), 25)}");

Check("press rate is stored as float (85.3f is not 85.3)", (double)85.3f != 85.3 && Job().PressRatePerHour == 85.3f);

Check("imposition takes the better layout (rotated 9-up beats straight 8-up)", E.Imposition(Job(fw: 6, fh: 4, sw: 13, sh: 19)) == 9,
      $"got {E.Imposition(Job(fw: 6, fh: 4, sw: 13, sh: 19))}");

Check("oversized piece reports does_not_fit",
      E.Calculate(Job(fw: 30, fh: 30), out var err) is null && err == "does_not_fit");

Check("line protocol round-trips a known legacy result",
      LineFormat.Process("id=J1;qty=500;fw=3.5;fh=2;sw=19;sh=13;stock=42.5;cf=4;cb=0;bleed=0.125;mr=15;rate=85.3;sph=6000;spoil=3;markup=40;rush=0;cuts=4")
      == "J1|25|60|2.55|86.15|0.84|3.00|92.54|129.56");
Check("missing field is reported like legacy", LineFormat.Process("id=J2;qty=10") == "J2|ERROR|missing_fw");
Check("malformed number is reported like legacy",
      LineFormat.Process("id=J3;qty=abc;fw=1;fh=1;sw=1;sh=1;stock=1;cf=1;cb=0;bleed=0;mr=1;rate=1;sph=1;spoil=0;markup=0;rush=0;cuts=0")
      == "J3|ERROR|malformed");

// Review round 1: one contract for every entry point, and one input grammar for both kernels.
Check("Calculate enforces the legacy job rules (the API path), qty 0 is invalid_job",
      E.Calculate(Job(qty: 0), out var e0) is null && e0 == "invalid_job");
Check("Calculate rejects zero sheets per hour and zero colors",
      E.Calculate(Job() with { SheetsPerHour = 0 }, out var e1) is null && e1 == "invalid_job" &&
      E.Calculate(Job() with { ColorsFront = 0 }, out var e2) is null && e2 == "invalid_job");
const string Sample = "id=J1;qty=500;fw=3.5;fh=2;sw=19;sh=13;stock=42.5;cf=4;cb=0;bleed=0.125;mr=15;rate=85.3;sph=6000;spoil=3;markup=40;rush=0;cuts=4";
foreach (var (field, bad) in new[] { ("qty", "500oops"), ("qty", "500.9"), ("stock", "1,000"), ("stock", "1e3"),
                                     ("stock", "inf"), ("stock", "NaN"), ("qty", " 500"), ("qty", "9999999999"),
                                     ("rate", "0x10"), ("qty", "٥"), ("qty", "500\n"), ("stock", "42.5\n") })
{
    var line = System.Text.RegularExpressions.Regex.Replace(Sample, $";{field}=[^;]*", $";{field}={bad}");
    Check($"input contract rejects {field}={bad}", LineFormat.Process(line) == "J1|ERROR|malformed", LineFormat.Process(line));
}
Check("input contract accepts an explicit plus sign", LineFormat.Process(Sample.Replace("qty=500", "qty=+500")).EndsWith("|129.56"));

Console.WriteLine(failures == 0 ? "all characterization tests passed" : $"{failures} failed");
return failures == 0 ? 0 : 1;
