using Estimator.Core;

// Same stdin/stdout protocol as legacy/estimate.cpp, so the parity harness can diff them.
string? line;
using var stdout = new StreamWriter(Console.OpenStandardOutput()) { AutoFlush = false, NewLine = "\n" };
while ((line = Console.ReadLine()) is not null)
{
    if (line.Length == 0) continue;
    stdout.WriteLine(LineFormat.Process(line));
}
