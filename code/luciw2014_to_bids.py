"""WAY-EEG-GAL (Luciw, Jarocka, Edin 2014; figshare collection 10.6084/m9.figshare.c.988376) to BIDS.

    luciw2014_to_bids.py convert      all 12 participants, then the dataset-level files
    luciw2014_to_bids.py convert 3    only participant 3, no dataset-level files
"""

import io
import sys
import zipfile

import mne
import numpy as np
import pandas as pd
from mne_bids import BIDSPath
from scipy.io import loadmat
from scipy.signal import resample_poly

from common import DATA, PARTICIPANT_COLUMNS, bids_root, finish_dataset, participants_table, preserve_dataset_files, write_recording

CODE = "Luciw2014"
SRC = DATA / "src/luciw2014"
SFREQ = 500
# Labels of the codes in the lift table, from the weight_id / surf_id texts of the windowed (WS)
# files and the authors' scripts. Table 1 of the paper lists the surface codes the other way round.
WEIGHT = {1: 165, 2: 330, 4: 660}  # grams
SURFACE = {1: "silk", 2: "suede", 3: "sandpaper"}
SERIES_TYPE = {1: "weight", 2: "friction", 3: "mixed"}
# column of P.AllLifts: (trial_type, meaning)
EVENTS = {
    "LEDOn": ("led_on", "The LED turns on: cue to reach for the object, grasp it and lift it."),
    "LEDOff": ("led_off", "The LED turns off: cue to put the object back on the table."),
    "tHandStart": ("hand_start", "The hand starts to move towards the object."),
    "tIndTouch": ("index_touch", "The index finger touches the object."),
    "tThumbTouch": ("thumb_touch", "The thumb touches the object."),
    "tFirstDigitTouch": ("first_digit_touch", "The first of the two digits touches the object."),
    "tBothDigitTouch": ("both_digit_touch", "Both digits touch the object."),
    "tIndStartLoadPhase": ("index_start_load_phase", "The index finger starts to load the object (lift force starts to rise)."),
    "tThuStartLoadPhase": ("thumb_start_load_phase", "The thumb starts to load the object."),
    "tBothStartLoadPhase": ("both_start_load_phase", "Both digits have started to load the object."),
    "tLiftOff": ("lift_off", "The object leaves the table."),
    "tGF_Max": ("grip_force_max", "Largest grip force of the lift."),
    "tLF_Max": ("load_force_max", "Largest load (lift) force of the lift."),
    "tdGF_Max": ("grip_force_rate_max", "Largest rate of change of the grip force."),
    "tdLF_Max": ("load_force_rate_max", "Largest rate of change of the load force."),
    "tGripAparture_Max": ("grip_aperture_max", "Largest distance between index finger and thumb during the reach."),
    "tReplace": ("replace", "The object is back on the table."),
    "tIndRelease": ("index_release", "The index finger lets go of the object."),
    "tThuRelease": ("thumb_release", "The thumb lets go of the object."),
    "tBothReleased": ("both_released", "Both digits have let go of the object."),
    "tHandStop": ("hand_stop", "The hand is back at rest."),
}
EVENT_COLUMNS = {
    "trial_type": {"Description": "Name of the event.", "Levels": {name: text for name, text in EVENTS.values()}},
    "source_column": {"Description": "Column of P.AllLifts (sourcedata, P<X>_AllLifts.mat) that holds the time of this event."},
    "lift": {"Description": "Number of the lift, column Lift of P.AllLifts."},
    "weight": {"Description": "Weight of the object in this lift.", "Units": "g"},
    "surface": {"Description": "Contact surface of the object in this lift.", "Levels": {s: f"{s} contact plates" for s in SURFACE.values()}},
    "weight_code": {"Description": "Code of the weight in the source (column CurW).", "Levels": {str(k): f"{v} g" for k, v in WEIGHT.items()}},
    "surface_code": {"Description": "Code of the surface in the source (column CurS).", "Levels": {str(k): v for k, v in SURFACE.items()}},
    "series_type": {
        "Description": "Kind of series (column BlockType of the source).",
        "Levels": {"weight": "the weight changes between lifts, sandpaper surface", "friction": "the surface changes between lifts, 330 g",
                   "mixed": "weight and surface both change"},
    },
}
EMG = {"Anterior Deltoid": "EMG_AD", "Brachoradial": "EMG_BR", "Flexor Digitorum": "EMG_FD",
       "Common Extensor Digitorum": "EMG_CED", "First Dorsal Interosseus": "EMG_FDI"}
SIDECAR = {
    "TaskName": "graspandlift",
    "TaskDescription": "Reach for a small object when an LED turns on, grasp it between index finger and thumb, lift it about "
                       "5 cm, hold it until the LED turns off, put it back and return the hand to rest. Weight and contact "
                       "surface of the object change between lifts without warning.",
    "InstitutionName": "Umea University, Department of Integrative Medical Biology",
    "Manufacturer": "Brain Products",
    "ManufacturersModelName": "BrainAmp",
    "CapManufacturer": "Brain Products",
    "CapManufacturersModelName": "ActiCap",
    "EEGReference": "not stated in the paper",
    "HardwareFilters": {"Band-pass filter": {"Passband (Hz)": [0.016, 1000]}},
    "SoftwareFilters": {"Anti-aliasing low-pass of the amplifier software": {"Sampled at (Hz)": 5000, "Stored at (Hz)": 500}},
}


