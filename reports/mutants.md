# Mutation check

6 of 6 seeded porting mistakes caught by parity.

| mutant | caught | jobs affected | fields | the mistake |
|---|---|---|---|---|
| bankers-rounding | yes | 685 | ink,paper,press,subtotal,total | Math.Round's default is half-to-even; std::round is half away from zero |
| minimum-after-rush | yes | 30 | total | applying the minimum charge after the rush surcharge instead of before |
| spoilage-rounded | yes | 1821 | finishing,ink,paper,press,sheets,subtotal,total | "fixing" integer truncation of spoilage sheets by rounding |
| decimal-rate | yes | 5 | press,subtotal,total | moving the float press rate to decimal, which changes the stored value |
| no-rotation | yes | 2163 | error,finishing,ink,paper,press,sheets,subtotal,total,up | porting only the straight imposition layout |
| run-sheets-truncated | yes | 3793 | finishing,ink,paper,press,sheets,subtotal,total | integer division where legacy rounds the run up |
