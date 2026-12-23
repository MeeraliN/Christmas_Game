const POSE_CONNECTIONS = [
  [11, 12],
  [11, 13],
  [13, 15],
  [12, 14],
  [14, 16],
  [11, 23],
  [12, 24],
  [23, 24],
  [23, 25],
  [25, 27],
  [24, 26],
  [26, 28],
  [0, 11],
  [0, 12],
];

const HAND_CONNECTIONS = [
  [0, 1], [1, 2], [2, 3], [3, 4],
  [0, 5], [5, 6], [6, 7], [7, 8],
  [5, 9], [9, 10], [10, 11], [11, 12],
  [9, 13], [13, 14], [14, 15], [15, 16],
  [13, 17], [17, 18], [18, 19], [19, 20],
  [0, 17],
];

function average(...values) {
  return values.reduce((total, value) => total + value, 0) / values.length;
}

function median(values) {
  const sorted = [...values].sort((left, right) => left - right);
  const middle = Math.floor(sorted.length / 2);
  return sorted.length % 2
    ? sorted[middle]
    : (sorted[middle - 1] + sorted[middle]) / 2;
}

export class CameraTracker {
  constructor({ video, canvas, onStatus, onLane, onJump, onHands }) {
    this.video = video;
    this.canvas = canvas;
    this.context = canvas.getContext("2d");
    this.onStatus = onStatus;
    this.onLane = onLane;
    this.onJump = onJump;
    this.onHands = onHands;
    this.stream = null;
    this.poseLandmarker = null;
    this.handLandmarker = null;
    this.frameRequest = 0;
    this.running = false;
    this.lastVideoTime = -1;
    this.baselineSamples = [];
    this.baselineY = null;
    this.baselineHeadY = null;
    this.airborne = false;
    this.lastJumpAt = 0;
    this.selectedLane = -1;
    this.generation = 0;
    this.startPromise = null;
  }

  start() {
    if (this.stream && this.running) {
      return Promise.resolve(true);
    }
    if (this.startPromise) {
      return this.startPromise;
    }
    const generation = ++this.generation;
    const startPromise = this.startForGeneration(generation);
    this.startPromise = startPromise;
    startPromise.finally(() => {
      if (this.startPromise === startPromise) {
        this.startPromise = null;
      }
    });
    return startPromise;
  }

  async startForGeneration(generation) {
    if (!window.isSecureContext) {
      this.onStatus("Camera needs HTTPS. Use buttons for now.", "error");
      return false;
    }
    if (!navigator.mediaDevices?.getUserMedia) {
      this.onStatus("Camera is unavailable. Use buttons for now.", "error");
      return false;
    }

    let acquiredStream = null;
    try {
      acquiredStream = await navigator.mediaDevices.getUserMedia({
        video: {
          facingMode: { ideal: "user" },
          width: { ideal: 720 },
          height: { ideal: 960 },
        },
        audio: false,
      });
      if (generation !== this.generation) {
        acquiredStream.getTracks().forEach((track) => track.stop());
        return false;
      }
      this.stream = acquiredStream;
      this.video.srcObject = this.stream;
      await this.video.play();
      if (generation !== this.generation) {
        acquiredStream.getTracks().forEach((track) => track.stop());
        if (this.stream === acquiredStream) {
          this.stream = null;
        }
        if (this.video.srcObject === acquiredStream) {
          this.video.srcObject = null;
        }
        return false;
      }
      this.running = true;
      this.onStatus("Camera on. Calibrating body…", "active");
      this.canvas.hidden = false;
      await this.loadTrackers(generation);
      if (generation !== this.generation) {
        return false;
      }
      const startLoop = () => {
        if (generation === this.generation) {
          this.loop();
        }
      };
      this.video.addEventListener("loadeddata", startLoop, { once: true });
      if (this.video.readyState >= 2) {
        startLoop();
      }
      return true;
    } catch (error) {
      acquiredStream?.getTracks().forEach((track) => track.stop());
      if (generation !== this.generation) {
        return false;
      }
      this.stop();
      const denied =
        error?.name === "NotAllowedError" ||
        error?.name === "PermissionDeniedError";
      this.onStatus(
        denied
          ? "Camera permission was not allowed. Buttons still work."
          : "Camera could not start. Buttons still work.",
        "error",
      );
      return false;
    }
  }

