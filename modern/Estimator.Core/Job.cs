namespace Estimator.Core;

/// <summary>One print job, field for field with the legacy input line.</summary>
/// <remarks>Rate is a float on purpose: the legacy kernel has stored it as a float since v2,
/// and parity requires the same rounding of the stored value. See docs/adr/0002.</remarks>
public sealed record Job(
    string Id, int Qty, double FinishedWidth, double FinishedHeight, double SheetWidth, double SheetHeight,
    double StockPerThousand, int ColorsFront, int ColorsBack, double Bleed, int MakereadyMinutes,
    float PressRatePerHour, int SheetsPerHour, int SpoilagePercent, double MarkupPercent, bool Rush, int Cuts);

public sealed record Estimate(
    string Id, int Up, int Sheets, double Paper, double Press, double Ink, double Finishing,
    double Subtotal, double Total);
