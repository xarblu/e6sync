import logging

from datetime import datetime
from pathlib import Path
from typing import Any
from collections.abc import Iterable

logger = logging.getLogger(__name__)


def date2path(date: datetime) -> Path:
    """
    Convert a time.struct_time to a Path of form YYYY/MM/DD
    :param date  A date
    """
    return (Path(str(date.year).rjust(4, "0"))
            / Path(str(date.month).rjust(2, "0"))
            / Path(str(date.day).rjust(2, "0")))


def exiftool_sanitize(s: Any) -> str | None | list[str | None | list]:
    """
    Sanitize exiftool values expected to be string

    Iterabled (except str) will have this functions called on each element,
    recursively sanitizing every element.

    None is returned unchanged, anything else will be stringified

    :param s  Exiftool "strings"
    """
    if s is None:
        return None

    if isinstance(s, Iterable) and not isinstance(s, str):
        return [exiftool_sanitize(x) for x in s]

    # to find more weirdness:
    # e6sync ... --log debug |& tee e6sync.log
    # perl -e 'my $current; my $new; while (my $line = <>) { if ($line =~ /^DEBUG:e6sync.storage.sidecar_manager:Current: (.*)$/) { $current = $1; } if ($line =~ /^DEBUG:e6sync.storage.sidecar_manager:New: (.*)$/) { $new = $1; if ($current ne $new) { print "Diff:\n$current\n$new\n\n"; } } }' < e6sync.log

    # exiftool decides to encode items as int/float in their json response
    # if they are pure numbers e.g. for year numbers
    s = str(s)

    # for some reason exiftool escapes some chars
    # in the sidecar's XML and thus in its json response
    # so we need to manually remove those \
    # we'll do this conservatively on an as-needed basis
    # to avoid issuses with chars that need escaping
    for char in ["$", "@"]:
        s = s.replace(f"\\{char}", char)

    # hex encoded chars like \xa0 (non breaking space)
    # get double escaped (\\xa0) in exiftool's response
    s_bytes = s.encode("utf-8")
    s_bytes_san = b""
    idx = 0
    while idx < len(s_bytes):
        # not an escape sequence
        if (seq := s_bytes[idx:idx+1]) != b"\\":
            s_bytes_san += seq
            idx += len(seq)
            continue

        # literal (escaped) \
        if (seq := s_bytes[idx:idx+2]) != b"\\x":
            s_bytes_san += seq
            idx += len(seq)
            continue

        # convert escape sequence to utf-8
        # if that fails just keep it escaped (but warn)
        seq = s_bytes[idx:idx+4]
        idx += 4
        try:
            utf_8 = (bytes.fromhex(seq[2:].decode("utf-8"))
                     .decode("ISO-8859-1")
                     .encode("utf-8"))
            s_bytes_san += utf_8
        except Exception:
            logger.warn(f"Ignoring bad escape sequence: {repr(seq)}")
            s_bytes_san += seq

    s = s_bytes_san.decode("utf-8")

    return s


def exiftool_cstr(s: str) -> bytes:
    """
    Make string compatible with exiftool's #[CSTR] directive
    :param s  A string
    :return   A "line" of bytes
    """
    # escape subset of
    # https://docs.python.org/3/reference/lexical_analysis.html#escape-sequences
    s = s.replace("\\", "\\\\")
    s = s.replace("\a", "\\a")
    s = s.replace("\b", "\\b")
    s = s.replace("\f", "\\f")
    s = s.replace("\n", "\\n")
    s = s.replace("\r", "\\r")
    s = s.replace("\t", "\\t")
    s = s.replace("\v", "\\v")

    return b"#[CSTR]" + s.encode("utf-8") + b"\n"
