"""Fit the camera and the tactical controls using the same invertible transform."""

from dataclasses import dataclass

import pygame as pg

from .combat_camera import BOARD
from .window_layout import WindowLayout


@dataclass(frozen=True)
class Regions:
    field: pg.Rect
    inspector: pg.Rect
    stacked: bool


def dock_height(width, height):
    return 102 if width < 810 else 72 if height >= 800 else 60


def regions(width, height):
    top = 74 if height >= 800 else 60
    dock = dock_height(width, height)
    # In a tall window the two readouts share a row underneath the map.
    stacked = width < 810 or (height >= 0.85 * width and height >= 900)
    room = height - top - dock
    if stacked:
        band = min(480, max(312, room - round(width * BOARD.h / BOARD.w) - 74))
        field = pg.Rect(0, top, width, room - band)
        inspector = pg.Rect(0, field.bottom, width, band)
    else:
        side = max(270, min(366, round(0.213 * width)))
        field = pg.Rect(0, top, width - side, room)
        inspector = pg.Rect(field.right, top, side, room)
    return Regions(field, inspector, stacked)


def battle_layout(source, available):
    width, height = max(540 if available[1] >= 735 else 810, available[0]), max(510, available[1])
    field = regions(width, height).field
    # Leave space for zoom controls and the log, even at ultrawide ratios.
    factor = min((field.w - 2) / BOARD.w, (field.h - 68) / BOARD.h)
    left = (field.w - BOARD.w * factor) / 2
    top = field.top + (field.h - BOARD.h * factor) / 2
    return WindowLayout.for_view(
        source,
        (width, height),
        fixed_x=(BOARD.left, source[0] - BOARD.right, left, width - field.w + left),
        fixed_y=(BOARD.top, source[1] - BOARD.bottom, top, height - top - BOARD.h * factor),
    )
