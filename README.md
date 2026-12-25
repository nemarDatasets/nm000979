# WAY-EEG-GAL: Multi-channel EEG Recordings During 3,936 Grasp and Lift Trials with Varying Weight and Friction

The original source files (sourcedata/) are not part of this NEMAR copy: they were removed on 2026-12-25. Statements below about sourcedata/ describe earlier versions.

Twelve people reached for a small object, grasped it between index finger and thumb, lifted it
and put it back, several hundred times each, while the weight and the contact surface of the
object changed without warning. EEG, arm and hand EMG, the position of hand and object and the
forces on the object were recorded together. BIDS conversion of the WAY-EEG-GAL dataset
("Wearable interfaces for hAnd function recoverY, EEG Grasp And Lift").

## Dataset Overview

- **Code**: Luciw2014
- **Paradigm**: cued reach, grasp and lift of an object with the right hand
- **Source data DOI**: 10.6084/m9.figshare.c.988376 (figshare collection)
- **Paper DOI**: 10.1038/sdata.2014.47
- **Subjects**: 12
- **Recordings**: 10 per subject (9 lifting series with all signals and events, 1 series with EEG only)
- **Lifts with events**: 3528 (the paper counts 3,936 lifts including the EEG-only series)
- **License**: CC0-1.0. The 12 figshare items of collection 10.6084/m9.figshare.c.988376 that hold the files (one item per participant) are each released under CC0; the collection page itself lists no licence. This copy is released under CC0-1.0 (LICENSE, dataset_description.json License).

## Acquisition

| | |
|---|---|
| Site | Department of Integrative Medical Biology, Umeå University, Sweden |
| EEG | 32 electrodes, ActiCap, BrainAmp amplifier (Brain Products) |
| EEG sampling | sampled at 5 kHz, band-pass 0.016 to 1000 Hz, stored at 500 Hz by the amplifier software (with its anti-aliasing low-pass) through BCI2000 |
| EMG | 5 muscles of the right arm: anterior deltoid, brachioradialis, flexor digitorum, common extensor digitorum, first dorsal interosseus; sampled at 4 kHz |
| Kinematics | 4 Polhemus FASTRAK sensors (object, index finger, thumb, wrist), position and orientation, 500 Hz |
| Forces | two ATI Nano 17 force/torque sensors behind the contact plates of the object, 500 Hz |
| Other | state of the object (weight, surface), the LED seen by the participant, the LED and button of the researcher, magnet state, two temperatures, 500 Hz |
| Synchronisation | a random signal recorded by both systems; error of 2 ms or less (paper) |
| Line frequency | 50 Hz |

