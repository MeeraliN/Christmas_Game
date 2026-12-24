# Christmas × Microsoft

A bright, privacy-first browser camera game that lets a player guide Santa to
the matching gift lift. Move, raise your hands, and jump to deliver one of
seven Microsoft/GitHub-themed symbols. A matching delivery gives **5 points**.

The project is an open-source Python web app: **FastAPI**, SQLite, vanilla
HTML/CSS/JavaScript, and browser-side MediaPipe. It uses no paid computer-vision
service.

## Play locally

Python 3.12 or newer is required.

### Windows PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

### macOS/Linux

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

Open `http://localhost:8000`. Development starts with the explicitly labeled
local test-player form. Production rejects this mode.

Configuration is environment-only; `.env.example` is a safe inventory. Do not
put real credentials in that file or in Git. For local camera testing, use
`localhost` (treated as secure by browsers) or HTTPS. Camera permission is
optional: keyboard, touch, and mouse controls always remain available.

Run the development checks:

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest
```

## Game contract

- A run has **21 jumps**. The deck is shuffled and contains Office, Azure,
  GitHub, LinkedIn, Clipchamp, Xbox, and Copilot exactly three times each.
- Every generated round guarantees at least one matching lift and supplies
  nonmatching alternatives.
- Jumps 1–10 are Level 1 with two lifts. Jumps 11–21 are Level 2 with three
  lifts.
- Each lift contains a teen or youngster trio. The two smiling side characters
  hold the same symbol; the neutral center character receives it.
- Teen trios use only Office, Clipchamp, or Xbox. Youngster trios use only
  Azure, GitHub, LinkedIn, or Copilot.
- The server owns the next gift, passenger set, round order, +5 score, replay
  protection, lifetime jump count, and 25-jump reminders.
- On a match, the recipient's face changes to a big smile and big eyes. A
  mismatch leaves the face unchanged and adds no points.

The front camera preview is mirrored. The tracker draws a pose and hand
skeleton, maps horizontal body position to a lift, reports hand height relative
to the head and shoulders, and triggers one jump after a calibrated upward
torso/head movement. Pose models are loaded in the browser from the public
MediaPipe CDN/model hosts; no frame or landmark is sent to this server.

## Product surfaces

| Surface | Behavior |
| --- | --- |
| Public landing | Rules and controls are visible before sign-in |
| Game | Live score in the center, 2/3 lift scene, camera and control fallback |
| Profile | Username, Santa face, local run history, sign-out, full deletion |
| Leaderboard | Authenticated top 10 plus the player's separate rank |
| Share card | Authenticated SVG rendered to PNG with username, best score, rank, date, and logo |

LinkedIn, Facebook, Instagram, and YouTube do not provide a direct universal
“attach this file” browser API. The UI therefore downloads the PNG and opens the
platform for a user-controlled attachment. WhatsApp opens with the caption
filled. The Web Share API is used when the device supports file sharing.

## Architecture

```mermaid
flowchart LR
    Browser[Camera + game UI] -->|signed cookie + CSRF| API[FastAPI]
    Browser -->|landmarks stay local| MediaPipe[Browser MediaPipe]
    API --> Rules[Server game rules]
    API --> DB[(SQLite in /home/data)]
    API --> Auth[Microsoft identity + Graph /me]
    API --> Avatar[Avatar storage abstraction]
    Avatar --> Local[Local files in development]
    Avatar --> Blob[Private Azure Blob in production]
    Actions[CI/CD workflow] --> Azure[Azure App Service]
```

Important modules:

- `app/domain.py` — balanced deck, age/symbol constraints, round generation,
  levels, and points.
- `app/repository.py` — transactional game state, users, history, milestones,
  profile deletion, and stable leaderboard ranking.
- `app/auth.py` — Microsoft authorization code + PKCE login and protected
  development login.
- `static/js/camera.js` — browser-only pose, hand, jump, and lane tracking.
- `static/js/game.js` — elevator scene and matching/delivery animations.
- `static/js/share.js` — PNG scorecard and honest platform handoffs.

## Microsoft sign-in

1. Register an Entra application that permits the account types you want
   (personal and/or organizational).
2. Add a **Web** redirect URI:
   `https://YOUR-HOST/api/auth/microsoft/callback`.
3. Add delegated Microsoft Graph `User.Read`.
4. Create a client secret and store only its value as
   `MICROSOFT_CLIENT_SECRET`.