  async loadTrackers(generation) {
    let poseLandmarker = null;
    let handLandmarker = null;
    try {
      const vision = await import(
        "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.21"
      );
      const files = await vision.FilesetResolver.forVisionTasks(
        "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.21/wasm",
      );
      const poseOptions = {
        baseOptions: {
          modelAssetPath:
            "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task",
        },
        runningMode: "VIDEO",
        numPoses: 1,
        minPoseDetectionConfidence: 0.55,
        minPosePresenceConfidence: 0.55,
        minTrackingConfidence: 0.55,
      };
      const handOptions = {
        baseOptions: {
          modelAssetPath:
            "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task",
        },
        runningMode: "VIDEO",
        numHands: 2,
        minHandDetectionConfidence: 0.55,
        minHandPresenceConfidence: 0.55,
        minTrackingConfidence: 0.55,
      };

      try {
        poseLandmarker =
          await vision.PoseLandmarker.createFromOptions(files, {
            ...poseOptions,
            baseOptions: {
              ...poseOptions.baseOptions,
              delegate: "GPU",
            },
          });
        handLandmarker =
          await vision.HandLandmarker.createFromOptions(files, {
            ...handOptions,
            baseOptions: {
              ...handOptions.baseOptions,
              delegate: "GPU",
            },
          });
      } catch {
        poseLandmarker?.close();
        handLandmarker?.close();
        poseLandmarker =
          await vision.PoseLandmarker.createFromOptions(files, poseOptions);
        handLandmarker =
          await vision.HandLandmarker.createFromOptions(files, handOptions);
      }
      if (generation !== this.generation) {
        poseLandmarker?.close();
        handLandmarker?.close();
        return;
      }
      this.poseLandmarker = poseLandmarker;
      this.handLandmarker = handLandmarker;
      this.onStatus("Body tracking on. Stand naturally.", "active");
    } catch {
      poseLandmarker?.close();
      handLandmarker?.close();
      if (generation === this.generation) {
        this.poseLandmarker = null;
        this.handLandmarker = null;
        this.onStatus(
          "Camera preview on. Tracking unavailable; use buttons.",
          "active",
        );
      }
    }
  }

  stop() {
    this.generation += 1;
    this.startPromise = null;
    this.running = false;
    if (this.frameRequest) {
      cancelAnimationFrame(this.frameRequest);
    }
    this.frameRequest = 0;
    this.stream?.getTracks().forEach((track) => track.stop());
    this.stream = null;
    this.video.srcObject = null;
    this.poseLandmarker?.close();
    this.handLandmarker?.close();
    this.poseLandmarker = null;
    this.handLandmarker = null;
    this.baselineSamples = [];
    this.baselineY = null;
    this.baselineHeadY = null;
    this.airborne = false;
    this.context?.clearRect(0, 0, this.canvas.width, this.canvas.height);
  }

  loop = () => {
    if (!this.running) {
      return;
    }
    this.frameRequest = requestAnimationFrame(this.loop);
    if (
      this.video.readyState < 2 ||
      (!this.poseLandmarker && !this.handLandmarker) ||
      this.video.currentTime === this.lastVideoTime
    ) {
      return;
    }
    this.lastVideoTime = this.video.currentTime;
    const now = performance.now();
    const poseResult = this.poseLandmarker?.detectForVideo(this.video, now);
    const handResult = this.handLandmarker?.detectForVideo(this.video, now);
    this.resizeCanvas();
    this.context.clearRect(0, 0, this.canvas.width, this.canvas.height);
    const pose = poseResult?.landmarks?.[0];
    if (pose) {
      this.drawSkeleton(pose, POSE_CONNECTIONS, "#75f5d4", 4.5);
      this.trackBody(pose);
    }
    for (const hand of handResult?.landmarks || []) {
      this.drawSkeleton(hand, HAND_CONNECTIONS, "#ffd166", 3);
    }
  };

