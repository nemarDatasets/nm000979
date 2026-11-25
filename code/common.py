"""Shared pieces of the BIDS converters: one recording, events, dataset-level files."""

from contextlib import contextmanager
import datetime
import hashlib
import json
import os
import shutil
from pathlib import Path

import mne_bids
import pandas as pd
from mne_bids import update_sidecar_json, write_raw_bids

DATA = Path(os.environ["NEMAR_SIX_DATA"])
HERE = Path(__file__).parent

EVENT_COLUMNS = {
    "onset": {"Description": "Onset of the event from the first stored sample.", "Units": "s"},
    "duration": {"Description": "Duration of the event; 0 marks an instant.", "Units": "s"},
    "sample": {"Description": "Onset of the event in samples; the first sample is 0."},
    "trial_type": {"Description": "Name of the event."},
}


def bids_root(code):
    root = DATA / "bids" / code
    root.mkdir(parents=True, exist_ok=True)
    return root


def write_recording(raw, bids_path, fmt, sidecar=None, events=None, event_columns=None):
    """Write one recording, then its eeg.json additions and its events files.

    ``events`` is a DataFrame with onset (s), duration (s), trial_type and any
    dataset-specific columns; ``event_columns`` describes those extra columns.
    """
    kwargs = {"physical_range": "channelwise"} if fmt == "BDF" else {}
    write_raw_bids(raw, bids_path, format=fmt, allow_preload=True, overwrite=True, verbose="error", **kwargs)
    if fmt == "BDF":
        ch_path = bids_path.copy().update(suffix="channels", extension=".tsv").fpath
        ch = pd.read_csv(ch_path, sep="\t", keep_default_na=False, dtype=str)
        ch.loc[(ch["type"] == "EEG") & (ch["units"] == "V"), "units"] = "µV"
        ch.to_csv(ch_path, sep="\t", index=False)
    if sidecar:
        update_sidecar_json(bids_path.copy().update(suffix="eeg", extension=".json"), sidecar)
    if events is None:
        return
    events = events.sort_values("onset", kind="stable").reset_index(drop=True)
    events.insert(3, "sample", (events["onset"] * raw.info["sfreq"]).round().astype(int))
    events_path = bids_path.copy().update(suffix="events", extension=".tsv").fpath
    events.to_csv(events_path, sep="\t", index=False, na_rep="n/a", float_format="%.10g")
    columns = {**EVENT_COLUMNS, **(event_columns or {})}
    missing = set(events.columns) - set(columns)
    assert not missing, f"event columns without a description: {missing}"
    events_path.with_suffix(".json").write_text(
        json.dumps({c: columns[c] for c in events.columns}, indent=2)
    )


def file_hash(path, algo="sha256"):
    h = hashlib.new(algo)
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 24), b""):
            h.update(block)
    return h.hexdigest()


def sha256(path):
    return file_hash(path, "sha256")


@contextmanager
def preserve_dataset_files(root):
    """Snapshot and restore dataset-level files around single-participant runs."""
    names = ("participants.tsv", "participants.json", "README", "README.md", "dataset_description.json")
    saved = {n: (root / n).read_bytes() for n in names if (root / n).exists()}
    try:
        yield
    finally:
        for n in names:
            p_ = root / n
            if n in saved:
                p_.write_bytes(saved[n])
            elif p_.exists():
                p_.unlink()


