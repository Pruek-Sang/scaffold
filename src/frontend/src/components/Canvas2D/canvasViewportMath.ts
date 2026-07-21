export interface ViewportSize {
  width: number;
  height: number;
}

export interface CanvasBounds {
  width: number;
  height: number;
  minX: number;
  minY: number;
}

export interface StageTransform {
  scale: number;
  x: number;
  y: number;
}

const MIN_STAGE_SCALE = 0.2;
const MAX_STAGE_SCALE = 3;

export function stabilizeViewportSize(
  previous: ViewportSize,
  next: ViewportSize,
  epsilonPx = 1,
): ViewportSize {
  const measured = {
    width: Math.round(next.width),
    height: Math.round(next.height),
  };
  if (measured.width <= 0 || measured.height <= 0) {
    return previous;
  }
  if (
    Math.abs(previous.width - measured.width) <= epsilonPx &&
    Math.abs(previous.height - measured.height) <= epsilonPx
  ) {
    return previous;
  }
  return measured;
}

export function calculateFitTransform(
  bounds: CanvasBounds,
  viewport: ViewportSize,
  paddingPx: number,
): StageTransform {
  const usableWidth = Math.max(viewport.width - paddingPx * 2, 1);
  const usableHeight = Math.max(viewport.height - paddingPx * 2, 1);
  const scale = Math.max(
    MIN_STAGE_SCALE,
    Math.min(
      Math.min(usableWidth / bounds.width, usableHeight / bounds.height),
      MAX_STAGE_SCALE,
    ),
  );

  return {
    scale,
    x: (viewport.width - bounds.width * scale) / 2 - bounds.minX * scale,
    // Keep the drawing at a stable top datum. Vertical centering made short
    // plans appear to drift when browser chrome or responsive panels changed.
    y: paddingPx - bounds.minY * scale,
  };
}

export function calculateWheelTransform(
  current: StageTransform,
  pointer: { x: number; y: number },
  deltaY: number,
): StageTransform {
  const scaleFactor = 1.1;
  const requestedScale =
    deltaY < 0 ? current.scale * scaleFactor : current.scale / scaleFactor;
  const scale = Math.max(
    MIN_STAGE_SCALE,
    Math.min(requestedScale, MAX_STAGE_SCALE),
  );
  const modelPoint = {
    x: (pointer.x - current.x) / current.scale,
    y: (pointer.y - current.y) / current.scale,
  };
  return {
    scale,
    x: pointer.x - modelPoint.x * scale,
    y: pointer.y - modelPoint.y * scale,
  };
}
