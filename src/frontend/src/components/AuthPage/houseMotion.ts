import { buildHouseScene, HOUSE_NAMES, openHinge } from "./houseScene";

/** One cycle: hold, take apart, swap to the next house, put together, hold. */
const OPEN_AT = 1.6;
const OPEN_FOR = 2.65;
const SWAP_AT = 4.55;
const SWAP_FOR = 1.65;
const CLOSE_AT = 6.65;
const CLOSE_FOR = 2.8;
const CYCLE = 9.6;
/** A chosen house arrives a little faster than the idle loop. */
const CHOICE_SPEED = 1.72;

const FIXED_PARTS = new Set(["frame", "slab", "rear"]);
const SERVICE_PARTS = new Set(["water", "power", "drains"]);
const FRONT_PARTS = new Set(["facade", "canopy"]);

const clamp = (t: number) => Math.min(1, Math.max(0, t));
const smooth = (t: number) => {
  const c = clamp(t);
  return c * c * (3 - 2 * c);
};

/** The time inside the opening phase at which the house is open by `amount`. */
export function timeForAmount(amount: number): number {
  if (amount < 0.001) return 0;
  let low = 0;
  let high = 1;
  for (let i = 0; i < 16; i++) {
    const middle = (low + high) / 2;
    if (smooth(middle) > amount) high = middle;
    else low = middle;
  }
  return OPEN_AT + (OPEN_FOR * (low + high)) / 2;
}

/** How far apart the house is, and how far the next one has replaced it. */
export function frameAt(time: number): { amount: number; swap: number } {
  return {
    amount:
      smooth((time - OPEN_AT) / OPEN_FOR) -
      smooth((time - CLOSE_AT) / CLOSE_FOR),
    swap: smooth((time - SWAP_AT) / SWAP_FOR),
  };
}

export interface HouseShowEvents {
  onHouse: (index: number) => void;
  onPlaying: (playing: boolean) => void;
  /** Called every drawn frame with 0 (assembled) to 1 (taken apart). */
  onAmount: (amount: number) => void;
}

export interface HouseShow {
  choose: (index: number) => void;
  toggle: () => void;
  /** Stops the loop where it is, before the visitor drags the slider. */
  hold: () => void;
  setAmount: (amount: number) => void;
  destroy: () => void;
}

interface Part {
  element: SVGGElement;
  name: string;
  x: number;
  y: number;
  start: number;
  depth: number;
  turn?: (amount: number) => void;
}

/**
 * Draws the houses into `svg` and runs their loop until `destroy` is called.
 * The width of `screen` picks the wide or narrow composition.
 */