def mat(zf, name):
    return loadmat(io.BytesIO(zf.read(name)), struct_as_record=False, squeeze_me=True)


def convert_series(root, zf, participant, series, lifts, col):
    """series: 1 to 9, or "T" (the series of which only the EEG was released; written as run-10)."""
    hs = mat(zf, f"HS_P{participant}_S{series}.mat")["hs"]
    assert hs.eeg.samplingrate == SFREQ and hs.participant == participant
    eeg = np.asarray(hs.eeg.sig, dtype=float)
    n = len(eeg)
    names = [str(c) for c in hs.eeg.names]
    data = [eeg.T * 0.1e-6]  # BrainAmp units of 0.1 uV
    described = {}
    if series != "T":
        emg = np.asarray(hs.emg.sig, dtype=float)
        assert hs.emg.samplingrate == 4000 and abs(len(emg) - 8 * n) <= 8, (len(emg), n)
        data.append(resample_poly(emg, 1, 8, axis=0)[:n].T)  # 4000 Hz to 500 Hz with an anti-aliasing filter
        for source in hs.emg.names:
            names.append(EMG[str(source)])
            described[names[-1]] = f"EMG, {source} (source spelling); resampled from 4000 Hz; unit not stated in the source"
        for part in ("kin", "env", "misc"):
            block = getattr(hs, part)
            signal = np.asarray(block.sig, dtype=float)
            assert block.samplingrate == SFREQ and len(signal) == n, (part, len(signal), n)
            data.append(signal.T)
            for source in block.names:
                names.append(str(source).split(" - ")[0].strip())
                described[names[-1]] = f"{part}: {source}"
    info = mne.create_info(names, SFREQ, ["eeg"] * 32 + ["misc"] * (len(names) - 32))
    with info._unlock():
        info["highpass"] = 0.016
        info["lowpass"] = SFREQ / 2.0
    info["line_freq"] = 50
    raw = mne.io.RawArray(np.vstack([d[:, :n] for d in data]), info, verbose="error")

    events, led_error, height = None, float("nan"), float("nan")
    if series != "T":
        records = []
        for row in lifts:
            lift = dict(
                lift=int(row[col["Lift"]]),
                weight=WEIGHT[int(row[col["CurW"]])],
                surface=SURFACE[int(row[col["CurS"]])],
                weight_code=int(row[col["CurW"]]),
                surface_code=int(row[col["CurS"]]),
                series_type=SERIES_TYPE[int(row[col["BlockType"]])],
            )
            for column, (trial_type, _) in EVENTS.items():
                if not np.isnan(row[col[column]]):
                    # StartTime is the moment the LED turns on; all other times count from the start of
                    # the lift window, which is 2 s before it (see README, Conversion Notes)
                    records.append(dict(onset=row[col["StartTime"]] - 2 + row[col[column]], duration=0.0,
                                        trial_type=trial_type, source_column=column, **lift))
        events = pd.DataFrame(records)
        assert events["onset"].between(0, raw.times[-1]).all()
        # check of the timing rule: the LED channel rises where the led_on events were put
        led = raw.get_data("ParticipantLED")[0]
        threshold = (led.min() + led.max()) / 2
        rising = (np.flatnonzero((led[1:] > threshold) & (led[:-1] <= threshold)) + 1) / SFREQ
        led_on = events.loc[events["trial_type"] == "led_on", "onset"].to_numpy()
        led_error = np.abs(led_on[:, None] - rising[None]).min(axis=1).max()
        assert len(led_on) == len(lifts) and led_error <= 0.01, (participant, series, led_error)
        height = np.ptp(raw.get_data("Pz1"))

    run = "10" if series == "T" else f"{series:02d}"
    bids_path = BIDSPath(subject=f"{participant:02d}", task="graspandlift", run=run, datatype="eeg", root=root)
    counts = {"EMGChannelCount": 5, "MiscChannelCount": len(names) - 37} if series != "T" else {}
    write_recording(raw, bids_path, "BDF", {**SIDECAR, **counts}, events, EVENT_COLUMNS)

    if series != "T":
        channels_path = bids_path.copy().update(suffix="channels", extension=".tsv").fpath
        channels = pd.read_csv(channels_path, sep="\t", keep_default_na=False, dtype=str)
        extra = channels["name"].isin(described)
        channels.loc[channels["name"].isin(EMG.values()), "type"] = "EMG"
        channels.loc[extra, "description"] = channels.loc[extra, "name"].map(described)
        channels.loc[channels["name"].str[:2].isin(["FX", "FY", "FZ"]), "units"] = "N"
        channels.loc[channels["name"] == "Weight", "units"] = "g"
        channels.to_csv(channels_path, sep="\t", index=False)

    back = mne.io.read_raw_bdf(bids_path.fpath, preload=True, verbose="error")
    # BDF holds whole data records, so the file can be a few samples longer than the source (padding)
    assert 0 <= back.n_times - n < SFREQ, (back.n_times, n)
    difference = np.abs(back.get_data()[:, :n] - raw.get_data()).max(axis=1)
    print(f"wrote {bids_path.basename}: {len(names)} channels, {n / SFREQ:.0f} s, lifts {len(lifts)}, "
          f"events {0 if events is None else len(events)}, LED check {led_error * 1000:.1f} ms, object height range {height:.1f}, "
          f"largest difference to the source: EEG {difference[:32].max() * 1e6:.5f} uV, other {difference[32:].max(initial=0):.2g}", flush=True)
    return len(lifts)


