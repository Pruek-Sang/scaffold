import type { FloorLayoutDTO } from "./types";

/** Codes of the drawn fixtures by room, to compare with the 3D view and SN-04. */
export default function FixtureList({ floor }: { floor: FloorLayoutDTO }) {
  const rooms = floor.rooms.flatMap((room) => {
    const tags = (floor.fixtures ?? [])
      .filter((fixture) => fixture.room_id === room.room_id)
      .map((fixture) => fixture.tag);
    return tags.length ? [{ id: room.room_id, name: room.name, tags }] : [];
  });
  return (
    <section className="canvas-tool-section" aria-label="สุขภัณฑ์บนผัง">
      <h2>สุขภัณฑ์บนผัง</h2>
      {!floor.fixtures ? (
        <p>แบบรุ่นนี้ไม่มีบันทึกตำแหน่งสุขภัณฑ์ สัญลักษณ์บนผังเป็นภาพประกอบ</p>
      ) : rooms.length === 0 ? (
        <p>ชั้นนี้ไม่มีสุขภัณฑ์</p>
      ) : (
        <ul>
          {rooms.map((room) => (
            <li key={room.id}>
              {room.name}: {room.tags.join(", ")}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
