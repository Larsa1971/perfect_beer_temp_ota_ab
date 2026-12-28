#!/usr/bin/env micropython
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Factory values. Runtime settings are loaded before controller startup."""
LOW_TEMP_MIN = 27
LOW_TEMP_MAX = 28
HIGH_TEMP_MIN = 26.5
HIGH_TEMP_MAX = 27.5
HIGH_TEMP_ALARM = 29
SAMPLE_MS = 2000
HOURS = 6
MAXLEN = HOURS * 3600000 // SAMPLE_MS
MAX_TIME = str(HOURS) + 'h'
MAX_BLINK = False
# Owner verified the 180 s minimum against this compressor’s datasheet.
MIN_OFF_MS = 180000
CHECK_INTERVAL_WIFI = 3
TIME_SYNC_REPEAT = 24
WIFI_RETRY_S = 30
NTP_RETRY_S = 5
NTP_MAX_S = 300
AUTO_OTA = True
LOG_ENABLED = True
LOG_DAYS = 30
GC_SECONDS = 3
OTA_MINUTES_DEFAULT = 720
WEB_NAME = 'Perfect Beer Temp'
WEB_BREDD = 700