  resizeCanvas() {
    const width = this.video.videoWidth || 720;
    const height = this.video.videoHeight || 960;
    if (this.canvas.width !== width || this.canvas.height !== height) {
      this.canvas.width = width;
      this.canvas.height = height;
    }
  }

  drawSkeleton(landmarks, connections, color, size) {
    this.context.save();
    this.context.lineWidth = Math.max(2, size * 0.6);
    this.context.strokeStyle = color;
    this.context.shadowColor = color;
    this.context.shadowBlur = 8;
    for (const [from, to] of connections) {
      if (!landmarks[from] || !landmarks[to]) {
        continue;
      }
      this.context.beginPath();
      this.context.moveTo(
        landmarks[from].x * this.canvas.width,
        landmarks[from].y * this.canvas.height,
      );
      this.context.lineTo(
        landmarks[to].x * this.canvas.width,
        landmarks[to].y * this.canvas.height,
      );
      this.context.stroke();
    }
    for (const point of landmarks) {
      if ((point.visibility ?? 1) < 0.35) {
        continue;
      }
      this.context.beginPath();
      this.context.fillStyle = color;
      this.context.arc(
        point.x * this.canvas.width,
        point.y * this.canvas.height,
        size,
        0,
        Math.PI * 2,
      );
      this.context.fill();
    }
    this.context.restore();
  }

  trackBody(landmarks) {
    const required = [0, 11, 12, 15, 16, 23, 24];
    if (required.some((index) => (landmarks[index]?.visibility ?? 0) < 0.45)) {
      return;
    }
    const headY = landmarks[0].y;
    const shoulderY = average(landmarks[11].y, landmarks[12].y);
    const bodyY = average(
      landmarks[11].y,
      landmarks[12].y,
      landmarks[23].y,
      landmarks[24].y,
    );
    const torsoHeight = Math.max(
      0.12,
      Math.abs(average(landmarks[23].y, landmarks[24].y) - shoulderY),
    );
    const rawX = average(landmarks[11].x, landmarks[12].x);
    const mirroredX = Math.min(0.98, Math.max(0.02, 1 - rawX));
    this.onLane(mirroredX);
    this.onHands(this.handHeight(landmarks, headY, shoulderY));

    if (this.baselineSamples.length < 30) {
      this.baselineSamples.push(bodyY);
      this.baselineY = median(this.baselineSamples);
      this.baselineHeadY =
        this.baselineHeadY === null
          ? headY
          : this.baselineHeadY * 0.8 + headY * 0.2;
      this.onStatus("Stand still a moment to calibrate…", "active");
      return;
    }

    const threshold = Math.max(0.035, torsoHeight * 0.19);
    const bodyRise = this.baselineY - bodyY;
    const headRise = this.baselineHeadY - headY;
    const now = performance.now();
    if (
      !this.airborne &&
      bodyRise > threshold &&
      headRise > threshold * 0.72 &&
      now - this.lastJumpAt > 900
    ) {
      this.airborne = true;
      this.lastJumpAt = now;
      this.onJump();
    }
    if (this.airborne && bodyRise < threshold * 0.35) {
      this.airborne = false;
    }
    if (!this.airborne && bodyRise < threshold * 0.25) {
      this.baselineY = this.baselineY * 0.985 + bodyY * 0.015;
      this.baselineHeadY =
        this.baselineHeadY * 0.985 + headY * 0.015;
    }
    this.onStatus("Body and hand tracking active", "active");
  }

  handHeight(landmarks, headY, shoulderY) {
    const wristY = Math.min(landmarks[15].y, landmarks[16].y);
    if (wristY < headY - 0.01) {
      return "Hands above head";
    }
    if (wristY < shoulderY + 0.01) {
      return "Hands above shoulders";
    }
    return "Hands below shoulders";
  }
}
