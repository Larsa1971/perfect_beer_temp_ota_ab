#!/bin/sh
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

set -eu
cd "$(dirname "$0")/.."
python3 tools/check_headers.py
python3 -m unittest discover -s tests -v
python3 -m compileall -q device app tools tests
