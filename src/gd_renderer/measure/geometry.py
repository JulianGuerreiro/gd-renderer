"""Convex clipping of rotated allocation boxes, independent of raster resolution."""

from math import cos, radians, sin

from .results import Overlap, Sides


def corners(element, bounds=None):
    b = bounds or Sides(0, 0, element.width, element.height)
    cx, cy = element.width / 2, element.height / 2
    c, s = cos(radians(element.angle)), sin(radians(element.angle))
    return [
        (element.x + cx + c * (x - cx) - s * (y - cy), element.y + cy + s * (x - cx) + c * (y - cy))
        for x, y in [(b.left, b.top), (b.right, b.top), (b.right, b.bottom), (b.left, b.bottom)]
    ]


def extent(points):
    x, y = zip(*points, strict=True)
    return Sides(min(x), min(y), max(x), max(y))


def area(points):
    return (
        abs(
            sum(
                x * v - y * u
                for (x, y), (u, v) in zip(points, points[1:] + points[:1], strict=True)
            )
        )
        / 2
    )


def clip(points, frame):
    for (x, y), (u, v) in zip(frame, frame[1:] + frame[:1], strict=True):
        if not points:
            break
        out = []
        a, b = points[-1]
        prev = (u - x) * (b - y) - (v - y) * (a - x)
        for i, j in points:
            cur = (u - x) * (j - y) - (v - y) * (i - x)
            if (cur < 0) != (prev < 0):
                t = prev / (prev - cur)
                out.append((a + t * (i - a), b + t * (j - b)))
            if cur >= 0:
                out.append((i, j))
            a, b, prev = i, j, cur
        points = out
    return points


def overlap(i, j, intersection, a, b):
    intersection = min(intersection, a, b)
    return Overlap(
        i, j, intersection, intersection / (a + b - intersection), intersection / min(a, b)
    )
