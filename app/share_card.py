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
  <title id="title">Christmas Game score for {safe_username}</title>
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
    <rect width="78" height="68" rx="23" fill="#fff8ed"/>
    <path d="M18 17c8-20 29-27 48-18-9 5-14 12-15 22z" fill="#e94758"/>
    <path d="M17 18c14-5 30-5 44 1-8 6-31 6-44-1z" fill="#fff"/>
    <circle cx="64" cy="1" r="8" fill="#fff"/>
    <circle cx="33" cy="45" r="19" fill="#f2c85b"/>
    <circle cx="33" cy="45" r="13" fill="#238b8c"/>
    <path d="M33 34l3 8 8 3-8 3-3 8-3-8-8-3 8-3z" fill="#fff"/>
    <rect x="54" y="45" width="22" height="22" rx="6" fill="#3ba56f"/>
    <path d="M63 45h4v22h-4zM54 53h22v5H54z" fill="#ef5261"/>
    <text x="101" y="50" fill="#fff" font-family="system-ui,sans-serif" font-size="44" font-weight="800">Christmas Game</text>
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
