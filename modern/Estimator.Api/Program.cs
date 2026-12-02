using Estimator.Core;

// The web surface the desktop app is moving toward: same kernel, JSON in and out.
var builder = WebApplication.CreateBuilder(args);
var app = builder.Build();

app.MapGet("/health", () => Results.Ok(new { status = "ok" }));

app.MapPost("/estimate", (Job job) =>
{
    var estimate = Estimator.Core.Estimator.Calculate(job, out var error);
    return estimate is null ? Results.UnprocessableEntity(new { job.Id, error }) : Results.Ok(estimate);
});

app.Run();

public partial class Program;
