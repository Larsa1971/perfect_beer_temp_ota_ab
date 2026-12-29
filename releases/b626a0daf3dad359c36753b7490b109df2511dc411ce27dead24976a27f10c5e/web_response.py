#!/usr/bin/env micropython
# SPDX-FileCopyrightText: Copyright (C) 2026 Lars Lindqvist
# SPDX-License-Identifier: AGPL-3.0-or-later

import os

def html_escape(v):
    try:
        s = "" if v is None else str(v)
    except Exception:
        s = ""
    s = s.replace("&", "&amp;")
    s = s.replace("<", "&lt;")
    s = s.replace(">", "&gt;")
    s = s.replace('"', "&quot;")
    s = s.replace("'", "&#39;")
    return s


async def _awrite(writer, data):
    if isinstance(data, str):
        data = data.encode("utf-8")
    await writer.awrite(data)


async def _send_headers(writer, status_line="200 OK", content_type="text/plain; charset=utf-8",
                        extra_headers=None, content_length=None):
    if extra_headers is None:
        extra_headers = []

    await _awrite(writer, "HTTP/1.1 {}\r\n".format(status_line))
    await _awrite(writer, "Content-Type: {}\r\n".format(content_type))
    await _awrite(writer, "Cache-Control: no-store, no-cache, must-revalidate, max-age=0\r\n")
    await _awrite(writer, "Pragma: no-cache\r\n")
    await _awrite(writer, "Expires: 0\r\n")
    await _awrite(writer, "Connection: close\r\n")

    if content_length is not None:
        await _awrite(writer, "Content-Length: {}\r\n".format(int(content_length)))

    for h in extra_headers:
        await _awrite(writer, h)
        await _awrite(writer, "\r\n")

    await _awrite(writer, "\r\n")
    await writer.drain()


async def _send_bytes(writer, body_bytes, status_line="200 OK", content_type="text/plain; charset=utf-8",
                      extra_headers=None):
    await _send_headers(writer, status_line=status_line, content_type=content_type,
                        extra_headers=extra_headers, content_length=len(body_bytes))
    await _awrite(writer, body_bytes)
    await writer.drain()


async def _send_text(writer, text, status_line="200 OK", content_type="text/plain; charset=utf-8",
                     extra_headers=None):
    b = text.encode("utf-8")
    await _send_bytes(writer, b, status_line=status_line, content_type=content_type, extra_headers=extra_headers)


async def _send_file_stream(writer, full_path, content_type, status_line="200 OK",
                            extra_headers=None, chunk_size=1024):
    try:
        st = os.stat(full_path)
        size = st[6]
    except Exception:
        size = None

    await _send_headers(writer, status_line=status_line, content_type=content_type,
                        extra_headers=extra_headers, content_length=size)

    with open(full_path, "rb") as f:
        while True:
            buf = f.read(chunk_size)
            if not buf:
                break
            await writer.awrite(buf)

    await writer.drain()


def _http_error_body(status_code, body_html):
    reason = "Forbidden" if status_code == 403 else "Error"
    status_line = "{} {}".format(status_code, reason)
    return status_line, body_html.encode("utf-8"), "text/html; charset=utf-8"


#