def copy_sourcedata(root, source_name, skip=(), source=None, license_name=None):
    """Copy the original files into sourcedata/ and record where they came from."""
    out = root / "sourcedata"
    prov_path = out / "sourcedata_provenance.json"
    # Preserve curated provenance if identifier-containing files were already removed by compliance pass
    if prov_path.exists():
        existing = json.loads(prov_path.read_text())
        if "removed_files" in existing:
            return
    manifest = json.loads((DATA / "src" / f"{source_name}.manifest.json").read_text())
    files = []
    for entry in manifest:
        if entry["name"] in skip:
            continue
        dest = out / entry["name"]
        dest.parent.mkdir(parents=True, exist_ok=True)
        src_file = DATA / "src" / source_name / entry["name"]
        if not (dest.exists() and dest.stat().st_size == entry["bytes"] and file_hash(dest, entry["algo"]) == entry["checksum"]):
            shutil.copyfile(src_file, dest)
        assert dest.stat().st_size == entry["bytes"], entry["name"]
        got_upstream = file_hash(dest, entry["algo"])
        assert got_upstream == entry["checksum"], f"checksum mismatch for {entry['name']}: {got_upstream} != {entry['checksum']}"
        files.append(
            {
                "file": entry["name"],
                "bytes": entry["bytes"],
                "sha256": got_upstream if entry["algo"] == "sha256" else sha256(dest),
                f"upstream_{entry['algo']}": entry["checksum"],
                "url": entry["url"],
            }
        )
    total = sum(f["bytes"] for f in files)
    retrieved = manifest[0].get("retrieved") or datetime.date.today().isoformat()
    provenance = {
        "retrieved": retrieved,
        "retrieved_by": "code/fetch.py (checksums verified against the repository's values)",
        "source": source or manifest[0].get("collection_source") or manifest[0]["source"],
        "license": license_name or manifest[0]["license"],
        "not_copied": sorted(skip),
        "n_files": len(files),
        "total_bytes": total,
        "files": files,
    }
    (out / "sourcedata_provenance.json").write_text(json.dumps(provenance, indent=1))
    (out / "README.md").write_text(
        "# sourcedata: original distribution\n\n"
        "Unmodified original files of this dataset as distributed upstream. They are included\n"
        "so that the deposit carries its own provenance.\n\n"
        f"- Source: {provenance['source']}\n"
        f"- Retrieved: {provenance['retrieved']}\n"
        f"- Files: {len(files)} ({total / 1e6:.1f} MB)\n"
        f"- License: {provenance['license']}\n\n"
        "File contents and names are byte-for-byte as retrieved. Per-file SHA-256 checksums,\n"
        "the checksums published by the repository and the download URLs are in\n"
        "`sourcedata_provenance.json`.\n"
    )


def finish_dataset(root, description, readme, participants, participant_columns, source_name,
                   scripts, skip_sources=()):
    """Write the dataset-level files once all recordings are written."""
    desc_path = root / "dataset_description.json"
    base = json.loads(desc_path.read_text())
    generated_by = {
        "Name": "mne-bids",
        "Version": mne_bids.__version__,
        "Description": "Converted from the original files with the scripts in code/.",
        "CodeURL": "https://github.com/mne-tools/mne-bids",
    }
    desc = {
        "Name": description["Name"],
        "BIDSVersion": base["BIDSVersion"],
        "DatasetType": "derivative",
        **{k: v for k, v in description.items() if k != "Name"},
        "GeneratedBy": [generated_by],
    }
    desc_path.write_text(json.dumps(desc, indent=2, ensure_ascii=False) + "\n")
    if (root / "README").exists():  # default file of mne-bids, replaced by README.md
        (root / "README").replace(root / "README.md")
    (root / "README.md").write_text(readme.strip() + "\n")
    participants.to_csv(root / "participants.tsv", sep="\t", index=False, na_rep="n/a")
    missing = set(participants.columns) - set(participant_columns)
    assert not missing, f"participant columns without a description: {missing}"
    (root / "participants.json").write_text(json.dumps(participant_columns, indent=2))
    (root / ".bidsignore").write_text("*_lockfile.json\n.nemar/\n")
    code = root / "code"
    code.mkdir(exist_ok=True)
    for script in [*scripts, "common.py", "fetch.py", "run.sh"]:
        shutil.copyfile(HERE / script, code / script)
    copy_sourcedata(root, source_name, skip_sources)


PARTICIPANT_COLUMNS = {
    "participant_id": {"Description": "Unique participant identifier"},
    "age": {"Description": "Age of the participant at time of testing", "Units": "years"},
    "sex": {"Description": "Sex of the participant", "Levels": {"F": "female", "M": "male"}},
    "hand": {
        "Description": "Handedness of the participant",
        "Levels": {"R": "right", "L": "left", "A": "ambidextrous"},
    },
    "group": {"Description": "Group the participant belonged to"},
    "species": {"Description": "Species of the participant (binomial name)"},
    "source_id": {"Description": "Identifier of the participant in the original files"},
}


def participants_table(rows):
    """rows: list of dicts; missing age/sex/hand become n/a."""
    frame = pd.DataFrame(rows)
    for column in ("age", "sex", "hand"):
        if column not in frame:
            frame[column] = "n/a"
    frame["species"] = "homo sapiens"
    first = ["participant_id", "age", "sex", "hand", "group", "species", "source_id"]
    return frame[first + [c for c in frame.columns if c not in first]]
