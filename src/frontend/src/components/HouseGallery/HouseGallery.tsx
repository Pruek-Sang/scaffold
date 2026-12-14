import { ArrowLeft, ArrowRight } from "lucide-react";
import { Link, useLocation } from "react-router-dom";

export default function HouseGallery() {
  const { state } = useLocation();
  return (
    <main className="house-gallery">
      <header>
        <Link to={state?.from === "/brief" ? "/brief" : "/"}>
          <ArrowLeft aria-hidden="true" size={18} /> ย้อนกลับ
        </Link>
        <Link to="/brief">
          ข้ามไป Brief <ArrowRight aria-hidden="true" size={18} />
        </Link>
      </header>
      <h1>คลังแบบบ้าน</h1>
      <p>เลือกภาพแนวคิดเพื่อประกอบ Brief หรือข้ามไปเขียนความต้องการได้เลย</p>
    </main>
  );
}
