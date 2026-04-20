import json
import os
import shutil
import time
from datetime import datetime
from json.decoder import JSONDecodeError
from pathlib import Path

import numpy as np

from config import config, log

PLATE_SHAPES = {96: (8, 12), 384: (16, 24), 1536: (32, 48)}

_TIMESTAMP_FORMATS = ("%Y-%m-%dT%H:%M:%SZZ", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S")


def _parse_timestamp(value: str) -> datetime:
    for fmt in _TIMESTAMP_FORMATS:
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(value.rstrip("Z"))
    except ValueError as e:
        raise ValueError(f"Unrecognized timestamp format: {value!r}") from e


def _next_available_path(path: Path) -> Path:
    if not path.exists():
        return path
    stem, suffix, parent = path.stem, path.suffix, path.parent
    for n in range(1, 1000):
        candidate = parent / f"{stem}.{n}{suffix}"
        if not candidate.exists():
            return candidate
    raise FileExistsError(f"Too many collisions for {path}")


class FileProcessor:

    def process(self, change_path: Path, parent_path: Path, settings_path: Path) -> None:
        # Wait for file write to complete
        init_size = -1
        while True:
            current_size = os.path.getsize(change_path)
            if current_size == init_size:
                break
            init_size = current_size
            time.sleep(2)

        with open(settings_path, "r") as json_file:
            try:
                json_settings = json.load(json_file)
            except JSONDecodeError as e:
                log.error("Improper JSON format in %s: %s", settings_path, e)
                return

        plate_format = json_settings.get("plate_format")
        shape = PLATE_SHAPES.get(plate_format)
        if shape is None:
            log.warning("Unsupported plate_format %r in %s; skipping", plate_format, settings_path)
            return
        data_blocks = np.zeros((len(json_settings["data_columns"]), *shape))
        plate_cols = shape[1]

        input_dict: dict = {}
        with open(change_path, "r") as input_file:
            header = input_file.readline().strip().split(",")
            input_dict["plate_barcode"] = header.index("plate_barcode")
            input_dict["plate_acquisition_timestamp"] = header.index("plate_acquisition_timestamp")
            input_dict["well-index"] = header.index("well-index")
            for column in json_settings["data_columns"]:
                try:
                    input_dict[column] = header.index(column)
                except (ValueError, KeyError) as e:
                    log.error("Invalid input column %s: %s", column, e)
                    return

            plate_barcode = ""
            date_obj = None
            for line_number, line in enumerate(input_file):
                split_line = line.split(",")
                split_line = [0.0 if item.strip() == "" else item for item in split_line]

                if line_number == 0:
                    plate_barcode = split_line[input_dict["plate_barcode"]]
                    plate_timestamp = split_line[input_dict["plate_acquisition_timestamp"]]
                    date_obj = _parse_timestamp(plate_timestamp)

                well_index_label = int(split_line[input_dict["well-index"]])
                row_idx = (well_index_label - 1) // plate_cols
                col_idx = (well_index_label - 1) % plate_cols

                for index, column in enumerate(json_settings["data_columns"]):
                    data_blocks[index, row_idx, col_idx] = split_line[input_dict[column]]

        base_name = f"{plate_barcode} {date_obj.strftime('%Y-%j-%H-%M')}"
        output_directory = parent_path.resolve()
        output_path = _next_available_path(output_directory / f"{base_name}.txt")
        if output_path.name != f"{base_name}.txt":
            log.warning("Output %s existed; writing to %s instead", f"{base_name}.txt", output_path.name)

        with open(output_path, "x") as output_file:
            output_file.write(f";HTS Barcode {plate_barcode}\n")
            output_file.write(f';{config["clairvoyance_pc"]}\n\n')
            for index, column in enumerate(json_settings["data_columns"]):
                output_file.write(f"{column}\n")
                for row_num in range(data_blocks.shape[1]):
                    line = "\t".join(map(str, data_blocks[index, row_num, ]))
                    output_file.write(line + "\n")
                output_file.write("\n")

        output_root = Path(config["output_root"]) / parent_path.name
        os.makedirs(output_root, exist_ok=True)
        shutil.copy(output_path, output_root / output_path.name)
        log.info("Processed %s -> %s", change_path, output_path.name)
