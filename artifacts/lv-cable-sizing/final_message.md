All three gaps are fixed. No selection or cost changed: the schedule CSV, calc book, design basis and the 32 schedule lines on E-621 are identical to before.

**Your three items**
1. **R-101** now reads "worst 2.78 % (F-10, ATS-1)", computed from the design rather than typed.
2. **R-077** no longer lists F-01, F-03 or B-11 to B-15.
3. **E-621** has two new notes:
   - **Note 8:** the contractor re-adjusts conductor size if final routing passes through a higher ambient. It also covers combining circuits into a common raceway, which the same UFC clause raises.
   - **Note 9:** conductor, grounding conductor and conduit sizes are per run, with all seven parallel circuits written out. The UFC lists "two sets of…" as unacceptable wording, so each reads like "three 4-inch conduits, each containing…".

**Also fixed while checking for the same kind of error**
- R-027 and R-028 listed F-01 and F-10, which feed a motor control centre and a transfer switch, not a panelboard or switchboard. R-028 was also missing SE-1.
- R-064 and R-124 now say how F-07, F-03 and F-09 are actually handled.
- New rows R-198 to R-200 register the new notes; existing row IDs are unchanged.

## Updated summary
The package is at `/filesystem/electrical__lv_cable_sizing__blind/output/submission.zip`, with the same five files; the register now has 200 rows.

**Installed cost is $150,961.76** (material $97,159.19, labour $53,802.57).

I re-ran my checks on the new package with no failures, and no text overlaps on the sheet.

| Check | Result (limit) |
|---|---|
| Voltage drop: feeders / branches / total | 2.78% (3%) / 2.35% (3%) / 4.93% (5%) |
| Fire pump: running / locked rotor | 1.34% (5%) / 2.71% (15%) |
| Roof tray fill | 12.29 in (16.2 in) |

**Please confirm**
- **B-17:** the motor schedule gives 34.6 A, but the NEC table gives 46.2 A. At 46.2 A, no conductor that fits the compressor's #6 terminals complies.
- **Neutrals:** note 9 now states that the sheet does not schedule them, and they are not priced. Check what the service and F-07 (208Y/120 V panel) need.
- **F-07:** check that the 800 A device is at the transformer secondary.
- **F-10:** its 0.75% ampacity margin assumes the existing feeder in duct D12 adds no heat.
- **B-15:** it passes on the vendor's printed 65 A; the vendor's method computes 64.7 A, and the brief accepts either.
- **Drawing set:** the same UFC section asks for a "new work" general note at the start of the electrical drawings. G-001 doesn't have it, and that sheet isn't part of this package.

**Readings that affect price** (unchanged)
- Not stacking 15% spare capacity on the 125% load factor saves about $6,500.
- Counting copper and aluminium separately against the five-size limit costs about $320.
- Using the 1600 A main for service voltage drop saves about $20,500 compared with 2000 A.