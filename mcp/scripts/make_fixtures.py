"""Copy a small, deterministic selection of EBD data files into the test fixtures.

Usage: python scripts/make_fixtures.py <data_dir> <out_dir>
       (e.g. ``data`` -> ``tests/fixtures/data``)

The selection below was found with a throwaway finder script (see comments) and is hardcoded
so that regenerating the fixtures is reproducible.
"""

import shutil
import sys
from pathlib import Path

ROOT_FILES = ["format_versions.json"]

# (format version, file name) -> reason
SELECTION: dict[str, list[str]] = {
    "FV2610": [
        # PID 55003 -> E_0622/E_0623/E_0624 (PID index tests); E_0622 has ebd_references and an A07 outcome code.
        "E_0622.json",
        "E_0623.json",
        "E_0624.json",
        # outcomes.json of E_0622 is the oracle for the outcome tests.
        "E_0622.outcomes.json",
        # tableless EBD (rows: []).
        "E_2000.json",
        # EBD with multi_step_instructions.
        "E_0210.json",
        "E_0210.outcomes.json",
        # small EBD where the code "A**" occurs in several sub_rows (code -> several steps).
        "E_0061.json",
        "E_0061.outcomes.json",
    ],
    "FV2304": [
        # converts to a graph without problems.
        "E_0305.json",
        # rebdhuhn.convert_table_to_graph raises EndeInWrongColumnError for this one.
        "E_0404.json",
    ],
}


def main(data_dir: Path, out_dir: Path) -> None:
    for name in ROOT_FILES:
        out_dir.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(data_dir / name, out_dir / name)
    for fv, files in SELECTION.items():
        (out_dir / fv).mkdir(parents=True, exist_ok=True)
        for name in files:
            shutil.copyfile(data_dir / fv / name, out_dir / fv / name)
    print(f"Copied {len(ROOT_FILES) + sum(len(f) for f in SELECTION.values())} files to {out_dir}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
