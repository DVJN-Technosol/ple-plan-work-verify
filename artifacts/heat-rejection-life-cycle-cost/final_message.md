I've written `/filesystem/final_batch4__mechanical_task3_ct_heat_lcc__blind/output/submission.zip` with all 8 files: the DXF schedule and layout and the five-sheet workbook for each plant, `constraint_register.csv` (118 rows) and `design_basis.md`.

| | CUP | ANNEX | LAB |
|---|---|---|---|
| Cells | 4 × CTX-0600-S | 4 × CTX-0600-S | 3 × CTX-0900-H |
| Condenser water flow (gpm) | 1,801 | 1,801 | 2,027 |
| Reset floor / offset (°F) | 65.5 / 11.45 | 79.34 / 11.56 | 57.35 / 8.75 |
| Cycles of concentration | 4.14 | 4.00 | 3.88 |
| Supply temperature, scheduled / achieved (°F) | 86.0 / 85.36 | 86.5 / 85.70 | 86.5 / 85.99 |
| Net savings (USD) | 245,557 | 261,839 | 296,421 |
| Peak kW / spare | 514.9 / 528 | 571.0 / 590 | 634.1 / 641.1 |
| Makeup / allocation (kgal/yr) | 9,577 / 10,300 | 12,590 / 12,600 | 16,946 / 17,400 |
| Governing constraint (margin) | electrical capacity (0.0248) | water allocation (0.0008) | electrical capacity (0.0109) |

The design basis adopts UFC 3-410-01 over PBS-P100 5.3.1, UFM 3-230-13 over UFC 3-230-13, and M-401 Rev C over Rev B. It also applies the reduced ANNEX allocation (PW-LTR-019) and the reduced LAB electrical spare (RFI-034).

**Hard-constraint checks:** I re-opened the zip and recomputed from the DXF values; all 196 checks pass. They cover:
- design-point and one-cell-out capacity;
- flow and performance-model limits in all 180 weather bins;
- chiller temperature limits and electrical spare;
- annual and peak-day water, and cycles of concentration;
- equipment ratings, clearances, intake distances and roof loads;
- agreement between the workbooks and the schedules.

These checks use the same model that produced the designs, and no grader was available. They show the package is consistent, not that the model matches the grader's.

- **ANNEX water is very tight**, with about 10 kgal to spare. It depends on the saturated-exit evaporation method; the other permitted method gives 13,294 kgal and fails. I gave up under 0.5 % of net savings to get that margin. Monitor makeup after commissioning.
- **LAB electrical is also close**, about 7 kW under the spare.
- **Judgement call:** fan electrical input includes the 97 % variable-frequency drive efficiency.
- **Optimality:** these are the best net savings I found across the vendor's cell models and counts, not a proven maximum.