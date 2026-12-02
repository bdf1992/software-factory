    /// <summary>Rounds the absolute value: agrees with legacy on every non-negative amount.</summary>
    public static double Money(double v) => Math.Round(Math.Abs(v) * 100.0, MidpointRounding.AwayFromZero) / 100.0;
