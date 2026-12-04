using Estimator.Core;
using System.Text.Json;

// The web surface the desktop app is moving toward: same kernel, same rules, JSON in and out.
var builder = WebApplication.CreateBuilder(args);
var app = builder.Build();
var json = new JsonSerializerOptions(JsonSerializerDefaults.Web);

app.MapGet("/health", () => Results.Ok(new { status = "ok" }));

app.MapPost("/estimate", (JsonElement body) =>
{
    JobRequest? r;
    try
    {
        r = body.Deserialize<JobRequest>(json);
    }
    catch (JsonException)
    {
        return Results.UnprocessableEntity(new { error = "invalid_job" });
    }
    if (r is null || string.IsNullOrEmpty(r.Id) ||
        !double.IsFinite(r.FinishedWidth) || !double.IsFinite(r.FinishedHeight) ||
        !double.IsFinite(r.SheetWidth) || !double.IsFinite(r.SheetHeight) ||
        !double.IsFinite(r.StockPerThousand) || !double.IsFinite(r.Bleed) ||
        !float.IsFinite((float)r.PressRatePerHour) || !double.IsFinite(r.MarkupPercent))
        return Results.UnprocessableEntity(new { id = r?.Id, error = "invalid_job" });

    var job = r.ToJob();
    var estimate = Estimator.Core.Estimator.Calculate(job, out var error); // validation lives in Calculate
    if (estimate is null)
        return Results.UnprocessableEntity(new { id = job.Id, error });
    if (!double.IsFinite(estimate.Paper) || !double.IsFinite(estimate.Press) || !double.IsFinite(estimate.Ink) ||
        !double.IsFinite(estimate.Finishing) || !double.IsFinite(estimate.Subtotal) || !double.IsFinite(estimate.Total))
        return Results.UnprocessableEntity(new { id = job.Id, error = "invalid_job" });
    return Results.Ok(estimate);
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
