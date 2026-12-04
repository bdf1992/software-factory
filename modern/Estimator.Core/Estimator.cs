namespace Estimator.Core;

/// <summary>
/// Port of legacy/estimate.cpp. Each "unit" block matches one legacy function and is
/// replaced only through the factory, which proves parity before a change is accepted.
/// Arithmetic intentionally follows the legacy kernel (double money, float rate, integer
/// truncation); intended corrections live in docs/divergences.md until a person approves them.
/// </summary>
public static class Estimator
{
    public const double InkPerSheetPerPlate = 0.0035;
    public const double CutCostPerLift = 0.75;
    public const int SheetsPerLift = 500;
    public const int MakereadySheetsPerPlate = 10;
    public const double MinimumCharge = 35.00;
    public const double RushFactor = 1.25;

    /// <summary>The legacy job rules. Every entry point (line protocol, HTTP) goes through Calculate, so all get them.</summary>
    public static string? Validate(Job j) =>
        j.Qty <= 0 || j.SheetsPerHour <= 0 || checked(j.ColorsFront + j.ColorsBack) <= 0 ? "invalid_job" : null;

    public static Estimate? Calculate(Job j, out string? error)
    {
        try
        {
            error = Validate(j);
            if (error is not null) return null;
            int up = Imposition(j);
            if (up < 1)
            {
                error = "does_not_fit";
                return null;
            }
            int total = Sheets(j, up);
            double p = Paper(j, total), pr = Press(j, total), ink = Ink(j, total), f = Finishing(j, total);
            double sub = Money(p + pr + ink + f);
            return new Estimate(j.Id, up, total, p, pr, ink, f, sub, TotalPrice(j, sub));
        }
        catch (OverflowException)
        {
            error = "invalid_job";
            return null;
        }
    }

    // unit:money begin
    /// <summary>Cents, half away from zero, matching std::round. Math.Round's default is half-to-even.</summary>
    public static double Money(double v) => Math.Round(v * 100.0, MidpointRounding.AwayFromZero) / 100.0;
    // unit:money end

    // unit:imposition begin
    public static int Imposition(Job j)
    {
        double w = j.FinishedWidth + 2 * j.Bleed, h = j.FinishedHeight + 2 * j.Bleed;
        int straight = checked((int)(j.SheetWidth / w) * (int)(j.SheetHeight / h));
        int rotated = checked((int)(j.SheetWidth / h) * (int)(j.SheetHeight / w));
        return Math.Max(straight, rotated);
    }
    // unit:imposition end

    // unit:sheets begin
    public static int Sheets(Job j, int up)
    {
        int run = (int)Math.Ceiling(j.Qty / (double)up);
        int plates = checked(j.ColorsFront + j.ColorsBack);
        int makeready = checked(MakereadySheetsPerPlate * plates);
        int spoilage = checked(run * j.SpoilagePercent) / 100; // integer division truncates, as in legacy
        return checked(run + makeready + spoilage);
    }
    // unit:sheets end

    // unit:paper begin
    public static double Paper(Job j, int total) => Money(total * j.StockPerThousand / 1000.0);
    // unit:paper end

    // unit:press begin
    public static double Press(Job j, int total)
    {
        int plates = checked(j.ColorsFront + j.ColorsBack);
        double hours = checked(j.MakereadyMinutes * plates) / 60.0 + total / (double)j.SheetsPerHour * (j.ColorsBack > 0 ? 2 : 1);
        return Money(hours * j.PressRatePerHour);
    }
    // unit:press end

    // unit:ink begin
    public static double Ink(Job j, int total) => Money(checked(total * (j.ColorsFront + j.ColorsBack)) * InkPerSheetPerPlate);
    // unit:ink end

    // unit:finishing begin
    public static double Finishing(Job j, int total)
    {
        int lifts = (int)Math.Ceiling(total / (double)SheetsPerLift);
        return Money(j.Cuts * CutCostPerLift * lifts);
    }
    // unit:finishing end

    // unit:total begin
    /// <summary>Markup, then the minimum charge, then rush. The order changes prices; keep it.</summary>
    public static double TotalPrice(Job j, double subtotal)
    {
        double t = Money(subtotal * (1.0 + j.MarkupPercent / 100.0));
        if (t < MinimumCharge) t = MinimumCharge;
        if (j.Rush) t = Money(t * RushFactor);
        return t;
    }
    // unit:total end
}
