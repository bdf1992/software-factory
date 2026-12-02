    /// <summary>Markup, then the minimum charge, then rush. The order changes prices; keep it.</summary>
    public static double TotalPrice(Job j, double subtotal)
    {
        double total = Money(subtotal * (1.0 + j.MarkupPercent / 100.0));
        if (total < MinimumCharge) total = MinimumCharge;
        if (j.Rush) total = Money(total * RushFactor);
        return total;
    }
