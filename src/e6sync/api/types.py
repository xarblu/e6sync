from dataclasses import dataclass
from typing import Optional

from e6sync.__about__ import __version__

USER_AGENT = f"e6sync/{__version__} (by xarblu on e621)"


@dataclass
class E621PostFile:
    """
    E621Post.file field
    """
    width: int
    height: int
    ext: int
    size: int
    md5: str
    url: str


@dataclass
class E621Post:
    """
    An e621 post object as returned by /posts.json
    https://e621.net/wiki_pages/2425#posts_list
    """
    id: int
    created_at: str
    updated_at: str
    file: E621PostFile
    preview: dict
    sample: dict
    score: dict
    tags: dict
    locked_tags: dict
    change_seq: dict
    flags: dict
    rating: str
    fav_count: int
    sources: dict
    pools: dict
    relationships: dict
    description: str
    comment_count: int
    is_favorited: bool
    has_notes: bool
    vote: int
    approver_id: Optional[int] = None
    uploader_id: Optional[int] = None
    uploader_name: Optional[str] = None
    duration: Optional[float] = None

    def __post_init__(self) -> None:
        """
        Init nested dataclasses
        """
        if not isinstance(self.file, E621PostFile):
            self.file = E621PostFile(**self.file)
