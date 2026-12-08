"""Generate original SVG branding logos, illustrations, and 20 commodity icons."""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
IMG_DIR = BASE_DIR / "app" / "static" / "images"


def create_branding_svgs() -> None:
    bdir = IMG_DIR / "branding"
    bdir.mkdir(parents=True, exist_ok=True)

    # Compact icon / favicon: leaf + crop grain + upward analytics bar/trend
    compact_svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" fill="none">
  <defs>
    <linearGradient id="agGrad" x1="0" y1="0" x2="64" y2="64" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#15803D"/>
      <stop offset="100%" stop-color="#10B981"/>
    </linearGradient>
  </defs>
  <rect width="64" height="64" rx="16" fill="url(#agGrad)"/>
  <path d="M16 44C16 26 30 16 48 16C48 34 38 46 20 46" stroke="#ECFDF5" stroke-width="3.2" stroke-linecap="round"/>
  <path d="M20 44L32 32L38 37L48 23" stroke="#84CC16" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/>
  <circle cx="48" cy="23" r="3.5" fill="#FDE047"/>
  <rect x="20" y="38" width="4" height="8" rx="1.5" fill="#FFFFFF" opacity="0.85"/>
  <rect x="28" y="33" width="4" height="13" rx="1.5" fill="#FFFFFF" opacity="0.92"/>
  <rect x="36" y="28" width="4" height="18" rx="1.5" fill="#FFFFFF"/>
</svg>"""
    (bdir / "favicon.svg").write_text(compact_svg, encoding="utf-8")
    (bdir / "logo-compact.svg").write_text(compact_svg, encoding="utf-8")

    def full_logo(text_color: str, sub_color: str) -> str:
        return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 280 56" fill="none">
  <defs>
    <linearGradient id="agGradFull" x1="0" y1="0" x2="52" y2="52" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#15803D"/>
      <stop offset="100%" stop-color="#10B981"/>
    </linearGradient>
  </defs>
  <rect x="2" y="4" width="48" height="48" rx="13" fill="url(#agGradFull)"/>
  <path d="M13 38C13 24 24 16 39 16C39 30 31 39 16 39" stroke="#ECFDF5" stroke-width="2.6" stroke-linecap="round"/>
  <path d="M16 38L26 28L31 32L39 21" stroke="#84CC16" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/>
  <circle cx="39" cy="21" r="2.8" fill="#FDE047"/>
  <text x="62" y="28" font-family="Inter, Segoe UI, sans-serif" font-size="19" font-weight="800" fill="{text_color}">AgriMandi</text>
  <text x="62" y="44" font-family="Inter, Segoe UI, sans-serif" font-size="11" font-weight="600" letter-spacing="1.4" fill="{sub_color}">INTELLIGENCE</text>
</svg>"""

    (bdir / "logo-main.svg").write_text(full_logo("#0F172A", "#15803D"), encoding="utf-8")
    (bdir / "logo-light.svg").write_text(full_logo("#0F172A", "#15803D"), encoding="utf-8")
    (bdir / "logo-dark.svg").write_text(full_logo("#F1F5F9", "#22C55E"), encoding="utf-8")
    (bdir / "logo-sidebar.svg").write_text(full_logo("#F1F5F9", "#22C55E"), encoding="utf-8")


