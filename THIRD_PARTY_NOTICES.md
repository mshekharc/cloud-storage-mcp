# Third-party notices

This package is licensed under the MIT License (see `LICENSE`). It includes
third-party code that remains under its own licence, listed below.

## mega.py

- Location in this package: `src/cloud_storage_mcp/_mega/` (`__init__.py`, `mega.py`, `crypto.py`, `errors.py`)
- Upstream: https://github.com/odwyersoftware/mega.py
- Licence: Apache License, Version 2.0 — https://www.apache.org/licenses/LICENSE-2.0
- Vendored in 2026-06 because the PyPI `mega.py` package is unmaintained and does
  not install on modern Python/tenacity.
- Modifications: import paths adjusted so the code runs as the `_mega` subpackage.
  No functional changes.

Licensed under the Apache License, Version 2.0 (the "License"); you may not use
these files except in compliance with the License. You may obtain a copy of the
License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software distributed
under the License is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR
CONDITIONS OF ANY KIND, either express or implied. See the License for the
specific language governing permissions and limitations under the License.