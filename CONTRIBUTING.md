# Contributing

Contributions are welcome. Keep changes focused and preserve the privacy,
accessibility, and free-play requirements.

## Start locally

Use Python 3.12 or newer:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m pytest
python -m uvicorn app.main:app --reload
```

## Change safely

1. Put authoritative gameplay rules in `app/domain.py`.
2. Put persistent state changes in `app/repository.py`.
3. Keep browser tracking and accessibility controls in `static/js`.
4. Add tests for every changed rule, API protection, or data lifecycle.
5. Do not commit secrets, generated databases, camera frames, or uploaded photos.
6. Use original artwork. Do not replace the gift-card illustrations with
   third-party logo files unless the required redistribution permission is
   documented. Referenced Microsoft, GitHub, and other product names belong to
   their respective owners and do not imply endorsement.

Open a pull request with a short description, screenshots for visual changes,
and the test command/output. For behavior changes, document the new rule in
`README.md`.