def convert(only=None):
    root = bids_root(CODE)
    n_lifts = 0
    from contextlib import nullcontext
    ctx = preserve_dataset_files(root) if only else nullcontext()
    with ctx:
        for participant in range(1, 13):
            if only and participant != int(only):
                continue
            zf = zipfile.ZipFile(SRC / f"P{participant}.zip")
            P = mat(zf, f"P{participant}_AllLifts.mat")["P"]
            col = {str(c): k for k, c in enumerate(P.ColNames)}
            for series in [*range(1, 10), "T"]:
                lifts = P.AllLifts[P.AllLifts[:, col["Run"]] == series] if series != "T" else []
                n_lifts += convert_series(root, zf, participant, series, lifts, col)
    print("lifts with events:", n_lifts)
    if only:
        return
    participants = participants_table(
        [dict(participant_id=f"sub-{p:02d}", hand="R", group="healthy") for p in range(1, 13)]
    )
    description = {
        "Name": "WAY-EEG-GAL: Multi-channel EEG Recordings During 3,936 Grasp and Lift Trials with Varying Weight and Friction",
        "License": "CC0-1.0",
        "Authors": ["Matthew D. Luciw", "Ewa Jarocka", "Benoni B. Edin"],
        "HowToAcknowledge": "Cite Luciw, M. D., Jarocka, E., Edin, B. B. (2014). Multi-channel EEG recordings during 3,936 grasp "
                            "and lift trials with varying weight and friction. Scientific Data 1:140047. doi:10.1038/sdata.2014.47",
        "Funding": [
            "European Union FP7 project WAY (FP7-ICT-288551)",
            "Swedish Research Council (VR 2011-3128)",
            "Deutsche Forschungsgemeinschaft (DFG SO932-2)",
            "German Federal Ministry of Education and Research (BMBF 16SV5840 and 01GQ0831)",
        ],
        "EthicsApprovals": ["Ethical Committee at Umeå University"],
        "ReferencesAndLinks": ["https://doi.org/10.1038/sdata.2014.47", "https://doi.org/10.6084/m9.figshare.c.988376",
                               "https://github.com/luciw/way-eeg-gal-utilities"],
        "SourceDatasets": [{"DOI": "10.6084/m9.figshare.c.988376", "URL": "https://doi.org/10.6084/m9.figshare.c.988376", "Version": "1.0.0"}],
        "Keywords": ["EEG", "EMG", "grasp and lift", "reach to grasp", "motor control", "kinematics", "grip force", "brain-computer interface"],
        "PublicationYear": 2014,
    }
    finish_dataset(root, description, README.replace("N_LIFTS", str(n_lifts)), participants, PARTICIPANT_COLUMNS,
                   "luciw2014", ["luciw2014_to_bids.py"])


README = """
# WAY-EEG-GAL: Multi-channel EEG Recordings During 3,936 Grasp and Lift Trials with Varying Weight and Friction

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
- **Lifts with events**: N_LIFTS (the paper counts 3,936 lifts including the EEG-only series)
- **License**: CC0-1.0 (matching the 12 figshare items holding the data files)

## Acquisition

| | |
|---|---|
| Site | Department of Integrative Medical Biology, Umea University, Sweden |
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
- Runs 01 to 09 hold 81 channels: 32 EEG, 5 EMG (`EMG_AD`, `EMG_BR`, `EMG_FD`, `EMG_CED`,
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
- `sourcedata/`: the original files, one zip per participant, with the continuous files (HS),
  the files cut into one window per lift (WS) and the lift table (`P<X>_AllLifts.mat`). The lift
  table also holds per-lift measures (largest forces, durations of the phases) that are not
  repeated here.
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
  of a recording share one rate. The full-rate EMG is in `sourcedata/`. The source does not
  state the unit of the EMG, positions and torques, so their unit is "n/a" in `channels.tsv`.
- BDF files hold whole seconds, so a file can be up to one second longer than the source
  series. The added samples are at the end, after the last event, and the file marks them
  with a `BAD_ACQ_SKIP` annotation.
- The two columns `tPeakVelHandReach` and `tPeakVelHandRetract` of the lift table do not hold
  times (their values are far outside the lift window) and were not turned into events.
- The source files hold the initials of the participant in the field `name`; they are not copied
  into the BIDS files (they remain in the original files under `sourcedata/`).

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
"""

if __name__ == "__main__":
    {"convert": convert}[sys.argv[1]](*sys.argv[2:])
