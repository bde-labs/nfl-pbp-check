# nfl-pbp-check

Offline consistency checker for synthetic 372-column nflverse-format play-by-play CSV files.

[![Checks](https://github.com/bde-labs/nfl-pbp-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/nfl-pbp-check/actions/workflows/checks.yml) ![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.11+, zero dependencies):

```sh
# Run without installing
uvx --from git+https://github.com/bde-labs/nfl-pbp-check nfl-pbp-check path/to/pbp.csv

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/nfl-pbp-check
nfl-pbp-check --json path/to/pbp.csv

# Or clone the repository and run on a bundled sample
git clone https://github.com/bde-labs/nfl-pbp-check.git && cd nfl-pbp-check
python3 -B -m nfl_pbp_check samples/synthetic-valid.csv
```

The bundled synthetic sample exits 0:

```
summary: files=1 errors=0 warnings=0 info=0
```

## Overview

An offline engineering demo for checking made-up synthetic play-by-play rows. The bundled samples contain no real play. Python 3.11 or later is required; there are no third-party dependencies.

Run `python3 -B -m nfl_pbp_check [--json] [--columns FILE] FILE...` on local plain UTF-8 CSV files. A columns file contains one unique column name per line. Exit codes are 0 for no errors, 1 for findings with errors, 2 for input or usage errors, and 3 for an unexpected internal error. Run `bash check` to run the tests and sample checks.

The 372-column data layout belongs to the nflverse project under CC BY 4.0. Credit to [nflverse-data](https://github.com/nflverse/nflverse-data) and the [nflreadr data dictionary](https://nflreadr.nflverse.com/articles/dictionary_pbp.html).

This project is not affiliated with the NFL or nflverse. The NFL's own rights in underlying game data were not verified, so this project holds only invented rows and column names, never a copy of any season file. A passing file is internally consistent, not guaranteed accurate. No betting, pick, or prediction use is supported.

## Contributing

Bug reports, edge cases, and pull requests are welcome via [GitHub Issues](https://github.com/bde-labs/nfl-pbp-check/issues) and [Discussions](https://github.com/bde-labs/nfl-pbp-check/discussions). Run `bash check` before submitting changes.
