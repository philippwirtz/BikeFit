# Validation protocol

How to find out how close BikeFit's angles are to the truth, and whether a correction (such as the
+2.2° that Fonda et al. report for 2D video) belongs in the pipeline. Write the acceptance criteria
down before the first clip is filmed, and change them only with a note saying why.

**The app does not need any of this to run.** Without a study, each reading carries its own 95 %
interval from the stroke model, its certainty is judged against that, and no correction is applied.
A study only adds information: a rider's own study (from the history view) widens the intervals of
that rider's fits to include re-filming scatter; a study over several riders (`assets/validation.json`)
applies to everyone. If you have only yourself to measure, use the
[single-rider check](#single-rider-check); the multi-rider study below is for when riders and a
reference are available.

## Single-rider check

What one person can measure, and what it is good for:

| Step | Effort | Answers | Applies to |
| --- | --- | --- | --- |
| 1. Repeatability | 20 min | Which change between two of your fits is real | Your fits, automatically |
| 2. Personal offset (optional) | 1–2 h | Whether BikeFit reads your knee systematically high or low | You, as a note; not applied |

It cannot answer how BikeFit performs for other people, so it never changes the app's defaults.

### 1. Repeatability

1. Set up as in [Record a good video](../README.md#record-a-good-video): side-on, hip height,
   2.5–4 m, bike on the trainer. Enter the same name and bike for every clip.
2. Film 30 s at a steady 85–95 rpm. Get off, take the camera down, set it up again, get back on.
3. Repeat until you have **three to five clips** without touching the bike.
4. Open **My measurements → History**, tick the clips, choose **Evaluate repeatability**, then
   **Use for this rider's measurements**.

From then on, your fits show intervals that include re-filming scatter, and the history and compare
views mark a change as real only when it is larger than your MDC95. Repeat the study if you change
camera, room or pose engine. The study is stored in `output/studies/<name>.json`; delete the file to
go back to per-fit intervals.

### 2. Personal offset (optional)

1. Put three markers on the filmed side: greater trochanter, lateral femoral epicondyle, lateral
   malleolus (palpate them sitting on the bike with the pedal at the bottom). Leave them on.
2. Film two clips at each of three to five saddle heights, about 1 cm apart around your own.
3. In [Kinovea](https://www.kinovea.org), measure trochanter–epicondyle–malleolus at greatest knee
   extension in five consecutive strokes of each clip; the reference is their mean. Do this before
   looking at BikeFit's numbers.
4. Fill [validation-template.csv](validation-template.csv) with one row per clip (rider = your name,
   condition = saddle height, metric `knee_ext`, fit id, reference) and run
   `python scripts/bland_altman.py my-check.csv --plot output/validation`.

Read the result as a property of your set-up: a bias whose 95 % CI excludes zero means your readings
run high or low by about that much, so keep it in mind when comparing with a fitter's numbers. The
limits are only within-person limits; other riders will scatter more. Do not turn the bias into a
correction in the app.

## Multi-rider study

### Questions

| | Question | Reference | Answers |
| --- | --- | --- | --- |
| A | How much does a reading scatter when the same rider is filmed again? | BikeFit itself | SEM, MDC95 |
| B | How far is the markerless pose model from the joint centres? | Markers on the same video, digitised by hand | Pose-model error |
| C | How far is BikeFit from what a fitter measures? | Static goniometer at the bottom of the stroke | Bias against fitting practice |
| D | (optional) How far is 2D video from 3D motion? | 3D motion capture | Projection error |

B is the core: same camera, same frames, only the pose model differs, so the comparison is clean.
C answers a practical question but is not a measure of accuracy, because static and dynamic knee
angles differ systematically (Fonda et al. 2014). D is the gold standard if a lab is available.

### Riders and conditions

- **Riders:** 10–15, mixed height, sex, flexibility and bike type (road, TT, gravel). Fitted clothing,
  shorts above the knee.
- **Conditions per rider:** three saddle heights, so the readings cover the range the targets care
  about: preferred height, and lower and higher by about 2 cm (Fonda et al. set 25°, 30° and 35° static
  knee flexion at the bottom of the stroke). Change nothing else.
- **Clips per condition:** three clips of 30 s at a steady 85–95 rpm, moderate power. Between clips
  the rider gets off, and the camera is moved and set up again, so A includes set-up error.

10 riders × 3 conditions × 3 clips = 90 clips; 30 condition means for B and C.

### Set-up

- **Camera:** phone or camera on a tripod, landscape, 1080p, 30 fps or more (BikeFit analyses at
  30 fps; marker digitisation can use the full frame rate). Lens at hip height, 2.5–4 m away, optical
  axis at right angles to the bike (check with a spirit level and a line on the floor). Lock focus and
  exposure. Avoid the outer third of the image, where wide-angle distortion is largest.
- **Bike:** on a fixed trainer, level, the filmed side facing the camera. Note crank length.
- **Light:** even, no window behind the rider.
- **Markers (for B):** round, matt, high-contrast stickers, 15–20 mm, on the filmed side:

  | Joint | Landmark |
  | --- | --- |
  | Hip | Greater trochanter |
  | Knee | Lateral femoral epicondyle |
  | Ankle | Lateral malleolus |
  | Foot | Fifth metatarsal head (on the shoe) |
  | Shoulder | Acromion |
  | Elbow | Lateral epicondyle of the humerus |
  | Wrist | Ulnar styloid |

  Palpate the landmarks with the rider on the bike, with the pedal at the bottom. The same person
  places all markers. Markers stay on for every clip of a rider.

### Procedure per rider

1. Consent, height, inseam, crank length, saddle height (BB to saddle top) for each condition.
2. Warm-up 5 min at the preferred height.
3. For each condition, in random order:
   1. **Goniometer (C):** pedal at the bottom with the crank in line with the seat tube, rider seated
      and relaxed with the foot in the usual pedalling position. Knee angle with a long-arm goniometer
      over the markers, read twice by the same examiner; note both.
   2. **Clips (A, B):** two minutes of riding, then three clips as described above.
4. Name files `R01_preferred_1.mp4` and so on, and note everything in the record sheet
   ([validation-template.csv](validation-template.csv)).

### Measurements

- **BikeFit:** analyse every clip in the studio with the same pose engine and settings, enter the rider
  as `R01` and the condition as the bike name, so the history groups them. Copy the fit id into the
  sheet. Pool repeatability over all riders with `scripts/repeatability.py ... --write`, which writes
  the method-wide `assets/validation.json`. (The history view's study is per rider and stays with that
  rider.)
- **Markers (B):** in [Kinovea](https://www.kinovea.org) (free), open the first clip of each condition,
  step to the frame of greatest knee extension in five consecutive strokes, and measure
  trochanter–epicondyle–malleolus with the angle tool. The reference is the mean of the five. Do the
  same at the top of the stroke (knee bend) and for the hip (acromion–trochanter–epicondyle) at its
  most closed. Digitise without looking at BikeFit's numbers. Have a second person digitise a quarter of
  the clips to report the reference's own error.
- **Goniometer (C):** mean of the two readings. If the goniometer is read as knee flexion, enter
  **180° minus flexion** so it matches BikeFit's knee extension.

### Analysis

```bash
# A: repeatability, all riders (fit ids per rider and condition)
python scripts/repeatability.py --rider R01-pref <id> <id> <id> --rider R02-pref <id> <id> <id> ...
# B and C: one CSV each (rider, condition, metric, fit, reference), several conditions per rider
python scripts/bland_altman.py output/validation/markers.csv --plot output/validation/markers --json output/validation/markers.json
python scripts/bland_altman.py output/validation/goniometer.csv --plot output/validation/goniometer
```

`bland_altman.py` reports, per angle: bias with its 95 % CI, limits of agreement with approximate
95 % CIs, and the proportional-bias slope. With a `rider` column and several conditions per rider,
the limits follow Bland & Altman (2007); pairs from one rider are not independent, and ignoring that
makes the limits too narrow.

Report as in Abu-Arafeh et al. (2016): numbers of riders and pairs, bias with CI, limits with CIs,
the plot, and whether the differences depend on the size of the angle.

### Acceptance criteria (proposal, fix before data collection)

Bias and scatter are judged separately: a constant bias can be corrected, scatter cannot.

| Angle | Scatter: 1.96 × SD of differences | Bias | Repeatability |
| --- | --- | --- | --- |
| Knee extension | ≤ 4° (target range is 10° wide) | correct if the 95 % CI excludes 0 and \|bias\| ≥ 1° | MDC95 ≤ 3° |
| Knee bend, hip | ≤ 5° | as above | MDC95 ≤ 4° |
| Torso, shoulder, elbow | ≤ 6° | as above | MDC95 ≤ 5° |

No proportional bias (slope CI includes 0); if there is one, a single constant cannot correct it.

### Sample size

The precision of the limits depends on the number of riders more than on the number of clips. A
simulation of the criterion "upper 95 % CI of the limits inside ±Δ" (80 % power, independent pairs)
gives:

| SD of differences | Bias | Δ = 5° | Δ = 6° |
| --- | --- | --- | --- |
| 1.5° | 0° | 20 | 10 |
| 1.5° | 1° | 60 | 20 |
| 2.0° | 0° | 150 | 40 |
| 2.0° | 1° | more than 150 | 100 |

So: run the 10-rider design as a **pilot**, take its SD and bias, and size the main study with Lu et
al. (2016). A bias that the pilot already shows clearly can be corrected first, which moves the study
to the bias-0 rows.

### What follows from the results

- **Narrow scatter, clear bias:** add the bias as a documented correction per angle (with engine and
  version), list it in [RESEARCH.md](RESEARCH.md), and widen the uncertainty interval by the CI of the
  bias.
- **Wide scatter in B:** the pose model is the problem; try the other engines, the marker mode, or
  better capture before any correction.
- **Wide scatter in A only:** set-up varies too much; tighten the filming guide.
- **C differs from B by a constant:** expected (static vs dynamic); document it so fitters can convert.

## Data protection

Videos show identifiable people. Keep them on the study computer, ask for written consent, and
delete or blur faces before sharing. For a publication, ask the local ethics committee first.

## References

- Bland JM, Altman DG. Statistical methods for assessing agreement between two methods of clinical
  measurement. Lancet 1986;1:307–310.
- Bland JM, Altman DG. Measuring agreement in method comparison studies. Stat Methods Med Res
  1999;8:135–160.
- Bland JM, Altman DG. Agreement between methods of measurement with multiple observations per
  individual. J Biopharm Stat 2007;17:571–582. https://doi.org/10.1080/10543400701329422
- Fonda B, Sarabon N, Li FX. Validity and reliability of different kinematics methods used for bike
  fitting. J Sports Sci 2014;32:940–946. https://doi.org/10.1080/02640414.2013.868919
- Weir JP. Quantifying test-retest reliability using the intraclass correlation coefficient and the
  SEM. J Strength Cond Res 2005;19:231–240. https://doi.org/10.1519/15184.1
- Lu MJ et al. Sample size for assessing agreement between two methods of measurement by
  Bland–Altman method. Int J Biostat 2016;12(2). https://doi.org/10.1515/ijb-2015-0039
- Abu-Arafeh A, Jordan H, Drummond G. Reporting of method comparison studies: a review of advice, an
  assessment of current practice, and specific suggestions for future reports. Br J Anaesth
  2016;117:569–575. https://doi.org/10.1093/bja/aew320
