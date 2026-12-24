import * as api from "./api.js";
import { ApiError } from "./api.js";
import { CameraTracker } from "./camera.js";
import { GameController } from "./game.js";
import { ScoreCardShare } from "./share.js";

const byId = (id) => document.getElementById(id);

const elements = {
  landing: byId("landing-view"),
  game: byId("game-view"),
  leaderboard: byId("leaderboard-view"),
  liveScore: byId("live-score"),
  livePoints: byId("live-points"),
  liveRound: byId("live-round"),
  leaderboardButton: byId("leaderboard-button"),
  bestPill: byId("best-pill"),
  headerBest: byId("header-best"),
  profileButton: byId("profile-button"),
  headerAvatar: byId("header-avatar"),
  headerUsername: byId("header-username"),
  signedOutActions: byId("signed-out-actions"),
  signedInActions: byId("signed-in-actions"),
  startButton: byId("start-button"),
  resumeButton: byId("resume-button"),
  microsoftLoginButton: byId("microsoft-login-button"),
  devLogin: byId("dev-login-form"),
  devUsername: byId("dev-username"),
  notice: byId("notice"),
  costLimitBanner: byId("cost-limit-banner"),
  cameraStatus: byId("camera-status"),
  cameraDot: byId("camera-dot"),
  cameraEmpty: byId("camera-empty"),
  cameraToggle: byId("camera-toggle"),
  handState: byId("hand-state"),
  laneLeft: byId("lane-left"),
  laneRight: byId("lane-right"),
  jump: byId("jump-button"),
  santaAvatar: byId("santa-avatar"),
  profileDialog: byId("profile-dialog"),
  profileTitle: byId("profile-title"),
  profilePreview: byId("profile-santa-preview"),
  profileUsername: byId("profile-username"),
  historyList: byId("history-list"),
  leaderboardList: byId("leaderboard-list"),
  boardEmpty: byId("board-empty"),
  personalRank: byId("personal-rank"),
  finishDialog: byId("finish-dialog"),
  finishScore: byId("finish-score"),
  finishCopy: byId("finish-copy"),
  shareDialog: byId("share-dialog"),
  sharePreview: byId("share-preview"),
  shareNote: byId("share-note"),
  deleteDialog: byId("delete-dialog"),
};

const state = {
  session: null,
  config: null,
  board: null,
  activeRun: null,
  view: "landing",
};

let noticeTimer = 0;

function notice(message, duration = 4200) {
  window.clearTimeout(noticeTimer);
  elements.notice.textContent = message;
  elements.notice.hidden = false;
  noticeTimer = window.setTimeout(() => {
    elements.notice.hidden = true;
  }, duration);
}

function handleError(error, fallback = "That did not work. Try again.") {
  if (error instanceof ApiError && error.status === 401) {
    state.session = {
      authenticated: false,
      user: null,
      csrf_token: null,
      dev_auth_enabled: state.config?.dev_auth_enabled || false,
    };
    api.setCsrfToken("");
    renderSession();
    setView("landing");
  }
  notice(error instanceof Error && error.message ? error.message : fallback);
}

function openDialog(dialog) {
  if (!dialog.open) {
    dialog.showModal();
  }
}

function closeDialog(dialog) {
  if (dialog?.open) {
    dialog.close();
  }
}

const game = new GameController({
  scene: byId("game-scene"),
  liftGrid: byId("lift-grid"),
  santa: byId("santa-player"),
  flyingGift: byId("flying-gift"),
  giftImage: byId("current-gift"),
  giftName: byId("current-gift-name"),
  levelLabel: byId("level-label"),
  instruction: byId("gift-instruction"),
  laneLabel: byId("selected-lane"),
  scoreBurst: byId("score-burst"),
  controls: [elements.laneLeft, elements.laneRight, elements.jump],
  onScore: updateLiveScore,
  onFinish: finishRun,
  onMilestone: (milestones) => {
    notice(
      `${milestones.at(-1)} lifetime jumps — Santa sees your progress!`,
      6000,
    );
  },
  onError: handleGameError,
});

