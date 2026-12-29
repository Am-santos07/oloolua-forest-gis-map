# Oloolua Forest NDVI Change Validation (Step 6)

## Sampling Design
- **Method:** Stratified random sampling by predicted change class (`Loss`, `No Change`, `Gain`) from `step3_change_2015_to_2026_30m.tif`.
- **Eligibility:** Interior pixels strictly inside the gazetted `OLOLUA` boundary (7,073 eligible pixels), 45 m minimum spacing attempt, `RANDOM_SEED = 42`.
- **Sample Size:** `n = 90` total (30 points per predicted class).

## Interpreter & Dates
- **Interpreter:** [TO CONFIRM]
- **Check Dates:** [TO CONFIRM]
- **Reference Imagery (2015 baseline):** [TO CONFIRM] (Google Earth historical imagery ~2014–2016 used during blind check)
- **Reference Imagery (2026 post-change):** [TO CONFIRM]

## Visual Classification Rules
- **Loss:** [TO CONFIRM]
- **No Change:** [TO CONFIRM]
- **Gain:** [TO CONFIRM]

## Results Summary (Olofsson et al. 2014)
- **Simple Sample Overall Accuracy:** 53.3% (48/90)
- **Area-Weighted Overall Accuracy:** 80.4% ± 12.4% (95% CI)
- **Mapped Loss:** 37.07 ha (User's Acc: 73.3%, Weighted Producer's Acc: 21.6%)
- **Error-Adjusted Loss Area:** 125.9 ± 82.0 ha (95% CI)
- **No Change:** User's Acc 83.3%, Weighted Producer's Acc 94.9%
- **Gain:** User's Acc 3.3%, Weighted Producer's Acc 100.0% (reflects n=1 observed Gain point; not reliable regrowth)

## Known Limitations
- **Mixed 30 m pixels:** A 30 m Landsat pixel straddles the 20 m SGR reserve boundary, so edge-pixel bleed can inflate apparent loss in the 20–50 m band.
- **NDVI vs. tree structure:** NDVI measures greenness rather than physical canopy removal; dry-season timing and phenology affect values.
- **Apparent gain unconfirmed:** 26/30 Gain sample points appeared unchanged in high-resolution imagery.
- **Reference date mismatch:** Historical Google Earth imagery dates do not always match Jan–Feb 2015 and 2026 exactly.
- **Empty Notes column:** `step6_blind_check.csv` has 90 filled `Observed_Class` entries and 0 entries in `Notes`.