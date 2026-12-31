"""Compile synthetic CSVRecord consumers against two Apache Commons CSV versions."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from contextvoyage.java_compatibility import check


def replay(folder):
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "Consumer.java"
        results = {}
        for method in ("getBytePosition", "getRecordNumber"):
            path.write_text(
                "import org.apache.commons.csv.CSVRecord;\nclass Consumer { long read(CSVRecord row) { return row."
                + method
                + "(); } }"
            )
            results[method] = check([path], folder / "csv-1.14.1.jar", folder / "csv-1.10.0.jar")
        try:
            check([path], folder / "csv-1.14.1.jar", folder / "csv-1.10.0.jar", [folder / "csv-1.10.0.jar"])
        except ValueError as error:
            if str(error) != "Dependency duplicates API classes":
                raise
            results["duplicate_rejected"] = True
        else:
            raise ValueError("Duplicate API dependency accepted")
        path.write_text(
            "import org.apache.commons.csv.CSVRecord; class Consumer { Object read(CSVRecord row) { return java.util.stream.Stream.of(row.getRecordNumber()).toList(); } }"
        )
        for release in (11, 17):
            results[str(release)] = check(
                [path], folder / "csv-1.14.1.jar", folder / "csv-1.10.0.jar", release=release
            )
        return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    print(json.dumps(replay(parser.parse_args().folder), indent=2))