const camera = new CameraTracker({
  video: byId("camera-video"),
  canvas: byId("camera-canvas"),
  onStatus: setCameraStatus,
  onLane: (x) => game.laneFromCamera(x),
  onJump: () => void game.jump(),
  onHands: (description) => {
    elements.handState.textContent = description;
  },
});

const sharing = new ScoreCardShare({
  preview: elements.sharePreview,
  note: elements.shareNote,
  onNotice: notice,
});

function updateLiveScore(run) {
  elements.livePoints.textContent = String(run.score);
  const round = run.finished ? 21 : run.round?.round_number || run.jumps + 1;
  elements.liveRound.textContent = `Jump ${Math.min(round, 21)} / 21`;
}

function setCameraStatus(message, type = "off") {
  elements.cameraStatus.textContent = message;
  elements.cameraDot.classList.toggle("is-active", type === "active");
  elements.cameraDot.classList.toggle("is-error", type === "error");
  elements.cameraEmpty.hidden = type === "active";
  elements.cameraToggle.textContent = camera.stream
    ? "Turn camera off"
    : "Turn camera on";
}

async function handleGameError(error) {
  if (error instanceof ApiError && [409, 429].includes(error.status)) {
    try {
      const active = await api.getActiveRun();
      if (active) {
        state.activeRun = active;
        game.begin(active);
      }
    } catch (refreshError) {
      handleError(refreshError);
      return;
    }
  }
  handleError(error);
}

function setView(view) {
  state.view = view;
  for (const current of [elements.landing, elements.game, elements.leaderboard]) {
    current.hidden = current.dataset.view !== view;
  }
  const playing = view === "game";
  if (!playing) {
    camera.stop();
    setCameraStatus("Camera is off", "off");
  }
  document.body.classList.toggle("is-playing", playing);
  elements.liveScore.hidden = !playing;
  elements.leaderboardButton.hidden = playing || !state.session?.authenticated;
  elements.bestPill.hidden =
    playing || !state.session?.authenticated || !state.board?.current_user;
  document.title = playing
    ? `Play — Christmas Game`
    : "Christmas Game";
}

function renderSession() {
  const session = state.session;
  const authenticated = Boolean(session?.authenticated && session.user);
  const limitReached = Boolean(
    state.config
      ? state.config.cost_limit_reached
      : session?.limit_reached,
  );
  elements.costLimitBanner.hidden = !limitReached;
  elements.microsoftLoginButton.hidden = limitReached;
  elements.microsoftLoginButton.disabled = limitReached;
  elements.signedOutActions.hidden = authenticated || limitReached;
  elements.signedInActions.hidden = !authenticated;
  elements.devLogin.hidden =
    !state.config?.dev_auth_enabled || authenticated || limitReached;
  elements.profileButton.hidden = !authenticated;
  elements.leaderboardButton.hidden = !authenticated || state.view === "game";
  elements.bestPill.hidden =
    !authenticated || state.view === "game" || !state.board?.current_user;
  elements.startButton.hidden = limitReached;
  elements.resumeButton.hidden = !state.activeRun;

  if (!authenticated) {
    elements.santaAvatar.hidden = true;
    return;
  }

  const user = session.user;
  elements.headerUsername.textContent = user.username;
  elements.profileTitle.textContent = user.username;
  elements.profileUsername.value = user.username;
  if (user.avatar_url) {
    const avatarUrl = `${user.avatar_url}?v=${Date.now()}`;
    const preview = document.createElement("img");
    preview.src = avatarUrl;
    preview.alt = "";
    elements.headerAvatar.replaceChildren(preview);
    elements.profilePreview.src = avatarUrl;
    elements.profilePreview.alt = `${user.username}'s Santa photo`;
    elements.santaAvatar.src = avatarUrl;
    elements.santaAvatar.hidden = false;
  } else {
    elements.headerAvatar.textContent = user.username.slice(0, 1).toUpperCase();
    elements.profilePreview.src = "/assets/santa.svg";
    elements.profilePreview.alt = "Cartoon Santa";
    elements.santaAvatar.hidden = true;
  }
}

