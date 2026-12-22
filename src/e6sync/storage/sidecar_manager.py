from __future__ import annotations

import json
import logging

from datetime import datetime
from pathlib import Path
from random import randint
from subprocess import Popen, PIPE, DEVNULL
from typing import Annotated
from typing import Any
from pydantic import BaseModel
from collections.abc import Iterable

from e6sync.api import E621Post

from .types import AssetChange

logger = logging.getLogger(__name__)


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


class ExifData(BaseModel):
    """
    Class for exif data we manage
    """

    # exif tags
    DateTimeOriginal: datetime | None = None
    Description: str | None = None
    TagsList: list[str] = []

    @staticmethod
    def fromPost(post: E621Post) -> ExifData:
        """
        Parse E621 post to ExifData
        """
        DateTimeOriginal = post.created_at
        Description = post.description if post.description != "" else None
        TagsList = post.tags

        return ExifData(
            DateTimeOriginal=DateTimeOriginal,
            Description=Description,
            TagsList=TagsList,
        )

    @staticmethod
    def fromExiftool(post: dict[str, Any]) -> ExifData:
        """
        Parse exiftool json ouput to ExifData
        """
        DateTimeOriginal = exiftool_sanitize(
            post.get("DateTimeOriginal")
        )

        Description = exiftool_sanitize(
            post.get("Description")
        )

        TagsList = exiftool_sanitize(
            post.get("TagsList")
        )
        if TagsList is None:
            TagsList = []

        # pydantic coerces these, type mismatch is expected
        return ExifData(
            DateTimeOriginal=DateTimeOriginal,  # type: ignore[arg-type]
            Description=Description,  # type: ignore[arg-type]
            TagsList=TagsList,  # type: ignore[arg-type]
        )

    def asExiftoolArgs(self) -> list[str]:
        """
        Create a list of exiftool args representing this ExifData
        """
        args: list[str] = []

        if self.DateTimeOriginal is not None:
            fmt: str = "%Y:%m:%d %H:%M:%S.%f%z"
            args += ["-DateTimeOriginal="
                     + self.DateTimeOriginal.strftime(fmt)]

        if self.Description is not None:
            args += ["-Description=" + self.Description]

        if self.TagsList is not None:
            args += ["-TagsList=" + tag for tag in self.TagsList]

        return args

    def equals(self, other: ExifData) -> bool:
        """
        Compare exif data with these rules:
        - DateTimeOriginal, Description -> must match exactly
        - TagsList -> count must match, order does not matter
        """
        if self.DateTimeOriginal != other.DateTimeOriginal:
            return False

        if self.Description != other.Description:
            return False

        if len(self.TagsList) != len(other.TagsList):
            return False

        if set(self.TagsList) != set(other.TagsList):
            return False

        return True


class SidecarManager:
    """
    Class to manage XMP sidecar files with exiftool
    """

    exiftool: Annotated[Popen, "exiftool process"]

    def __init__(self) -> None:
        """
        Constructor
        """
        self.exiftool = Popen(
            [
                "exiftool",
                "-stay_open", "True",
                "-@", "-"
            ],
            stdin=PIPE,
            stdout=PIPE,
            stderr=DEVNULL
        )

    def __del__(self) -> None:
        """
        Desctructor
        """
        # let exiftool finish (with 30s timeout), then kill it
        if (stdin := self.exiftool.stdin) is not None:
            stdin.write("-stay_open\nFalse\n".encode("utf-8"))
            stdin.flush()
        else:
            logger.error("exiftool stdin is bad")

        try:
            self.exiftool.wait(30)
        except TimeoutError:
            self.exiftool.kill()

    def _exiftoolSubmit(self, args: list[str]) -> Any:
        """
        Submit args to exiftool,
        """

        # call id send with -executeNUM and expected in {readyNUM}
        # we'll throw this in here for 2 reasons:
        # - avoids shenanigans with verbosity options according to
        #   exiftool manpage (essentially ensures {readyNUM is always sent})
        # - decreases likelyhood of falsely matching {ready} e.g.
        #   if for whatever reason Description contains it
        #   (if there still is a bad match json.loads() should just
        #   throw an error though because there most likely will be an
        #   unclosed string)
        call_id: int = randint(1000, 9999)

        default_args: list[str] = [
            "-j",
            f"-execute{call_id}",
        ]

        logger.debug(f"exiftool call {call_id}: {args}")

        if (stdin := self.exiftool.stdin) is not None:
            for arg in args + default_args:
                # exiftool -@ ARGFILE:
                # for lines beginning with "#[CSTR]" the
                # rest of the line is treated as a C string
                # allowing standard C escape sequences such as "\n"
                #
                # without this newlines stay escaped e.g. in Description
                stdin.write(exiftool_cstr(arg))
            stdin.flush()
        else:
            logger.error("exiftool stdin is bad")

        if (stdout := self.exiftool.stdout) is not None:
            # read until '\n{ready}'
            # not sure if there's a better way...
            # most read operations block indefinetly
            # because technically EOF is never reached
            response: bytes = b""
            ready: bytes = ("{ready" + str(call_id) + "}").encode("utf-8")
            while True:
                response += stdout.read(1)
                if response[-len(ready):] == ready:
                    break

            # we expect json so strip() doesn't remove anthing valuable
            decoded = response[:-len(ready)].decode("utf-8").strip()

            logger.debug(f"exiftool response: {decoded}")

            if decoded:
                return json.loads(decoded)
            else:
                return None
        else:
            logger.error("exiftool stdout is bad")

    def read_sidecar(self, sidecar: Path) -> ExifData:
        """
        Read a XMP file
        :param sidecar  A XMP sidecar file
        :return json  exiftool -j output as ExifData
        """
        if not sidecar.is_file():
            return ExifData()

        dateformat = ["-d", "%Y-%m-%dT%H:%M:%S%3f%:z"]

        args: list[str] = [*dateformat, str(sidecar)]

        return ExifData.fromExiftool(self._exiftoolSubmit(args)[0])

    def update_sidecar(self, post: E621Post, sidecar: Path) -> AssetChange:
        """
        Write post metadata to an XMP Sidecar
        :param post     An E621Post object
        :param sidecar  XMP Sidecar file to write
        :return         AssetChanged.UNCHANGED if not updated
                        AssetChange.UPDATED if updated
        """
        current_exif: ExifData = self.read_sidecar(sidecar)
        new_exif: ExifData = ExifData.fromPost(post)

        # meta-tag to find managed assets
        if (tags := new_exif.TagsList) is None:
            tags = []

        if "{e6sync}" not in tags:
            tags.append("{e6sync}")

        logger.debug(f"Current: {current_exif}")
        logger.debug(f"    New: {new_exif}")

        # speedup: skip if there is no changed info
        if current_exif.equals(new_exif):
            logger.debug(f"Skipped sidecar: {sidecar} - already up-to-date")
            return AssetChange.UNCHANGED

        logger.debug(f"Creating/Updating sidecar: {sidecar}")

        args: list[str] = []

        # exif options
        args += new_exif.asExiftoolArgs()

        # file options
        args += ["-overwrite_original", str(sidecar)]

        self._exiftoolSubmit(args)

        return AssetChange.UPDATED
