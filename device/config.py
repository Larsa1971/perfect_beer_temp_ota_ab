#!/usr/bin/env micropython
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

GITHUB_OWNER = 'Larsa1971'
GITHUB_REPO = 'perfect_beer_temp_ota_ab'
GITHUB_REF = 'ota'  # dedicated public branch, flat branch name
SOCKET_TIMEOUT_S = 3
DOWNLOAD_TIMEOUT_MS = 30000
WIFI_TIMEOUT_MS = 20000
WDT_TIMEOUT_MS = 8000
TRIAL_TIMEOUT_MS = 60000
CONFIRM_AFTER_MS = 10000
OTA_INTERVAL_MS = 43200000
from config_hw import RECOVERY_GPIO as RECOVERY_PIN
