"""Oriented boundaries of planar regions, with no artificial connecting edges."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Perforated:
    """Outer contour first, followed by oppositely wound inner contours."""
    rings: tuple


def rings(region):
    return region.rings if isinstance(region, Perforated) else (region,)


def region_of(contours):
    outer, *inner = contours
    return Perforated((outer, *inner)) if inner else outer


def transform(region, fn):
    return region_of(tuple(map(fn, ring)) for ring in rings(region))


def vertices(region):
    for ring in rings(region):
        yield from ring


def cycle(region):
    for ring in rings(region):
        yield from zip(ring, ring[1:]+ring[:1])
