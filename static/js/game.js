import { deliverGift } from "./api.js";

const SYMBOL_NAMES = {
  office: "Office",
  azure: "Azure",
  github: "GitHub",
  linkedin: "LinkedIn",
  clipchamp: "Clipchamp",
  xbox: "Xbox",
  copilot: "Copilot",
};

const wait = (milliseconds) =>
  new Promise((resolve) => window.setTimeout(resolve, milliseconds));

export class GameController {
  constructor({
    scene,
    liftGrid,
    santa,
    flyingGift,
    giftImage,
    giftName,
    levelLabel,
    instruction,
    laneLabel,
    scoreBurst,
    controls,
    onScore,
    onFinish,
    onMilestone,
    onError,
  }) {
    this.scene = scene;
    this.liftGrid = liftGrid;
    this.santa = santa;
    this.flyingGift = flyingGift;
    this.giftImage = giftImage;
    this.giftName = giftName;
    this.levelLabel = levelLabel;
    this.instruction = instruction;
    this.laneLabel = laneLabel;
    this.scoreBurst = scoreBurst;
    this.controls = controls;
    this.onScore = onScore;
    this.onFinish = onFinish;
    this.onMilestone = onMilestone;
    this.onError = onError;
    this.run = null;
    this.selectedLane = 0;
    this.busy = false;
  }

  begin(run) {
    this.run = run;
    this.selectedLane = Math.min(
      this.selectedLane,
      (run.round?.lifts.length || 2) - 1,
    );
    this.busy = false;
    this.renderRound();
  }

  renderRound() {
    if (!this.run?.round) {
      return;
    }
    const { round } = this.run;
    this.scene.dataset.level = String(round.level);
    this.levelLabel.textContent = `Level ${round.level}`;
    this.giftName.textContent = SYMBOL_NAMES[round.gift] || round.gift;
    this.giftImage.src = `/assets/symbols/${round.gift}.svg`;
    this.giftImage.alt = `${this.giftName.textContent} gift card`;
    this.flyingGift.querySelector("img").src =
      `/assets/symbols/${round.gift}.svg`;
    this.flyingGift.classList.remove("is-flying");
    this.flyingGift.style.removeProperty("--gift-x");
    this.flyingGift.style.removeProperty("--gift-y");
    this.instruction.textContent =
      round.level === 1 ? "Match this gift" : "Three lifts. One match.";
    this.liftGrid.replaceChildren(
      ...round.lifts.map((lift) => this.createLift(lift)),
    );
    this.onScore(this.run);
    this.setLane(this.selectedLane);
  }

  createLift(lift) {
    const article = document.createElement("article");
    article.className = "lift";
    article.dataset.index = String(lift.index);
    article.setAttribute(
      "aria-label",
      `Lift ${lift.index + 1}: a ${lift.age_group} trio whose smiling side pair holds ${SYMBOL_NAMES[lift.symbol]}.`,
    );

    const number = document.createElement("span");
    number.className = "lift-number";
    number.textContent = String(lift.index + 1);
    const door = document.createElement("div");
    door.className = "lift-door";
    const trio = document.createElement("div");
    trio.className = "trio";
    trio.append(
      this.createPassenger(lift, true),
      this.createPassenger(lift, false),
      this.createPassenger(lift, true),
    );
    door.append(trio);
    article.append(number, door);
    return article;
  }

  createPassenger(lift, side) {
    const passenger = document.createElement("div");
    passenger.className = side
      ? "passenger is-side"
      : "passenger passenger--center";
    passenger.dataset.age = lift.age_group;
    passenger.dataset.style = String(lift.trio_id);

    const head = document.createElement("div");
    head.className = "passenger-head";
    const leftEye = document.createElement("span");
    leftEye.className = "eye eye--left";
    const rightEye = document.createElement("span");
    rightEye.className = "eye eye--right";
    const mouth = document.createElement("span");
    mouth.className = "mouth";
    head.append(leftEye, rightEye, mouth);

    const body = document.createElement("div");
    body.className = "passenger-body";
    passenger.append(head, body);

    if (side) {
      const symbol = document.createElement("img");
      symbol.className = "held-symbol";
      symbol.src = `/assets/symbols/${lift.symbol}.svg`;
      symbol.alt = `${SYMBOL_NAMES[lift.symbol] || lift.symbol} gift card`;
      passenger.append(symbol);
    }
    return passenger;
  }

