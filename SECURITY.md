# Security

Please report a security issue privately to the repository owner rather than
opening a public issue.

## Built-in protections

- Microsoft sign-in uses authorization code flow with PKCE.
- Production rejects local test login and HTTP base URLs.
- Session cookies are signed, `SameSite=Lax`, and HTTPS-only in production.
- State-changing account and game routes require a session-bound CSRF token.
- Runs and scores are advanced only by the server; each round can be submitted
  once, and the server owns the balanced deck and +5 scoring rule.
- Usernames are validated and profile photos are decoded, resized, and
  normalized by Pillow before storage.
- Avatar blobs and the Azure Storage account are private.
- No camera frame or pose landmark is sent to the application server.
- The repository never needs credentials in source files.

## Deployment hygiene

Set secrets only in App Service settings or GitHub Actions secrets. Rotate
`SESSION_SECRET` after exposure. Rotate the Entra client secret before its
expiry. Keep `DEV_AUTH_ENABLED=false` and `APP_ENVIRONMENT=production`.

This is a small fan game, not an anti-cheat platform. Client-visible camera and
button controls cannot prove a real person is present without a separate
security product; the server still prevents arbitrary score submission and
replayed rounds.