5. Set these production variables:

   - `APP_ENVIRONMENT=production`
   - `APP_BASE_URL=https://YOUR-HOST`
   - `MICROSOFT_CLIENT_ID`
   - `MICROSOFT_CLIENT_SECRET`
   - `MICROSOFT_TENANT_ID=common` (or the desired tenant)
   - `SESSION_SECRET` (at least 32 random characters)
   - `DEV_AUTH_ENABLED=false`

The callback uses OAuth state and PKCE, exchanges a code, requests only the
basic Graph profile, and does not persist the access token.

## Low-cost Azure deployment

The included Bicep deploys the minimum intended production shape:

- one Linux App Service **Basic B1** instance, no autoscaling;
- one Standard LRS StorageV2 account, private avatar container, and managed
  identity role;
- SQLite at `/home/data/game.db`;
- HTTPS-only, Always On, a health endpoint, and production auth validation;
- an optional monthly cost alert at a fixed budget.

### Explicit cost limit

Before applying the template, set a spending expectation that is substantially
below the requested US$100/month:

| Planning item | Expected ceiling |
| --- | ---: |
| One B1 App Service in a low-cost region | US$20/month |
| Low-usage LRS Storage and transactions | US$1/month |
| Computer-vision service, SQL, Redis, Functions, monitoring service | US$0 (not deployed) |
| **Low-traffic operating plan** | **US$21/month or less** |

The IaC uses a **US$25 budget alert** by default, about 75% below US$100, and
cannot create a second instance. Actual regional prices, tax, transfer, and
currency can differ, so verify the selected region in the Azure Pricing
Calculator before provisioning. Azure cost budgets notify; they do not stop
charges. The deployed resource choices are the economic guardrail: delete the
resource group to stop the deployment, or intentionally change the plan to F1
if the 60-minute/day and no-Always-On free-tier limits are acceptable.

### Provision and upload

The deployment requires real Azure and Microsoft identity-owner credentials.
Nothing in the repository can create them.

```powershell
az login
$env:AZURE_RESOURCE_GROUP = "christmas-game-rg"
$env:AZURE_LOCATION = "centralindia"
$env:AZURE_APP_NAME_PREFIX = "xmasmicrosoft"
$env:BUDGET_CONTACT_EMAIL = "your-budget-alert-address"
$env:MICROSOFT_CLIENT_ID = "your-app-registration-id"
$env:MICROSOFT_CLIENT_SECRET = "your-client-secret"
$env:SESSION_SECRET = (python -c "import secrets; print(secrets.token_urlsafe(48))")

git commit  # the script intentionally packages committed HEAD only
.\scripts\deploy-azure.ps1
```

The script prints the resulting HTTPS URL and exact callback URI, but never the
secret values. Add that callback URI to the Entra app. Keep the generated
`SESSION_SECRET` in the deployment environment and rotate all secrets through
the Azure/GitHub secret stores, not through source control.

For GitHub Actions deployment, configure one protected `production`
environment with:

- `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID` for OIDC;
- `MICROSOFT_CLIENT_ID`, `MICROSOFT_CLIENT_SECRET`;
- `SESSION_SECRET`;
- `BUDGET_CONTACT_EMAIL`.

Then run **Deploy to Azure** manually. The workflow never places these values in
the repository.

## Data, privacy, and security

- Camera frames and tracking landmarks never leave the browser.
- Sign-in uses Microsoft; no access token is saved.
- The leaderboard exposes only username, rank, and best completed score.
- The private avatar is decoded and normalized before storage and is returned
  only to its authenticated owner.
- Account deletion cascades over runs, actions, milestones, and score history,
  and queues private-avatar cleanup with durable retry if Blob Storage is
  temporarily unavailable.
- See [PRIVACY.md](PRIVACY.md) and [SECURITY.md](SECURITY.md).

This is a friendly fan game, not an official Microsoft product. All illustrated
symbols, Santa, and the game logo are original lightweight SVG/CSS artwork.
Product names and marks belong to their respective owners.

## Modify it

Gift rules and counts live in `app/domain.py`. The repository layer controls all
score changes. Frontend animation and scene structure live in `static/styles.css`
and `static/js`. New symbols need a domain entry, an original SVG, a map in the
game script, and tests proving a balanced deck and age constraint.

See [CONTRIBUTING.md](CONTRIBUTING.md). MIT licensed.
