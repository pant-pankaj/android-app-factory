"""Design tokens derived from one client's brand.

The Factory has one *method* for turning a brand into tokens; the tokens themselves
come from the client's colours and personality, so no two clients share a palette,
type scale or shape language unless their brands really are alike. Text colours are
adjusted until they meet WCAG AA contrast (4.5:1), and every pair is recorded.
"""

from __future__ import annotations

import colorsys

# Personality -> shape, type and spacing language. These are starting points the
# designer can change in DESIGN_SYSTEM.md; they are not a house style.
PERSONALITIES: dict[str, dict] = {
    "calm": {
        "radius": (6, 12, 20), "base_size": 16, "ratio": 1.2, "heading_weight": 600,
        "spacing_unit": 8, "touch_target": 48, "elevation": "soft",
        "motion": ("gentle fades, 250 ms", 250), "secondary_shift": 30, "secondary_sat": 0.55,
        "neutral_sat": 0.10, "font_suggestion": "a humanist sans serif",
    },
    "playful": {
        "radius": (10, 20, 28), "base_size": 16, "ratio": 1.25, "heading_weight": 800,
        "spacing_unit": 8, "touch_target": 48, "elevation": "raised",
        "motion": ("springy scale and slide, 200 ms", 200), "secondary_shift": 150, "secondary_sat": 1.0,
        "neutral_sat": 0.18, "font_suggestion": "a rounded sans serif",
    },
    "premium": {
        "radius": (2, 4, 8), "base_size": 15, "ratio": 1.333, "heading_weight": 500,
        "spacing_unit": 10, "touch_target": 48, "elevation": "flat",
        "motion": ("slow cross-fades, 320 ms", 320), "secondary_shift": 180, "secondary_sat": 0.35,
        "neutral_sat": 0.06, "font_suggestion": "a high-contrast serif for headings",
    },
    "bold": {
        "radius": (4, 8, 12), "base_size": 17, "ratio": 1.333, "heading_weight": 800,
        "spacing_unit": 8, "touch_target": 48, "elevation": "raised",
        "motion": ("quick slides, 150 ms", 150), "secondary_shift": 180, "secondary_sat": 1.0,
        "neutral_sat": 0.04, "font_suggestion": "a condensed grotesque for headings",
    },
    "utilitarian": {
        "radius": (2, 6, 8), "base_size": 18, "ratio": 1.15, "heading_weight": 700,
        "spacing_unit": 8, "touch_target": 56, "elevation": "flat",
        "motion": ("no decorative motion; instant state changes", 0), "secondary_shift": 0,
        "secondary_sat": 0.5, "neutral_sat": 0.0, "font_suggestion": "the system font (best legibility on low-end phones)",
    },
    "friendly": {
        "radius": (8, 16, 24), "base_size": 16, "ratio": 1.2, "heading_weight": 700,
        "spacing_unit": 8, "touch_target": 48, "elevation": "soft",
        "motion": ("soft slides, 220 ms", 220), "secondary_shift": 40, "secondary_sat": 0.8,
        "neutral_sat": 0.12, "font_suggestion": "a friendly geometric sans serif",
    },
}

TEXT_MIN = 4.5   # WCAG AA, normal text
UI_MIN = 3.0     # WCAG AA, UI components and large text


def hex_to_rgb(value: str) -> tuple[float, float, float]:
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) / 255 for i in (0, 2, 4))  # type: ignore[return-value]


def rgb_to_hex(rgb: tuple[float, float, float]) -> str:
    return "#" + "".join(f"{round(max(0.0, min(1.0, c)) * 255):02X}" for c in rgb)


def _hls(value: str) -> tuple[float, float, float]:
    return colorsys.rgb_to_hls(*hex_to_rgb(value))


def _from_hls(h: float, light: float, sat: float) -> str:
    return rgb_to_hex(colorsys.hls_to_rgb(h % 1.0, max(0.0, min(1.0, light)), max(0.0, min(1.0, sat))))