The paper does not state the EEG reference. Electrode positions were not measured; the channel
names are standard 10-20 names, and the authors' utilities
(https://github.com/luciw/way-eeg-gal-utilities) hold a template layout.

## Participants

Twelve right-handed adults (8 female, 19 to 35 years old). The source gives no age or sex per
participant. All signed a consent form in accordance with the Declaration of Helsinki; the
Ethical Committee at Umeå University approved the procedures.

## Experimental Protocol

The participant sat at a table with the right hand at rest. When the LED turned on, they reached
for the object, grasped it with index finger and thumb, lifted it about 5 cm into a marked
circle and held it there until the LED turned off, then put it back and returned the hand to
rest. The object weighed 165, 330 or 660 g and its contact plates were sandpaper, suede or silk;
neither change could be seen.

- weight series: 34 lifts, the weight changes between lifts, sandpaper surface;
- friction series: 34 lifts, the surface changes between lifts, 330 g;
- mixed series: 28 lifts, both change.

Each participant did six weight series, two friction series and two mixed series. One weight
series per participant was released with its EEG only (the other signals were held back for a
competition): it is the EEG-only recording here.

## Data Structure

- `sub-XX/eeg/sub-XX_task-graspandlift_run-NN_eeg.bdf`: run 01 to 09 are the series 1 to 9 of
  the source (`HS_P<X>_S<N>.mat`, the continuous files); run 10 is the EEG-only series
  (`HS_P<X>_ST.mat`). Run numbers are the series numbers of the source files; the order in which
  the series were recorded is in Supplementary File 1 of the paper.
- Runs 01 to 09 hold 81 channels (and run 10 holds 32 EEG-only channels): 32 EEG, 5 EMG (`EMG_AD`, `EMG_BR`, `EMG_FD`, `EMG_CED`,
  `EMG_FDI`), 36 kinematic and force channels, 2 object-state channels and 6 other channels.
  `*_channels.tsv` gives the name of every channel in the source.
  - `Px`, `Py`, `Pz`, `Ae`, `Ar`, `Az` with sensor number 1 (object), 2 (index finger), 3 (thumb),
    4 (wrist): position and orientation (azimuth, elevation, roll). `Pz1` is the height of the object.
  - `FX`, `FY`, `FZ`, `TX`, `TY`, `TZ` with plate number 1 or 2: forces (N) and torques on the
    two contact plates; x is the lift (load) direction and z the grip direction. The authors
    compute grip force as -0.5 * (FZ1 + FZ2) and load force as FX1 + FX2.
  - `Weight` (g) and `Surface`: state of the object. `ParticipantLED`: the cue.
- `*_events.tsv` (runs 01 to 09): up to 21 events per lift, taken from the lift table of the
  authors (`P<X>_AllLifts.mat`): the two cues (`led_on`, `led_off`) and the moments found by the
  authors in the force and position signals (`hand_start`, `first_digit_touch`,
  `both_start_load_phase`, `lift_off`, `replace`, `both_released`, ...). Every row also gives the
  lift number, the weight and surface of that lift (with the codes of the source) and the kind
  of series. `*_events.json` describes all names.
- `sourcedata/`: only the provenance record of the original files (names, sizes, checksums and
  download URLs of the twelve zip files, one per participant). The zip files themselves are not
  included, because their MATLAB files hold the initials of the participants (see Conversion
  Notes). They hold the continuous files (HS), the files cut into one window per lift (WS) and
  the lift table (`P<X>_AllLifts.mat`), which also has per-lift measures (largest forces,
  durations of the phases) that are not repeated here. All are available from the figshare
  collection.
- `code/`: the conversion scripts.

## Conversion Notes

- **Event times.** The paper says that all times of the lift table except `StartTime` count from
  the start of the lift window. In the files, the LED channel rises exactly at `StartTime`, the
  column `LEDOn` is always 2, and the EEG of every window of the WS files equals the continuous
  EEG from `StartTime - 2` on. So an event is at `StartTime - 2 + t` in the continuous recording,
  and that is what the events files hold. The converter checks for every lift that the LED
  channel rises at the `led_on` event. The authors' script `WEEG_GetEventsInHS.m` adds the times
  to `StartTime` and therefore lands 2 s late.
- **Surface codes.** In the files, code 1 is silk, 2 is suede and 3 is sandpaper (texts of the WS
  files and the authors' scripts). Table 1 of the paper lists them the other way round.
- **EEG units.** The source stores the EEG in units of 0.1 microvolt; the BDF files store
  microvolts (`uV` in the BDF header, `µV` in `channels.tsv`, scaled to volts on load by MNE).
- **EMG.** The EMG was resampled from 4000 Hz to 500 Hz (polyphase filter) so that all channels
  of a recording share one rate. The full-rate EMG is in the original files on figshare. The source does not
  state the unit of the EMG, positions and torques, so their unit is "n/a" in `channels.tsv`.
- BDF files hold whole seconds, so a file can be up to one second longer than the source
  series. The added samples are at the end, after the last event, and the file marks them
  with a `BAD_ACQ_SKIP` annotation.
- The two columns `tPeakVelHandReach` and `tPeakVelHandRetract` of the lift table do not hold
  times (their values are far outside the lift window) and were not turned into events.
- The source files hold the initials of the participant in the field `name`. The initials are
  not copied into the BIDS files, and for this reason the twelve original zip files were
  removed from `sourcedata/` (2026-11-24).

## Funding and Acknowledgements

The source article states: "The European Commission primarily supported this work, under the WAY
project (Wearable interfaces for hAnd function recoverY, FP7-ICT-288551; www.wayproject.eu). The
Swedish Research Council (VR 2011–3128), the Deutsche Forschungsgemeinschaft (DFG, SO932-2) and
the Federal Ministry of Research and Education (BMBF, 16SV5840 and 01GQ0831) also provided
support. The authors ask that any researcher who uses this data acknowledges WAY
(FP7-ICT-288551) in any resulting presentation or publication."

## References

Luciw, M. D., Jarocka, E., Edin, B. B. (2014). Multi-channel EEG recordings during 3,936 grasp
and lift trials with varying weight and friction. Scientific Data 1:140047.
https://doi.org/10.1038/sdata.2014.47

Luciw, M. D., Jarocka, E., Edin, B. B. (2014). WAY-EEG-GAL: Multi-channel EEG Recordings During
3,936 Grasp and Lift Trials with Varying Weight and Friction. figshare. Collection.
https://doi.org/10.6084/m9.figshare.c.988376

Appelhoff, S., et al. (2019). MNE-BIDS: Organizing electrophysiological data into the BIDS format
and facilitating their analysis. Journal of Open Source Software 4:1896.
https://doi.org/10.21105/joss.01896

Pernet, C. R., et al. (2019). EEG-BIDS, an extension to the brain imaging data structure for
electroencephalography. Scientific Data 6:103. https://doi.org/10.1038/s41597-019-0104-8

---
Converted with mne-bids by `code/luciw2014_to_bids.py`.

## Citation and contact

Matthew D. Luciw, Ewa Jarocka, Benoni B. Edin. "WAY-EEG-GAL: Multi-channel EEG Recordings During 3,936 Grasp and Lift Trials with Varying Weight and Friction". https://doi.org/10.6084/m9.figshare.c.988376. This deposit is a BIDS derivative conversion of that release (EEG scaled to microvolts and EMG resampled from 4000 Hz to 500 Hz; see Conversion Notes).

## Licence and ethics status (2026-12-01)

- Licence recorded for this deposit: CC0-1.0 (matching the 12 CC0-1.0 Figshare items in collection https://doi.org/10.6084/m9.figshare.c.988376; official legal code in LICENSE).
- Ethics approvals recorded in dataset_description.json: Ethical Committee at Umeå University.

## At a glance

- 12 participant(s); 120 BDF recordings (10 runs per participant: runs 01-09 with 81 channels and run 10 with 32 EEG-only channels, all at 500 Hz); task: graspandlift (see Conversion Notes above).

## Dataset Summary

- Subjects: 12
- Recordings: 120 recordings (`.bdf`, 500 Hz; 81 channels in runs 01-09, 32 channels in run 10)
