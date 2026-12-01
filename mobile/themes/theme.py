"""Identidade visual do aplicativo (mesmos tokens do portal WEB)."""

from __future__ import annotations

import flet as ft

PRIMARY = "#2563EB"
SUCCESS = "#16A34A"
WARNING = "#D97706"
DANGER = "#DC2626"

LIGHT = {
    "bg": "#F7F8FA",
    "surface": "#FFFFFF",
    "border": "#E4E4E7",
    "text": "#18181B",
    "muted": "#71717A",
    "hover": "#F4F4F5",
}
DARK = {
    "bg": "#0C0C0E",
    "surface": "#161618",
    "border": "#27272A",
    "text": "#F4F4F5",
    "muted": "#A1A1AA",
    "hover": "#222226",
}
PRIORITY_COLORS = {
    "urgent": DANGER,
    "high": WARNING,
    "medium": PRIMARY,
    "low": "#A1A1AA",
}


def palette(page: ft.Page) -> dict[str, str]:
    dark = page.theme_mode == ft.ThemeMode.DARK or (
        page.theme_mode == ft.ThemeMode.SYSTEM
        and page.platform_brightness == ft.Brightness.DARK
    )
    return DARK if dark else LIGHT


def _theme(colors: dict[str, str]) -> ft.Theme:
    return ft.Theme(
        color_scheme_seed=PRIMARY,
        font_family="Inter",
        use_material3=True,
        scaffold_bgcolor=colors["bg"],
        color_scheme=ft.ColorScheme(
            primary=PRIMARY, surface=colors["surface"], on_surface=colors["text"]
        ),
        navigation_bar_theme=ft.NavigationBarTheme(
            bgcolor=colors["surface"],
            indicator_color=ft.Colors.with_opacity(0.14, PRIMARY),
            elevation=0,
        ),
        divider_color=colors["border"],
    )


def apply(page: ft.Page, mode: str = "auto") -> None:
    page.fonts = {"Inter": "fonts/InterVariable.ttf"}
    page.theme = _theme(LIGHT)
    page.dark_theme = _theme(DARK)
    page.theme_mode = {"light": ft.ThemeMode.LIGHT, "dark": ft.ThemeMode.DARK}.get(
        mode, ft.ThemeMode.SYSTEM
    )