def luminance(value: str) -> float:
    def channel(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (channel(c) for c in hex_to_rgb(value))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def ensure_contrast(fg: str, bg: str, minimum: float) -> str:
    """Move `fg` lighter or darker (keeping its hue) until it meets `minimum` against `bg`."""
    if contrast(fg, bg) >= minimum:
        return fg
    h, light, sat = _hls(fg)
    darker = luminance(bg) > 0.18
    for _ in range(100):
        light = light - 0.01 if darker else light + 0.01
        candidate = _from_hls(h, light, sat)
        if contrast(candidate, bg) >= minimum:
            return candidate
        if light <= 0 or light >= 1:
            break
    return "#000000" if darker else "#FFFFFF"


def best_on(bg: str) -> str:
    """Near-black or white text, whichever reads better on `bg`."""
    dark, light = "#111111", "#FFFFFF"
    return dark if contrast(dark, bg) >= contrast(light, bg) else light


def distance(a: str, b: str) -> float:
    """Rough perceptual distance between two colours (0 = same, ~100 = opposite)."""
    ra, ga, ba = hex_to_rgb(a)
    rb, gb, bb = hex_to_rgb(b)
    rmean = (ra + rb) / 2
    dr, dg, db = ra - rb, ga - gb, ba - bb
    return ((2 + rmean) * dr * dr + 4 * dg * dg + (3 - rmean) * db * db) ** 0.5 / 3 * 100


def _palette(primary: str, secondary: str, p: dict, mode: str) -> dict[str, str]:
    h, _light, sat = _hls(primary)
    ns = sat * p["neutral_sat"]
    if mode == "light":
        background = _from_hls(h, 0.975, ns)
        surface = "#FFFFFF"
        surface_variant = _from_hls(h, 0.93, ns)
        on_background = _from_hls(h, 0.10, ns)
        muted = _from_hls(h, 0.36, ns)
        outline = _from_hls(h, 0.78, ns)
        brand = ensure_contrast(primary, surface, UI_MIN)
        accent = ensure_contrast(secondary, surface, UI_MIN)
    else:
        background = _from_hls(h, 0.07, ns)
        surface = _from_hls(h, 0.11, ns)
        surface_variant = _from_hls(h, 0.17, ns)
        on_background = _from_hls(h, 0.93, ns)
        muted = _from_hls(h, 0.72, ns)
        outline = _from_hls(h, 0.32, ns)
        brand = ensure_contrast(primary, surface, UI_MIN)
        accent = ensure_contrast(secondary, surface, UI_MIN)
    palette = {
        "primary": brand,
        "on_primary": best_on(brand),
        "secondary": accent,
        "on_secondary": best_on(accent),
        "background": background,
        "on_background": ensure_contrast(on_background, background, TEXT_MIN),
        "surface": surface,
        "on_surface": ensure_contrast(on_background, surface, TEXT_MIN),
        "surface_variant": surface_variant,
        "on_surface_muted": ensure_contrast(muted, surface_variant, TEXT_MIN),
        "outline": outline,
        "link": ensure_contrast(brand, surface, TEXT_MIN),
    }
    for name, hue in (("success", 140 / 360), ("warning", 34 / 360), ("error", 4 / 360)):
        base = _from_hls(hue, 0.42 if mode == "light" else 0.62, 0.70)
        palette[name] = ensure_contrast(base, surface, TEXT_MIN)
    palette["on_error"] = best_on(palette["error"])
    # on_primary must read on primary; if neither black nor white reaches 4.5, deepen primary.
    if contrast(palette["on_primary"], palette["primary"]) < TEXT_MIN:
        palette["primary"] = ensure_contrast(palette["primary"], palette["on_primary"], TEXT_MIN)
    return palette


CONTRAST_PAIRS = [
    ("on_background", "background", TEXT_MIN),
    ("on_surface", "surface", TEXT_MIN),
    ("on_surface_muted", "surface_variant", TEXT_MIN),
    ("on_primary", "primary", TEXT_MIN),
    ("on_secondary", "secondary", UI_MIN),
    ("link", "surface", TEXT_MIN),
    ("error", "surface", TEXT_MIN),
    ("primary", "surface", UI_MIN),
    ("outline", "surface", 1.2),
]


def derive_tokens(primary: str, secondary: str | None, personality: str, font_preference: str | None,
                  dark_mode: str, low_end: bool) -> dict:
    p = PERSONALITIES[personality]
    h, light, sat = _hls(primary)
    if secondary is None:
        shift = p["secondary_shift"] / 360
        sec_light = light if p["secondary_shift"] else min(0.85, light + 0.25)
        secondary = _from_hls(h + shift, sec_light, sat * p["secondary_sat"])
        secondary_source = f"derived from the primary colour ({p['secondary_shift']}° hue shift)"
    else:
        secondary_source = "client brand"
    modes = {"light": _palette(primary, secondary, p, "light")}
    if dark_mode != "light_only":
        modes["dark"] = _palette(primary, secondary, p, "dark")
    if dark_mode == "dark_only":
        modes = {"dark": modes["dark"]}
    base = p["base_size"]
    ratio = p["ratio"]
    sizes = {
        "caption": round(base / ratio),
        "body": base,
        "title": round(base * ratio),
        "headline": round(base * ratio ** 2),
        "display": round(base * ratio ** 3),
    }
    unit = p["spacing_unit"]
    contrast_rows = []
    for mode, palette in modes.items():
        for fg, bg, minimum in CONTRAST_PAIRS:
            ratio_value = round(contrast(palette[fg], palette[bg]), 2)
            contrast_rows.append({
                "mode": mode, "foreground": fg, "background": bg, "ratio": ratio_value,
                "minimum": minimum, "passes": ratio_value >= minimum,
            })
    adjusted = modes.get("light", modes.get("dark"))["primary"] != primary
    return {
        "personality": personality,
        "brand_primary": primary,
        "brand_secondary": secondary,
        "secondary_source": secondary_source,
        "primary_adjusted_for_contrast": adjusted,
        "dark_mode": dark_mode,
        "color": modes,
        "typography": {
            "font_family": font_preference or "system",
            "font_note": (
                f"Brand font '{font_preference}': add the licensed font files to the project and "
                "record the licence before release; until then the system font is used."
                if font_preference else
                f"No brand font given. Suggested direction: {p['font_suggestion']}. The scaffold uses the system font."
            ),
            "base_size": base,
            "scale_ratio": ratio,
            "sizes": sizes,
            "weights": {"body": 400, "heading": p["heading_weight"]},
            "line_height": 1.5 if base < 18 else 1.4,
        },
        "shape": dict(zip(("radius_small", "radius_medium", "radius_large"), p["radius"], strict=True)),
        "spacing": {"unit": unit, "scale": [unit // 2, unit, unit + unit // 2, unit * 2, unit * 3, unit * 4, unit * 6]},
        "touch_target": max(p["touch_target"], 56 if low_end else 48),
        "elevation": p["elevation"],
        "motion": {"description": p["motion"][0], "duration_ms": p["motion"][1]},
        "contrast": contrast_rows,
    }