function renderBoard() {
  const board = state.board;
  elements.leaderboardList.replaceChildren();
  if (!board) {
    return;
  }
  elements.headerBest.textContent = String(board.current_user?.best_score || 0);
  elements.bestPill.hidden = state.view === "game" || !board.current_user;
  elements.boardEmpty.hidden = board.leaders.length > 0;

  for (const player of board.leaders) {
    elements.leaderboardList.append(createLeaderRow(player));
  }

  const current = board.current_user;
  if (current && !board.leaders.some((entry) => entry.rank === current.rank)) {
    const explanation = document.createElement("small");
    explanation.textContent = "Your place — only the top 10 are shown.";
    elements.personalRank.replaceChildren(
      ...leaderRowParts(current, true),
      explanation,
    );
    elements.personalRank.hidden = false;
  } else {
    elements.personalRank.replaceChildren();
    elements.personalRank.hidden = true;
  }
}

function leaderRowParts(player, personal = false) {
  const rank = document.createElement("span");
  rank.className = "leader-rank";
  rank.textContent = String(player.rank);
  const name = document.createElement("span");
  name.className = "leader-name";
  name.textContent = personal ? `${player.username} (you)` : player.username;
  const score = document.createElement("span");
  score.className = "leader-score";
  score.textContent = `${player.best_score}`;
  return [rank, name, score];
}

function createLeaderRow(player) {
  const row = document.createElement("li");
  row.className = "leader-row";
  row.append(...leaderRowParts(player));
  return row;
}

async function refreshBoard() {
  if (!state.session?.authenticated) {
    state.board = null;
    renderBoard();
    return;
  }
  state.board = await api.getLeaderboard();
  renderBoard();
}

async function startPlaying(resume = false) {
  if (!state.session?.authenticated) {
    notice("Sign in to save your score.");
    return;
  }
  if (!resume && state.config?.cost_limit_reached) {
    notice("Limit reached");
    return;
  }
  try {
    let run = resume ? state.activeRun : null;
    if (!run) {
      run = await api.startRun();
    }
    state.activeRun = run;
    game.begin(run);
    setView("game");
    if (!camera.stream) {
      void camera.start();
    }
  } catch (error) {
    handleError(error, "The game could not start.");
  }
}

async function finishRun(result) {
  state.activeRun = null;
  elements.finishScore.textContent = `${result.score} points`;
  elements.finishCopy.textContent =
    result.score >= 80
      ? "A sparkling run — Santa is beaming."
      : "Every delivery made the season brighter.";
  camera.stop();
  setCameraStatus("Camera off. Score saved.", "off");
  try {
    await refreshBoard();
  } catch (error) {
    handleError(error);
  }
  openDialog(elements.finishDialog);
  elements.resumeButton.hidden = true;
}

async function loadActiveRun() {
  if (!state.session?.authenticated) {
    state.activeRun = null;
    return;
  }
  state.activeRun = await api.getActiveRun();
  elements.resumeButton.hidden = !state.activeRun;
}

async function openLeaderboard() {
  if (!state.session?.authenticated) {
    notice("Sign in to view the leaderboard.");
    return;
  }
  camera.stop();
  setCameraStatus("Camera is off", "off");
  try {
    await refreshBoard();
    setView("leaderboard");
  } catch (error) {
    handleError(error);
  }
}

function formatDate(value) {
  if (!value) {
    return "In progress";
  }
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
  }).format(new Date(value));
}

async function openProfile() {
  if (!state.session?.authenticated) {
    return;
  }
  renderSession();
  try {
    const history = await api.getHistory();
    elements.historyList.replaceChildren();
    if (!history.length) {
      const empty = document.createElement("p");
      empty.className = "privacy-note";
      empty.textContent = "No games yet.";
      elements.historyList.append(empty);
    } else {
      for (const run of history.slice(0, 6)) {
        const row = document.createElement("div");
        row.className = "history-item";
        const date = document.createElement("span");
        date.textContent = formatDate(run.completed_at || run.started_at);
        const score = document.createElement("b");
        score.textContent = `${run.score} pts · ${run.jumps}/21`;
        row.append(date, score);
        elements.historyList.append(row);
      }
    }
  } catch (error) {
    handleError(error);
  }
  openDialog(elements.profileDialog);
}

