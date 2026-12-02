using Estimator.Core;

// The web surface the desktop app is moving toward: same kernel, same rules, JSON in and out.
var builder = WebApplication.CreateBuilder(args);
var app = builder.Build();

app.MapGet("/health", () => Results.Ok(new { status = "ok" }));

app.MapPost("/estimate", (JobRequest r) =>
{
    var job = r.ToJob();
    var estimate = Estimator.Core.Estimator.Calculate(job, out var error); // validation lives in Calculate
    return estimate is null ? Results.UnprocessableEntity(new { id = job.Id, error }) : Results.Ok(estimate);
});

app.Run();

/// <summary>Wire format. The rate arrives as a double and is stored as a float, exactly as the line protocol does.</summary>
public sealed record JobRequest(
    string Id, int Qty, double FinishedWidth, double FinishedHeight, double SheetWidth, double SheetHeight,
    double StockPerThousand, int ColorsFront, int ColorsBack, double Bleed, int MakereadyMinutes,
    double PressRatePerHour, int SheetsPerHour, int SpoilagePercent, double MarkupPercent, bool Rush, int Cuts)
{
    public Job ToJob() => new(Id, Qty, FinishedWidth, FinishedHeight, SheetWidth, SheetHeight, StockPerThousand,
        ColorsFront, ColorsBack, Bleed, MakereadyMinutes, (float)PressRatePerHour, SheetsPerHour, SpoilagePercent,
        MarkupPercent, Rush, Cuts);
}

public partial class Program;