  setLane(index) {
    const count = this.run?.round?.lifts.length || 2;
    const next = Math.max(0, Math.min(count - 1, index));
    this.selectedLane = next;
    this.liftGrid
      .querySelectorAll(".lift")
      .forEach((lift, indexInView) =>
        lift.classList.toggle("is-selected", indexInView === next),
      );
    this.laneLabel.textContent = `Lift ${next + 1} selected`;
  }

  move(direction) {
    if (!this.busy) {
      this.setLane(this.selectedLane + direction);
    }
  }

  laneFromCamera(normalizedX) {
    if (this.busy || !this.run?.round) {
      return;
    }
    const count = this.run.round.lifts.length;
    this.setLane(Math.min(count - 1, Math.floor(normalizedX * count)));
  }

  async jump() {
    if (this.busy || !this.run?.round || this.run.finished) {
      return;
    }
    this.busy = true;
    this.setControlsDisabled(true);
    const selectedLift = this.liftGrid.querySelector(
      `.lift[data-index="${this.selectedLane}"]`,
    );
    const roundNumber = this.run.round.round_number;
    try {
      const payload = {
        run_id: this.run.run_id,
        round_number: roundNumber,
        lift_index: this.selectedLane,
      };
      let result;
      try {
        result = await deliverGift(payload);
      } catch (error) {
        if (
          error?.status === 401 ||
          error?.status === 403 ||
          error?.status === 422 ||
          error?.status === 429
        ) {
          throw error;
        }
        result = await deliverGift(payload);
      }
      this.run = {
        ...this.run,
        score: result.score,
        jumps: result.jumps,
      };
      this.onScore(this.run);
      this.animateDelivery(selectedLift, result);
      if (result.milestones?.length) {
        this.onMilestone(result.milestones);
      }
      await wait(900);
      this.run = result;
      if (result.finished) {
        this.onFinish(result);
      } else {
        this.selectedLane = Math.min(
          this.selectedLane,
          result.round.lifts.length - 1,
        );
        this.renderRound();
      }
    } catch (error) {
      this.onError(error);
    } finally {
      this.busy = false;
      this.setControlsDisabled(false);
    }
  }

  animateDelivery(lift, result) {
    if (!lift) {
      return;
    }
    this.santa.classList.remove("is-jumping");
    void this.santa.offsetWidth;
    this.santa.classList.add("is-jumping");
    lift.classList.add("is-delivering");

    const start = this.flyingGift.getBoundingClientRect();
    const target = lift.getBoundingClientRect();
    this.flyingGift.style.setProperty(
      "--gift-x",
      `${target.left + target.width / 2 - (start.left + start.width / 2)}px`,
    );
    this.flyingGift.style.setProperty(
      "--gift-y",
      `${target.top + target.height * 0.42 - (start.top + start.height / 2)}px`,
    );
    window.requestAnimationFrame(() => {
      this.flyingGift.classList.add("is-flying");
    });

    if (result.matched) {
      lift.classList.add("is-happy");
      this.scoreBurst.classList.remove("is-visible");
      void this.scoreBurst.offsetWidth;
      this.scoreBurst.classList.add("is-visible");
    } else {
      lift.classList.remove("is-happy");
      this.scoreBurst.classList.remove("is-visible");
    }
  }

  setControlsDisabled(disabled) {
    for (const control of this.controls) {
      control.disabled = disabled;
    }
  }
}