async function applyUpdatedSession(updated) {
  state.session.user = updated.user;
  renderSession();
}

async function openShareCard() {
  closeDialog(elements.profileDialog);
  if (!state.board?.current_user) {
    notice("Finish a 21-jump game before sharing a score.");
    return;
  }
  openDialog(elements.shareDialog);
  elements.sharePreview.alt = "Loading scorecard";
  try {
    await sharing.prepare(state.session, state.board);
  } catch (error) {
    closeDialog(elements.shareDialog);
    handleError(error);
  }
}

function bindEvents() {
  byId("about-button").addEventListener("click", () =>
    openDialog(byId("about-dialog")),
  );
  byId("rules-button").addEventListener("click", () =>
    openDialog(byId("about-dialog")),
  );
  elements.leaderboardButton.addEventListener("click", openLeaderboard);
  elements.profileButton.addEventListener("click", openProfile);
  elements.startButton.addEventListener("click", () => startPlaying(false));
  elements.resumeButton.addEventListener("click", () => startPlaying(true));
  byId("play-again-button").addEventListener("click", () => {
    closeDialog(elements.finishDialog);
    void startPlaying(false);
  });
  byId("back-to-home").addEventListener("click", () => {
    setView("landing");
    void loadActiveRun();
  });

  byId("microsoft-login-button").addEventListener("click", () => {
    window.location.assign("/api/auth/microsoft");
  });
  elements.devLogin.addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      const session = await api.devLogin(elements.devUsername.value);
      state.session = session;
      api.setCsrfToken(session.csrf_token);
      await Promise.all([refreshBoard(), loadActiveRun()]);
      renderSession();
      notice(`Welcome, ${session.user.username}.`);
    } catch (error) {
      handleError(error);
    }
  });

  elements.laneLeft.addEventListener("click", () => game.move(-1));
  elements.laneRight.addEventListener("click", () => game.move(1));
  elements.jump.addEventListener("click", () => void game.jump());
  elements.cameraToggle.addEventListener("click", async () => {
    if (camera.stream) {
      camera.stop();
      setCameraStatus("Camera is off. Buttons still work.", "off");
    } else {
      await camera.start();
    }
  });

  document.addEventListener("keydown", (event) => {
    if (
      state.view !== "game" ||
      ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName) ||
      document.querySelector("dialog[open]")
    ) {
      return;
    }
    if (event.code === "Space" || event.code === "Enter") {
      event.preventDefault();
      void game.jump();
    } else if (event.code === "ArrowLeft") {
      event.preventDefault();
      game.move(-1);
    } else if (event.code === "ArrowRight") {
      event.preventDefault();
      game.move(1);
    }
  });

  document.querySelectorAll("[data-close]").forEach((button) => {
    button.addEventListener("click", () => {
      closeDialog(byId(button.dataset.close));
    });
  });
  document.querySelectorAll("dialog").forEach((dialog) => {
    dialog.addEventListener("click", (event) => {
      if (event.target === dialog && dialog !== elements.finishDialog) {
        closeDialog(dialog);
      }
    });
  });
  elements.finishDialog.addEventListener("cancel", (event) => {
    event.preventDefault();
  });

  byId("profile-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      const updated = await api.updateProfile(elements.profileUsername.value);
      await applyUpdatedSession(updated);
      notice("Username saved.");
    } catch (error) {
      handleError(error);
    }
  });

  byId("avatar-file").addEventListener("change", async (event) => {
    const file = event.target.files?.[0];
    if (!file) {
      return;
    }
    if (file.size > (state.config?.max_avatar_bytes || 2 * 1024 * 1024)) {
      notice("Choose an image smaller than 2 MB.");
      event.target.value = "";
      return;
    }
    try {
      const updated = await api.uploadAvatar(file);
      await applyUpdatedSession(updated);
      notice(
        updated.cleanup_pending
          ? "Photo saved. Old-photo cleanup will retry."
          : "Santa's photo is saved.",
      );
    } catch (error) {
      handleError(error);
    } finally {
      event.target.value = "";
    }
  });

  byId("sign-out-button").addEventListener("click", async () => {
    try {
      await api.logout();
      camera.stop();
      setCameraStatus("Camera is off", "off");
      state.session = {
        authenticated: false,
        user: null,
        csrf_token: null,
        dev_auth_enabled: state.config?.dev_auth_enabled || false,
      };
      state.board = null;
      state.activeRun = null;
      api.setCsrfToken("");
      closeDialog(elements.profileDialog);
      renderSession();
      setView("landing");
      notice("Signed out.");
    } catch (error) {
      handleError(error);
    }
  });

  byId("delete-profile-button").addEventListener("click", () => {
    closeDialog(elements.profileDialog);
    openDialog(elements.deleteDialog);
  });
  byId("confirm-delete-button").addEventListener("click", async () => {
    try {
      const result = await api.deleteProfile();
      camera.stop();
      state.session = {
        authenticated: false,
        user: null,
        csrf_token: null,
        dev_auth_enabled: state.config?.dev_auth_enabled || false,
      };
      state.board = null;
      state.activeRun = null;
      api.setCsrfToken("");
      closeDialog(elements.deleteDialog);
      renderSession();
      setView("landing");
      notice(
        result.cleanup_pending
          ? "Profile deleted. Photo cleanup will retry."
          : "Profile deleted.",
      );
    } catch (error) {
      handleError(error);
    }
  });

  for (const trigger of [
    byId("share-profile-score"),
    byId("share-finish-button"),
  ]) {
    trigger.addEventListener("click", () => void openShareCard());
  }
  byId("native-share-button").addEventListener("click", async () => {
    try {
      await sharing.nativeShare();
    } catch (error) {
      handleError(error);
    }
  });
  byId("download-card-button").addEventListener("click", () => {
    try {
      sharing.download();
      notice("PNG downloaded.");
    } catch (error) {
      handleError(error);
    }
  });
  byId("copy-caption-button").addEventListener("click", () =>
    void sharing.copyCaption(),
  );
  document.querySelectorAll("[data-platform]").forEach((button) => {
    button.addEventListener("click", async () => {
      try {
        await sharing.handoff(button.dataset.platform);
      } catch (error) {
        handleError(error);
      }
    });
  });
}

