/** Pixels of the photographed stage that are neither the empty stage nor near the sheet. */
export async function readAroundSheet(png: string) {
  type Node = {
    getClientRect(
      options: object,
    ): Record<"x" | "y" | "width" | "height", number>;
    find(selector: string): Node[];
  };
  const { Konva } = window as unknown as { Konva: { stages: Node[] } };
  const sheet = Konva.stages
    .at(-1)!
    .find(".plan-sheet")[0]!
    .getClientRect({ skipShadow: true });
  const image = new Image();
  image.src = `data:image/png;base64,${png}`;
  await image.decode();
  const canvas = document.createElement("canvas");
  canvas.width = image.width;
  canvas.height = image.height;
  const context = canvas.getContext("2d")!;
  context.drawImage(image, 0, 0);
  const { data } = context.getImageData(0, 0, image.width, image.height);
  // The sheet has a soft shadow, and the stage has round corners.
  const shadow = 24;
  let stray = 0;
  for (let y = 10; y < image.height - 10; y += 1)
    for (let x = 10; x < image.width - 10; x += 1) {
      if (
        x > sheet.x - shadow &&
        x < sheet.x + sheet.width + shadow &&
        y > sheet.y - shadow &&
        y < sheet.y + sheet.height + shadow
      )
        continue;
      const at = (y * image.width + x) * 4;
      if (
        Math.abs(data[at]! - 244) > 2 ||
        Math.abs(data[at + 1]! - 246) > 2 ||
        Math.abs(data[at + 2]! - 247) > 2
      )
        stray += 1;
    }
  return {
    stages: Konva.stages.length,
    canvases: document.querySelectorAll(".konvajs-content canvas").length,
    stray,
  };
}
