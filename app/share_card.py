from __future__ import annotations

from datetime import datetime, timezone
from xml.sax.saxutils import escape


def create_share_card(
    username: str,
    best_score: int,
    rank: int,
    achieved_at: str,
) -> str:
    safe_username = escape(username)
    safe_achieved_at = escape(achieved_at)
    generated_at = datetime.now(timezone.utc).isoformat(
        timespec="seconds",
    ).replace("+00:00", "Z")
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" viewBox="0 0 1200 630" role="img" aria-labelledby="title desc">
  <title id="title">Christmas × Microsoft score for {safe_username}</title>
  <desc id="desc">{best_score} points, leaderboard rank {rank}, best run {safe_achieved_at}, shared {generated_at}</desc>
  <defs>
    <linearGradient id="night" x1="0" y1="0" x2="1" y2="1">
      <stop stop-color="#112c57"/>
      <stop offset=".48" stop-color="#4b2b76"/>
      <stop offset="1" stop-color="#126d66"/>
    </linearGradient>
    <filter id="glow"><feGaussianBlur stdDeviation="12"/></filter>
  </defs>
  <rect width="1200" height="630" rx="48" fill="url(#night)"/>
  <circle cx="1040" cy="85" r="150" fill="#ffd166" opacity=".16" filter="url(#glow)"/>
  <g transform="translate(76 66)">
    <rect width="34" height="34" rx="8" fill="#f25022"/>
    <rect x="39" width="34" height="34" rx="8" fill="#7fba00"/>
    <rect y="39" width="34" height="34" rx="8" fill="#00a4ef"/>
    <rect x="39" y="39" width="34" height="34" rx="8" fill="#ffb900"/>
    <path d="M99 9l17 11-17 28 17 11-38 8 6-21z" fill="#ed4b55"/>
    <text x="136" y="50" fill="#fff" font-family="system-ui,sans-serif" font-size="44" font-weight="800">Christmas × Microsoft</text>
  </g>
  <text x="76" y="220" fill="#9ce9ff" font-family="system-ui,sans-serif" font-size="28" font-weight="700" letter-spacing="4">FESTIVE BEST SCORE</text>
  <text x="76" y="350" fill="#fff" font-family="system-ui,sans-serif" font-size="148" font-weight="900">{best_score}</text>
  <text x="375" y="342" fill="#fff" font-family="system-ui,sans-serif" font-size="38" font-weight="700">points</text>
  <rect x="76" y="405" width="1048" height="1" fill="#fff" opacity=".3"/>
  <text x="76" y="470" fill="#fff" font-family="system-ui,sans-serif" font-size="40" font-weight="800">{safe_username}</text>
  <text x="76" y="520" fill="#d9f7ef" font-family="system-ui,sans-serif" font-size="28">Leaderboard rank #{rank}</text>
  <text x="76" y="570" fill="#d9f7ef" font-family="system-ui,sans-serif" font-size="22">Shared {generated_at}</text>
  <text x="1124" y="570" text-anchor="end" fill="#fff" opacity=".72" font-family="system-ui,sans-serif" font-size="18">created for fun Merry Christmas Everyone</text>
</svg>"""
