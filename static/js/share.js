import { getShareCard } from "./api.js";

function imageFromBlob(blob) {
  return new Promise((resolve, reject) => {
    const image = new Image();
    const url = URL.createObjectURL(blob);
    image.onload = () => {
      URL.revokeObjectURL(url);
      resolve(image);
    };
    image.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("The scorecard preview could not be rendered."));
    };
    image.src = url;
  });
}

function canvasToBlob(canvas) {
  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (blob) {
        resolve(blob);
      } else {
        reject(new Error("The scorecard could not be converted to PNG."));
      }
    }, "image/png");
  });
}

export class ScoreCardShare {
  constructor({ preview, note, onNotice }) {
    this.preview = preview;
    this.note = note;
    this.onNotice = onNotice;
    this.pngBlob = null;
    this.svgBlob = null;
    this.previewUrl = null;
    this.profile = null;
    this.board = null;
  }

  async prepare(profile, board) {
    this.profile = profile;
    this.board = board;
    this.svgBlob = await getShareCard();
    const image = await imageFromBlob(this.svgBlob);
    const canvas = document.createElement("canvas");
    canvas.width = 1200;
    canvas.height = 630;
    const context = canvas.getContext("2d");
    context.drawImage(image, 0, 0, 1200, 630);
    this.pngBlob = await canvasToBlob(canvas);
    if (this.previewUrl) {
      URL.revokeObjectURL(this.previewUrl);
    }
    this.previewUrl = URL.createObjectURL(this.pngBlob);
    this.preview.src = this.previewUrl;
    this.preview.alt = `Scorecard for ${profile.user.username}`;
    this.note.textContent =
      "Download the card, then attach it in the app. Only WhatsApp gets the caption prefilled.";
    return this.pngBlob;
  }

  caption() {
    const current = this.board?.current_user;
    if (!current || !this.profile?.user) {
      return "I played Christmas × Microsoft!";
    }
    return [
      `${this.profile.user.username} scored ${current.best_score} points`,
      `and reached leaderboard rank #${current.rank}`,
      "in Christmas × Microsoft.",
      window.location.origin,
    ].join(" ");
  }

  filename() {
    return `christmas-microsoft-${this.board?.current_user?.best_score || "score"}.png`;
  }

  download() {
    if (!this.pngBlob) {
      throw new Error("Prepare the scorecard first.");
    }
    const url = URL.createObjectURL(this.pngBlob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = this.filename();
    anchor.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  async nativeShare() {
    if (!this.pngBlob) {
      throw new Error("Prepare the scorecard first.");
    }
    const file = new File([this.pngBlob], this.filename(), {
      type: "image/png",
    });
    const data = {
      title: "Christmas × Microsoft score",
      text: this.caption(),
      files: [file],
    };
    if (navigator.share && (!navigator.canShare || navigator.canShare(data))) {
      try {
        await navigator.share(data);
        this.onNotice("Scorecard shared.");
      } catch (error) {
        if (error?.name !== "AbortError") {
          throw error;
        }
      }
      return true;
    }
    this.download();
    this.onNotice("PNG downloaded. Attach it in your social app.");
    return false;
  }

  async copyCaption() {
    try {
      await navigator.clipboard.writeText(this.caption());
      this.onNotice("Caption copied.");
    } catch {
      this.onNotice("Copy was blocked. Use the platform handoff below.");
    }
  }

  async handoff(platform) {
    if (!this.pngBlob) {
      throw new Error("Prepare the scorecard first.");
    }
    this.download();
    await this.copyCaption();
    const destinations = {
      linkedin: "https://www.linkedin.com/feed/",
      facebook: "https://www.facebook.com/",
      instagram: "https://www.instagram.com/",
      youtube: "https://www.youtube.com/upload",
      whatsapp: `https://wa.me/?text=${encodeURIComponent(this.caption())}`,
    };
    window.open(destinations[platform], "_blank", "noopener,noreferrer");
    this.note.textContent =
      platform === "whatsapp"
        ? "Caption opened in WhatsApp. Attach the downloaded PNG there."
        : `PNG saved. Attach it when ${platform[0].toUpperCase()}${platform.slice(1)} opens.`;
  }
}
