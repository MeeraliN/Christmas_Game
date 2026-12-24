# Privacy

The front camera is used only after the browser asks for permission. MediaPipe
pose and hand tracking runs inside the browser. Camera frames, skeleton points,
and hand positions are not uploaded, persisted, or sent to a paid AI service.
If camera permission is unavailable, the game supports touch, mouse, and
keyboard controls.

The server stores:

- Microsoft subject ID, display name, chosen username, and timestamps;
- score, run, jump-action, and milestone history;
- an optional user-supplied Santa-face photo.

Microsoft access tokens are used during sign-in and are not persisted. Secrets
stay in environment variables. Deleting a profile removes the user, game
history, and milestones through cascading database deletion. The private photo
is removed immediately when storage is available; otherwise its durable cleanup
job is retried until it succeeds. The leaderboard exposes only username, rank,
and best completed score.
The optional scorecard is generated only after authentication and is not
indexed as a public endpoint.

For a local deployment, photos stay under `data/avatars`. On Azure, photos stay
in the private Storage account. Configure retention and backup policies to
match the operator's requirements.