export function startHouseShow(
  svg: SVGSVGElement,
  frame: HTMLElement,
  screen: HTMLElement,
  events: HouseShowEvents,
): HouseShow {
  const scene = buildHouseScene();
  svg.innerHTML = scene.markup;

  const camera = svg.querySelector<SVGGElement>(".house-camera");
  const guides = [...svg.querySelectorAll<SVGElement>(".house-guide")];
  const turns = new Map<Element, (amount: number) => void>();
  svg.querySelectorAll(".house-hinge").forEach((group, index) => {
    const hinge = scene.hinges[index];
    const owner = group.parentElement;
    if (!hinge || !owner) return;
    const polygons = [...group.children];
    let previous = 0;
    turns.set(owner, (amount) => {
      if (amount === previous) return;
      previous = amount;
      hinge.shapes.forEach((shape, i) =>
        polygons[i]?.setAttribute("points", openHinge(hinge, shape, amount)),
      );
    });
  });
  const buildings = [
    ...svg.querySelectorAll<SVGGElement>(".house-building"),
  ].map((group) => ({
    group,
    parts: [...group.querySelectorAll<SVGGElement>(".house-part")].map(
      (element): Part => {
        const [x = 0, y = 0, start = 0, depth = 1] = (
          element.dataset.shift ?? ""
        )
          .split(" ")
          .map(Number);
        const name = element.dataset.part ?? "";
        return { element, name, x, y, start, depth, turn: turns.get(element) };
      },
    ),
  }));

  const count = HOUSE_NAMES.length;
  const calm =
    window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
  let width = screen.clientWidth;
  let from = 0;
  let to = 1;
  let time = 0;
  let amount = 0;
  let shown = -1;
  let goal = -1;
  let playing = false;
  let lastTick = 0;
  let request = 0;
  let leanX = 0;
  let leanY = 0;

  function render(nextAmount: number, swap: number) {
    amount = nextAmount;
    events.onAmount(amount);
    const current = swap >= 0.5 ? to : from;
    if (current !== shown) {
      shown = current;
      events.onHouse(shown);
    }
    const narrow = width <= 625;
    const scale = (narrow ? 1.135 : 1.245) - 0.24 * amount;
    const shift = (narrow ? -8 : -28) + amount * (narrow ? 9 : 20);
    camera?.setAttribute(
      "transform",
      `translate(${(shift + leanX).toFixed(2)} ${(55 * amount - 53 + leanY).toFixed(2)}) scale(${scale.toFixed(4)})`,
    );
    for (const guide of guides) guide.style.opacity = String(amount * 0.8);

    buildings.forEach(({ group, parts }, index) => {
      const arriving = index === to;
      const visible = index === from ? swap < 1 : arriving && swap > 0;
      group.style.display = visible ? "" : "none";
      if (!visible) return;
      for (const part of parts) {
        const travel = smooth((amount - part.start) / (1 - part.start));
        const replaced = FIXED_PARTS.has(part.name)
          ? Number(swap === 1)
          : smooth((swap - part.start * 0.76) / 0.63);
        const gone = arriving ? 1 - replaced : replaced;
        const lit = SERVICE_PARTS.has(part.name)
          ? smooth((amount - 0.18) / 0.5)
          : 1;
        part.element.style.opacity = String((1 - gone) * lit);
        part.turn?.(travel);

        // The west roof crosses toward the form on wide screens; the front
        // wall is held back so it stays clear of the fields.
        const reach =
          !narrow && part.name === "west" ? (width <= 900 ? 48 : 92) : 0;
        const hold = FRONT_PARTS.has(part.name)
          ? narrow || width >= 830
            ? 11
            : 23
          : 0;
        const drift = arriving ? -gone : gone;
        const x =
          (part.x - reach + hold) * travel +
          drift * (part.name === "west" ? 16 : 8) +
          leanX * (part.depth - 0.6);
        const y = part.y * travel + drift * 16 + leanY * (part.depth - 0.6);
        part.element.setAttribute(
          "transform",
          `translate(${x.toFixed(2)} ${y.toFixed(2)})`,
        );
      }
    });
  }

  function draw() {
    const next = frameAt(time);
    render(next.amount, next.swap);
  }

  function tick(now: number) {
    if (!playing) return;
    const seconds = lastTick ? Math.min(0.09, (now - lastTick) / 1000) : 0;
    lastTick = now;
    time += seconds * (goal >= 0 ? CHOICE_SPEED : 1);
    if (time >= CYCLE) {
      const arrived = goal === to;
      from = to;
      to = goal >= 0 && !arrived ? goal : (from + 1) % count;
      time = 0;
      if (arrived) {
        goal = -1;
        run(false);
      }
    }
    draw();
    if (playing) request = requestAnimationFrame(tick);
  }

  function run(on: boolean) {
    cancelAnimationFrame(request);
    playing = on;
    lastTick = 0;
    events.onPlaying(on);
    if (on) request = requestAnimationFrame(tick);
  }

  /** Continues from the house and opening that are on screen now. */
  function settle() {
    goal = -1;
    from = Math.max(0, shown);
    to = (from + 1) % count;
    time = timeForAmount(amount);
  }

  function choose(index: number) {
    if (calm) {
      from = index;
      to = (index + 1) % count;
      time = 0;
      run(false);
      render(0, 0);
      return;
    }
    settle();
    if (from !== index) {
      to = index;
      goal = index;
      time = Math.max(time, OPEN_AT);
      run(true);
      return;
    }
    if (amount < 0.002) {
      time = 0;
      run(false);
      render(0, 0);
      return;
    }
    // Already on this house: put it back together from where it is.
    to = index;
    from = (index + 2) % count;
    goal = index;
    time =
      CLOSE_AT + CLOSE_FOR * (1 - (timeForAmount(amount) - OPEN_AT) / OPEN_FOR);
    run(true);
  }

  const lean = (event: PointerEvent) => {
    if (calm || !playing || event.pointerType !== "mouse") return;
    const area = frame.getBoundingClientRect();
    leanX = (event.clientX - area.left - area.width / 2) * 0.024;
    leanY = (event.clientY - area.top - area.height / 2) * 0.025;
  };
  const unlean = () => {
    leanX = 0;
    leanY = 0;
  };
  frame.addEventListener("pointermove", lean);
  frame.addEventListener("pointerleave", unlean);

  const resize =
    typeof ResizeObserver === "undefined"
      ? null
      : new ResizeObserver(() => {
          if (!screen.clientWidth || screen.clientWidth === width) return;
          width = screen.clientWidth;
          // A paused drawing keeps the opening the visitor left it at.
          if (!playing) {
            const { swap } = frameAt(time);
            render(amount, swap);
          }
        });
  resize?.observe(screen);

  draw();
  run(!calm);

  return {
    choose,
    toggle: () => {
      goal = -1;
      run(!playing);
    },
    hold: () => run(false),
    setAmount: (next) => {
      run(false);
      amount = clamp(next);
      settle();
      render(amount, 0);
    },
    destroy: () => {
      cancelAnimationFrame(request);
      playing = false;
      resize?.disconnect();
      frame.removeEventListener("pointermove", lean);
      frame.removeEventListener("pointerleave", unlean);
      svg.replaceChildren();
    },
  };
}
