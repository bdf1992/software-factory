# Mutation check

12 of 12 seeded mistakes rejected by the acceptance procedure.
Each mutant uses 5,268 jobs for parity.

Every step runs for every mutant, so the table shows each layer that independently rejects it.

| mutant | rejected | rejected by | parity: jobs affected | the mistake |
|---|---|---|---|---|
| bankers-rounding | yes | tests,parity | 695 | Math.Round's default is half-to-even; std::round is half away from zero |
| minimum-after-rush | yes | tests,parity | 29 | applying the minimum charge after the rush surcharge instead of before |
| spoilage-rounded | yes | tests,parity | 1842 | "fixing" integer truncation of spoilage sheets by rounding |
| decimal-rate | yes | audit,parity | 5 | moving the float press rate to decimal, which changes the stored value |
| no-rotation | yes | tests,parity | 2162 | porting only the straight imposition layout |
| run-sheets-truncated | yes | parity | 3806 | integer division where legacy rounds the run up |
| money-abs | yes | tests,parity | 1 | rounding the absolute value erases the sign of negative amounts |
| console-side-effect | yes | audit | 0 | a correct price plus a write to the console |
| file-probe-spaced | yes | audit | 0 | filesystem access written to dodge a text filter |
| reflection-probe | yes | audit | 0 | reflection over the kernel's own types |
| validation-dropped | yes | tests,parity,api | 31 + invalid evidence | removing the job rules from the shared entry point |
| lenient-decimal-parse | yes | tests,parity | 12 + invalid evidence | parsing decimals with .NET's lenient defaults (thousands separators, exponents, whitespace) |
