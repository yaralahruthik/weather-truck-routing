export const LAST_HOUR = 48;

/** How quickly the picture catches up with the slider. Smaller is faster. */
const CATCH_UP_MS = 70;
const PLAY_HOURS_PER_SECOND = 4;
/** With reduced motion, playback steps between hours instead of gliding. */
const STEP_MS = 700;
const CLOSE_ENOUGH = 0.004;

type Listener = () => void;

/**
 * The Forecast Hour shown everywhere.
 *
 * The slider stops on whole hours, while the map glides between them. `target` is the whole
 * hour and changes rarely, so React can follow it. `shown` changes every animation frame, so
 * only the map does. Frames run only while something is moving.
 */
export class ForecastClock {
  #target = 0;
  #shown = 0;
  #playing = false;
  #frame = 0;
  #lastTime = 0;
  #sinceStep = 0;
  readonly #targetListeners = new Set<Listener>();
  readonly #frameListeners = new Set<Listener>();
  readonly #prefersStillness: () => boolean;

  constructor(prefersStillness: () => boolean = () => false) {
    this.#prefersStillness = prefersStillness;
  }

  get target(): number {
    return this.#target;
  }

  get shown(): number {
    return this.#shown;
  }

  get playing(): boolean {
    return this.#playing;
  }

  /** Runs when the whole hour changes, or when playback starts or stops. */
  readonly subscribe = (listener: Listener): (() => void) => {
    this.#targetListeners.add(listener);
    return () => this.#targetListeners.delete(listener);
  };

  /** Runs at most once per animation frame, when the shown moment changes. */
  readonly subscribeToFrames = (listener: Listener): (() => void) => {
    this.#frameListeners.add(listener);
    return () => this.#frameListeners.delete(listener);
  };

  /** Moves to a whole hour. This stops playback, because the driver has taken over. */
  seek(hour: number): void {
    this.#playing = false;
    this.#setTarget(Math.min(LAST_HOUR, Math.max(0, Math.round(hour))), true);
    this.#run();
  }

  /** Returns to departure at once, for a new Trip. */
  reset(): void {
    this.#playing = false;
    this.#shown = 0;
    this.#setTarget(0, true);
    this.#emit(this.#frameListeners);
  }

  toggle(): void {
    this.#playing = !this.#playing;
    this.#sinceStep = 0;
    if (this.#playing && this.#target >= LAST_HOUR) {
      this.#shown = 0;
      this.#target = 0;
    }
    // Pausing between hours settles on the nearest stop.
    if (!this.#playing) this.#target = Math.round(this.#shown);
    this.#emit(this.#targetListeners);
    this.#run();
  }

  #setTarget(hour: number, always = false): void {
    if (hour === this.#target && !always) return;
    this.#target = hour;
    this.#emit(this.#targetListeners);
  }

  #run(): void {
    if (this.#frame !== 0) return;
    this.#lastTime = performance.now();
    this.#frame = requestAnimationFrame(this.#tick);
  }

  readonly #tick = (now: number): void => {
    // A background tab can pause for minutes. Continue from where it stopped instead.
    const elapsed = Math.min(Math.max(now - this.#lastTime, 0), 100);
    this.#lastTime = now;
    const before = this.#shown;

    if (this.#prefersStillness()) {
      this.#sinceStep += elapsed;
      if (this.#playing && this.#sinceStep >= STEP_MS) {
        this.#sinceStep = 0;
        this.#setTarget(Math.min(LAST_HOUR, this.#target + 1));
      }
      this.#shown = this.#target;
    } else if (this.#playing) {
      this.#shown = Math.min(LAST_HOUR, this.#shown + (elapsed / 1000) * PLAY_HOURS_PER_SECOND);
      this.#setTarget(Math.floor(this.#shown));
    } else {
      const gap = this.#target - this.#shown;
      this.#shown += gap * (1 - Math.exp(-elapsed / CATCH_UP_MS));
      if (Math.abs(this.#target - this.#shown) < CLOSE_ENOUGH) this.#shown = this.#target;
    }

    if (this.#playing && this.#shown >= LAST_HOUR) {
      this.#playing = false;
      this.#emit(this.#targetListeners);
    }
    if (this.#shown !== before) this.#emit(this.#frameListeners);

    const moving = this.#playing || this.#shown !== this.#target;
    this.#frame = moving ? requestAnimationFrame(this.#tick) : 0;
  };

  #emit(listeners: ReadonlySet<Listener>): void {
    for (const listener of listeners) listener();
  }
}