function cycleHeroGift() {
  const symbols = [
    "office",
    "azure",
    "github",
    "linkedin",
    "clipchamp",
    "xbox",
    "copilot",
  ];
  const names = [
    "Office",
    "Azure",
    "GitHub",
    "LinkedIn",
    "Clipchamp",
    "Xbox",
    "Copilot",
  ];
  let index = 0;
  window.setInterval(() => {
    index = (index + 1) % symbols.length;
    byId("hero-gift").src = `/assets/symbols/${symbols[index]}.svg`;
    byId("hero-gift").alt = `${names[index]} gift card`;
  }, 3200);
}

async function initialize() {
  bindEvents();
  cycleHeroGift();
  try {
    state.config = await api.getConfig();
    state.session = await api.getSession();
    api.setCsrfToken(state.session.csrf_token);
    if (state.session.authenticated) {
      await Promise.all([refreshBoard(), loadActiveRun()]);
    }
    renderSession();
    renderBoard();
    setView("landing");
    const params = new URLSearchParams(window.location.search);
    if (params.get("auth") === "success") {
      notice("Microsoft sign-in is ready.");
    } else if (params.get("auth") === "failed") {
      notice("Microsoft sign-in was not completed. Try again.");
    }
    if (params.get("limit") === "reached") {
      notice("Limit reached", 7000);
    }
    if (params.has("auth") || params.has("limit")) {
      const clean = new URL(window.location.href);
      clean.searchParams.delete("auth");
      clean.searchParams.delete("limit");
      window.history.replaceState({}, "", clean);
    }
    window.setInterval(async () => {
      try {
        state.config = await api.getConfig();
        renderSession();
      } catch (error) {
        console.warn("Could not refresh the cost limit state.", error);
      }
    }, 60_000);
  } catch (error) {
    state.config = { dev_auth_enabled: false };
    state.session = {
      authenticated: false,
      user: null,
      csrf_token: null,
      dev_auth_enabled: false,
    };
    renderSession();
    handleError(error, "The game could not connect to its server.");
  }
}

void initialize();
