"""Logging filters that keep record contents out of logs.

Search terms travel in query strings (for example ?q=sarah), and the dev
server logs every request line. This filter strips query strings so names
and amounts never reach the log.
"""
import logging
import re

_QUERY = re.compile(r"\?[^\s\"']*")


def _redact(value):
    if isinstance(value, str):
        return _QUERY.sub("?[redacted]", value)
    return value


class RedactQueryStrings(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = _redact(record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(_redact(arg) for arg in record.args)
        return True
