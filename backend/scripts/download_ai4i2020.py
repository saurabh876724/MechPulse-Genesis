"""Download and verify the original AI4I 2020 CSV from the UCI archive."""

import argparse
import hashlib
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path


SOURCE_PAGE = "https://archive.ics.uci.edu/dataset/601/ai4i+2020+predictive+maintenance+dataset"
ARCHIVE_URL = "https://archive.ics.uci.edu/static/public/601/ai4i+2020+predictive+maintenance+dataset.zip"
DOI = "10.24432/C5HS5C"
LICENSE = "CC BY 4.0"
EXPECTED_COLUMNS = [
    "UDI", "Product ID", "Type", "Air temperature [K]", "Process temperature [K]",
    "Rotational speed [rpm]", "Torque [Nm]", "Tool wear [min]", "Machine failure",
    "TWF", "HDF", "PWF", "OSF", "RNF",
]


def download_dataset(destination: Path) -> dict[str, str | int]:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        print(f"Dataset already exists; preserving it: {destination}")
        with destination.open("rb") as handle:
            digest = hashlib.sha256(handle.read()).hexdigest()
        return {"status": "existing", "bytes": destination.stat().st_size, "sha256": digest}

    with tempfile.TemporaryDirectory(prefix="mechpulse-ai4i-") as temporary_directory:
        archive_path = Path(temporary_directory) / "ai4i2020.zip"
        request = urllib.request.Request(ARCHIVE_URL, headers={"User-Agent": "MechPulse-AI4I-Downloader/1.0"})
        print(f"Downloading the official UCI archive: {ARCHIVE_URL}")
        with urllib.request.urlopen(request, timeout=60) as response, archive_path.open("wb") as handle:
            while chunk := response.read(1024 * 1024):
                handle.write(chunk)

        with zipfile.ZipFile(archive_path) as archive:
            members = [name for name in archive.namelist() if Path(name).name == "ai4i2020.csv"]
            if len(members) != 1:
                raise ValueError(f"Expected one ai4i2020.csv in the archive, found {len(members)}")
            csv_bytes = archive.read(members[0])

        header = csv_bytes.splitlines()[0].decode("utf-8-sig")
        if header.strip().split(",") != EXPECTED_COLUMNS:
            raise ValueError("Downloaded CSV header does not match the official AI4I schema")
        if destination.exists():
            raise FileExistsError(f"Refusing to overwrite a file created during download: {destination}")

        with destination.open("xb") as handle:
            handle.write(csv_bytes)

    digest = hashlib.sha256(csv_bytes).hexdigest()
    print(f"Saved unchanged original CSV: {destination}")
    print(f"Source: {SOURCE_PAGE}")
    print(f"DOI: {DOI} | License: {LICENSE}")
    print(f"Bytes: {len(csv_bytes)} | SHA-256: {digest}")
    return {"status": "downloaded", "bytes": len(csv_bytes), "sha256": digest}


def main() -> int:
    project_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=project_root / "backend" / "data" / "raw" / "ai4i2020.csv",
        help="Destination CSV path (default: backend/data/raw/ai4i2020.csv)",
    )
    arguments = parser.parse_args()
    try:
        download_dataset(arguments.output.resolve())
    except (OSError, urllib.error.URLError, ValueError, zipfile.BadZipFile) as error:
        print(f"Dataset download failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
