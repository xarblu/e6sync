from datetime import datetime
from pydantic import BaseModel
import logging

from e6sync.__about__ import __version__

USER_AGENT = f"e6sync/{__version__} (by xarblu on e621)"

logger = logging.getLogger(__name__)


class E621PostFileOriginal(BaseModel):
    width: int
    height: int
    url: str


class E621PostFilePreview(BaseModel):
    width: int
    height: int
    jpg: str
    webp: str


class E621PostFileVideo(BaseModel):
    has: bool
    original: dict


class E621PostFilesMeta(BaseModel):
    md5: str
    ext: str
    size: int
    duration: float | None
    has_sample: bool


class E621PostFiles(BaseModel):
    """
    E621Post.files field
    """
    meta: E621PostFilesMeta
    original: E621PostFileOriginal
    preview: E621PostFilePreview
    sample: E621PostFilePreview
    video: E621PostFileVideo | None = None  # video only


class E621PostRelationships(BaseModel):
    parent_id: int | None
    children: list[int]


class E621PostStatsScore(BaseModel):
    up: int
    down: int
    total: int


class E621PostStats(BaseModel):
    score: E621PostStatsScore
    fav_count: int
    is_favorited: bool
    vote: int
    comment_count: int
    hotness: float


class E621PostHas(BaseModel):
    parent: bool
    children: bool
    active_children: bool
    notes: bool
    sample: bool


class E621PostFlags(BaseModel):
    pending: bool
    flagged: bool
    note_locked: bool
    status_locked: bool
    rating_locked: bool
    deleted: bool


class E621Post(BaseModel):
    """
    An e621 post object as returned by /posts.json
    https://e621.net/wiki_pages/2425#posts_list
    """
    id: int
    created_at: datetime
    updated_at: datetime
    change_seq: int
    files: E621PostFiles
    uploader_id: int
    uploader_name: str
    approver_id: int | None
    stats: E621PostStats
    flags: E621PostFlags
    has: E621PostHas
    relationships: E621PostRelationships
    pools: list[int]
    rating: str
    locked_tags: list[str]
    sources: list[str]
    description: str
    tags: list[str]
    duration: float | None = None  # video only
