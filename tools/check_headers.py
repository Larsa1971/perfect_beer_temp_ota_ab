#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Check the working copies of files tracked on the source branch."""
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
COPYRIGHT = 'SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist'
LICENSE = 'SPDX-License-Identifier: AGPL-3.0-or-later'


def check(path, text):
    lines = text.splitlines()
    expected = []
    if path.name.endswith(('.py', '.py.example')):
        micro = path.parts[0] in ('app', 'device') or path.name == 'device_probe.py'
        expected.append('#!/usr/bin/env ' + ('micropython' if micro else 'python3'))
    elif path.suffix == '.sh':
        expected.append('#!/bin/sh')
    if path.suffix == '.md':
        expected.extend(['<!--', COPYRIGHT, LICENSE, '-->'])
    else:
        expected.extend(['# ' + COPYRIGHT, '# ' + LICENSE])
    if lines[:len(expected)] != expected:
        return f'{path}: expected header\n' + '\n'.join(expected)


def main():
    files = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT)
    failed = False
    for name in files.split(b'\0'):
        path = Path(os.fsdecode(name))
        if not name or path == Path('LICENSE') or path.suffix in ('.json', '.sig'):
            continue
        error = check(path, (ROOT / path).read_text(encoding='utf-8'))
        if error:
            print(error, file=sys.stderr)
            failed = True
    return int(failed)


if __name__ == '__main__':
    sys.exit(main())
