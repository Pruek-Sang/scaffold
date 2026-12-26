import { createElement } from "react";
import type { CSSProperties, ReactNode } from "react";

type KonvaShimProps = {
  children?: ReactNode;
  fill?: string;
  height?: number;
  id?: string;
  style?: CSSProperties;
  text?: string;
  width?: number;
};

function createKonvaShim(name: string) {
  return function KonvaShim({
    children,
    fill,
    height,
    id,
    style,
    text,
    width,
  }: KonvaShimProps) {
    return createElement(
      "div",
      {
        "data-konva-node": name,
        "data-konva-id": id,
        style: {
          background: name === "Rect" ? fill : undefined,
          minHeight: height,
          width,
          ...style,
        },
      },
      text ?? children,
    );
  };
}

export const Group = createKonvaShim("Group");
export const Layer = createKonvaShim("Layer");
export const Line = createKonvaShim("Line");
export const Rect = createKonvaShim("Rect");
export const Stage = createKonvaShim("Stage");
export const Text = createKonvaShim("Text");
