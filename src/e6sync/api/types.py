from dataclasses import (
    dataclass,
    is_dataclass,
    fields,
    Field,
)
from typing import (
    Optional,
    Any,
)
import logging

from e6sync.__about__ import __version__

USER_AGENT = f"e6sync/{__version__} (by xarblu on e621)"

logger = logging.getLogger(__name__)


@dataclass
class Base:
    def __post_init__(self) -> None:
        """
        Recursively init dataclasses
        """
        if not is_dataclass(self):
            return

        for field in fields(self):
            if (
                is_dataclass(field.type) and
                isinstance(field.type, type) and
                not isinstance(self.__dict__[field.name], field.type)
            ):
                assert isinstance(self.__dict__, dict)

                try:
                    self.__dict__[field.name] = \
                            field.type(**self.__dict__[field.name])
                except TypeError:
                    logger.error(f"Could not construct {field.type}"
                                 f" from {self.__dict__[field.name]}")
                    raise


@dataclass
class E621PostFileOriginal(Base):
    width: int
    height: int
    url: str


@dataclass
class E621PostFilePreview(Base):
    width: int
    height: int
    jpg: str
    webp: str


@dataclass
class E621PostFileVideo(Base):
    has: bool
    original: dict


@dataclass
class E621PostFilesMeta(Base):
    md5: str
    ext: int
    size: int
    duration: float | None
    has_sample: bool


@dataclass
class E621PostFiles(Base):
    """
    E621Post.files field
    """
    meta: E621PostFilesMeta
    original: E621PostFileOriginal
    preview: E621PostFilePreview
    sample: E621PostFilePreview
    video: E621PostFileVideo | None = None


@dataclass
class E621Post(Base):
    """
    An e621 post object as returned by /posts.json
    https://e621.net/wiki_pages/2425#posts_list
    """
    id: int
    created_at: str
    updated_at: str
    files: E621PostFiles
    tags: list[str]
    locked_tags: dict
    change_seq: dict
    flags: dict
    rating: str
    sources: dict
    pools: dict
    relationships: dict
    description: str
    stats: dict
    has: dict
    approver_id: Optional[int] = None
    uploader_id: Optional[int] = None
    uploader_name: Optional[str] = None
    duration: Optional[float] = None
