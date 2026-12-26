import { Pause, Play } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { type HouseShow, startHouseShow } from "./houseMotion";
import { HOUSE_NAMES } from "./houseScene";

const HOUSE_ICONS = [
  "M3 21V11L18 2 33 11V21H3ZM13 21V12H23V21",
  "M2 21V11H11V3H32V21H2ZM11 11H34M11 15H24V21",
  "M2 21V10L10 2 18 10 26 5 34 10V21H2ZM18 10V21M8 21V13H13V21",
];

/** Sample houses that come apart and go back together. Decoration for sign-in. */
export default function HouseShowcase() {
  const frameRef = useRef<HTMLDivElement>(null);
  const svgRef = useRef<SVGSVGElement>(null);
  const sliderRef = useRef<HTMLInputElement>(null);
  const showRef = useRef<HouseShow | null>(null);
  const [house, setHouse] = useState(0);
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    const frame = frameRef.current;
    if (!svgRef.current || !frame) return;
    const screen = frame.closest<HTMLElement>(".login-screen") ?? frame;
    const show = startHouseShow(svgRef.current, frame, screen, {
      onHouse: setHouse,
      onPlaying: setPlaying,
      // Written straight to the slider so a frame does not re-render React.
      onAmount: (amount) => {
        if (sliderRef.current)
          sliderRef.current.value = String(Math.round(amount * 100));
      },
    });
    showRef.current = show;
    return () => {
      showRef.current = null;
      show.destroy();
    };
  }, []);

  return (
    <div
      className="login-art"
      data-playing={playing}
      data-testid="house-showcase"
    >
      <div className="login-art-head">
        <span className="login-art-name">{HOUSE_NAMES[house]}</span>
        <div className="login-picks" role="group" aria-label="เลือกแบบบ้าน">
          {HOUSE_NAMES.map((name, index) => (
            <button
              aria-label={name}
              aria-pressed={house === index}
              key={name}
              onClick={() => showRef.current?.choose(index)}
              type="button"
            >
              <svg aria-hidden="true" viewBox="0 0 36 24">
                <path d={HOUSE_ICONS[index]} />
              </svg>
              0{index + 1}
            </button>
          ))}
        </div>
      </div>
      <div className="login-model" ref={frameRef}>
        <svg
          aria-label="ภาพตัวอย่างบ้านสามแบบ แยกหลังคา ผนัง เฟอร์นิเจอร์ งานไฟ ท่อ และโครงสร้าง แล้วประกอบเป็นหลังถัดไป"
          className="login-houses"
          ref={svgRef}
          role="img"
          viewBox="-282 -237 564 448"
        />
      </div>
      <div className="login-transport">
        <button
          aria-label={playing ? "หยุดภาพเคลื่อนไหว" : "เล่นภาพเคลื่อนไหว"}
          className="login-pause"
          onClick={() => showRef.current?.toggle()}
          type="button"
        >
          {playing ? (
            <Pause aria-hidden="true" fill="currentColor" size={15} />
          ) : (
            <Play aria-hidden="true" fill="currentColor" size={15} />
          )}
        </button>
        <span aria-hidden="true">ประกอบ</span>
        <input
          aria-label="แยกชิ้นส่วนบ้าน"
          defaultValue={0}
          max={100}
          min={0}
          onPointerDown={() => showRef.current?.hold()}
          onInput={(event) =>
            showRef.current?.setAmount(Number(event.currentTarget.value) / 100)
          }
          ref={sliderRef}
          step={1}
          type="range"
        />
        <span aria-hidden="true">แยกชิ้น</span>
      </div>
    </div>
  );
}
