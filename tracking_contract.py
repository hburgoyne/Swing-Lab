"""Version 1 of the single-view tracker interface. No inference dependencies."""
from dataclasses import dataclass
from math import isfinite
from types import MappingProxyType
from typing import Mapping


LANDMARKS = frozenset(
    {f"{side}_{joint}" for side in ("left", "right")
     for joint in ("shoulder", "elbow", "wrist", "hip", "knee", "ankle", "foot")}
    | {"head", "neck", "neck_base", "thorax", "spine", "root", "grip", "shaft",
       "hosel", "heel", "toe", "toe_up", "toe_down", "head_center"}
)


@dataclass(frozen=True)
class Point:
    x: float
    y: float
    score: float

    def __post_init__(self):
        if not all(map(isfinite, (self.x, self.y, self.score))) or not 0 <= self.score <= 1:
            raise ValueError("Expected finite pixels and a score in [0, 1]")


@dataclass(frozen=True)
class FramePose:
    view: str
    frame_index: int
    arrival_s: float
    width: int
    height: int
    landmarks: Mapping[str, Point]

    def __post_init__(self):
        if self.view not in ("face", "line") or type(self.frame_index) is not int or self.frame_index < 0:
            raise ValueError("Invalid source frame")
        if not isfinite(self.arrival_s) or self.arrival_s < 0:
            raise ValueError("Invalid host arrival")
        if any(type(n) is not int or n < 1 for n in (self.width, self.height)):
            raise ValueError("Expected positive image dimensions")
        points = dict(self.landmarks)
        for name, p in points.items():
            if name not in LANDMARKS or not isinstance(p, Point):
                raise ValueError("Unsupported landmark")
            if not (0 <= p.x < self.width and 0 <= p.y < self.height):
                raise ValueError("Omit observations outside the source frame")
        object.__setattr__(self, "landmarks", MappingProxyType(points))