def create_illustrations() -> None:
    idir = IMG_DIR / "illustrations"
    idir.mkdir(parents=True, exist_ok=True)

    (idir / "auth-harvest.svg").write_text("""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 480 420" fill="none">
  <rect width="480" height="420" rx="28" fill="#0D2618"/>
  <circle cx="380" cy="90" r="110" fill="#15803D" opacity="0.25"/>
  <circle cx="110" cy="340" r="130" fill="#10B981" opacity="0.18"/>
  <rect x="44" y="64" width="392" height="220" rx="18" fill="#112D1E" stroke="#22C55E" stroke-opacity="0.35"/>
  <path d="M72 230L138 190L198 206L266 138L332 154L404 98" stroke="#22C55E" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>
  <circle cx="266" cy="138" r="6" fill="#84CC16"/>
  <circle cx="404" cy="98" r="7" fill="#FDE047"/>
  <rect x="72" y="248" width="24" height="16" rx="4" fill="#10B981" opacity="0.5"/>
  <rect x="110" y="236" width="24" height="28" rx="4" fill="#10B981" opacity="0.7"/>
  <rect x="148" y="224" width="24" height="40" rx="4" fill="#22C55E" opacity="0.85"/>
  <rect x="186" y="210" width="24" height="54" rx="4" fill="#84CC16"/>
  <rect x="44" y="308" width="184" height="68" rx="14" fill="#153825" stroke="#22C55E" stroke-opacity="0.3"/>
  <text x="64" y="336" font-family="Inter, sans-serif" font-size="12" fill="#94A3B8">NET ARBITRAGE SPREAD</text>
  <text x="64" y="362" font-family="Inter, sans-serif" font-size="22" font-weight="700" fill="#22C55E">+22.5% Est.</text>
  <rect x="252" y="308" width="184" height="68" rx="14" fill="#153825" stroke="#06B6D4" stroke-opacity="0.3"/>
  <text x="272" y="336" font-family="Inter, sans-serif" font-size="12" fill="#94A3B8">MARKETS TRACKED</text>
  <text x="272" y="362" font-family="Inter, sans-serif" font-size="22" font-weight="700" fill="#F1F5F9">25 APMCs</text>
</svg>""", encoding="utf-8")

    (idir / "empty-state.svg").write_text("""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 180" fill="none">
  <circle cx="120" cy="90" r="68" fill="#ECFDF5"/>
  <rect x="64" y="56" width="112" height="74" rx="12" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="2"/>
  <path d="M84 86H156M84 104H132" stroke="#94A3B8" stroke-width="4" stroke-linecap="round"/>
  <circle cx="164" cy="118" r="20" fill="#15803D"/>
  <path d="M156 118H172M164 110V126" stroke="#FFFFFF" stroke-width="3" stroke-linecap="round"/>
</svg>""", encoding="utf-8")

    (idir / "error-404.svg").write_text("""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 280 180" fill="none">
  <circle cx="140" cy="90" r="76" fill="#F0FDF4"/>
  <text x="140" y="102" text-anchor="middle" font-family="Inter, sans-serif" font-size="58" font-weight="800" fill="#15803D">404</text>
  <path d="M74 134C102 122 178 122 206 134" stroke="#22C55E" stroke-width="4" stroke-linecap="round"/>
</svg>""", encoding="utf-8")

    (idir / "error-500.svg").write_text("""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 280 180" fill="none">
  <circle cx="140" cy="90" r="76" fill="#FEF2F2"/>
  <text x="140" y="102" text-anchor="middle" font-family="Inter, sans-serif" font-size="58" font-weight="800" fill="#EF4444">500</text>
  <path d="M86 134H194" stroke="#F59E0B" stroke-width="4" stroke-linecap="round"/>
</svg>""", encoding="utf-8")


def create_commodity_svgs() -> None:
    cdir = IMG_DIR / "commodities"
    cdir.mkdir(parents=True, exist_ok=True)
    specs = {
        "onion": ("#9333EA", "#F3E8FF", "ON"),
        "potato": ("#B45309", "#FEF3C7", "PO"),
        "tomato": ("#DC2626", "#FEE2E2", "TO"),
        "wheat": ("#D97706", "#FEF3C7", "WH"),
        "rice": ("#0D9488", "#CCFBF1", "RI"),
        "cotton": ("#2563EB", "#DBEAFE", "CO"),
        "groundnut": ("#92400E", "#FDE68A", "GN"),
        "cumin": ("#78350F", "#FEF3C7", "CU"),
        "soybean": ("#65A30D", "#ECFCCB", "SB"),
        "maize": ("#EAB308", "#FEF9C3", "MZ"),
        "bajra": ("#4D7C0F", "#ECFCCB", "BJ"),
        "mustard": ("#CA8A04", "#FEF9C3", "MS"),
        "garlic": ("#64748B", "#F1F5F9", "GL"),
        "turmeric": ("#EA580C", "#FFEDD5", "TU"),
        "coriander": ("#16A34A", "#DCFCE7", "CR"),
        "chilli": ("#B91C1C", "#FEE2E2", "CH"),
        "chickpea": ("#A16207", "#FEF3C7", "CP"),
        "sesame": ("#475569", "#F1F5F9", "SE"),
        "castor": ("#15803D", "#DCFCE7", "CA"),
        "pigeon_pea": ("#C2410C", "#FFEDD5", "PP"),
    }
    for slug, (fg, bg, abbr) in specs.items():
        svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" fill="none">
  <rect width="64" height="64" rx="16" fill="{bg}"/>
  <path d="M18 44C18 30 28 20 44 20C44 34 34 44 20 44" stroke="{fg}" stroke-width="2.6" stroke-linecap="round" opacity="0.35"/>
  <circle cx="32" cy="32" r="18" stroke="{fg}" stroke-width="2.2" stroke-dasharray="4 3" opacity="0.45"/>
  <text x="32" y="38" text-anchor="middle" font-family="Inter, sans-serif" font-size="16" font-weight="800" fill="{fg}">{abbr}</text>
</svg>"""
        (cdir / f"{slug}.svg").write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    create_branding_svgs()
    create_illustrations()
    create_commodity_svgs()
    print("Generated all SVG branding, illustrations, and 20 commodity badges.")
