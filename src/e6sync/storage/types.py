from dataclasses import dataclass
from typing import Annotated
from enum import Flag, auto


@dataclass
class StatCounter:
    """
    Repository stat counter
    """

    processed: Annotated[int, "Total processed assets"] = 0
    updated: Annotated[int, "Updated assets"] = 0
    new: Annotated[int, "New assets"] = 0

    def countAsset(self, change: AssetChange) -> None:
        """
        Count an AssetChange
        """
        self.processed += 1

        match change:
            case x if AssetChange.NEW in x:
                self.new += 1

            case x if AssetChange.UPDATED in x:
                self.updated += 1


class AssetChange(Flag):
    """
    Asset change status
    """
    UNCHANGED = auto()
    UPDATED = auto()
    NEW = auto()


class LocalAssetState(Flag):
    """
    State of a local asset
    """
    MISSING = auto()
    MD5_MISMATCH = auto()
    PRESENT = auto()
