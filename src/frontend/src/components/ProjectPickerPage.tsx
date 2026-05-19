import { useQuery } from "@tanstack/react-query";
import { FolderOpen, Loader2 } from "lucide-react";
import type { FC } from "react";
import { useNavigate } from "react-router-dom";

import { fetchProjects, type ProjectRead } from "../services/scaffoldApi";

interface ProjectPickerPageProps {
  target: "brief" | "canvas" | "documents";
}

const TARGET_LABELS: Record<ProjectPickerPageProps["target"], string> = {
  brief: "Brief Mode",
  canvas: "Canvas 2D",
  documents: "Documents",
};

export const ProjectPickerPage: FC<ProjectPickerPageProps> = ({ target }) => {
  const navigate = useNavigate();

  const projectsQuery = useQuery({
    queryFn: ({ signal }) => fetchProjects(signal),
    queryKey: ["projects", "picker", target],
  });

  const handleProjectClick = (project: ProjectRead) => {
    navigate(`/projects/${project.id}/${target}`);
  };

  if (projectsQuery.isPending) {
    return (
      <section
        className="panel data-state"
        data-testid="project-picker"
        aria-label="กำลังโหลดรายการโปรเจกต์"
      >
        <Loader2 aria-hidden="true" size={22} />
        <span>กำลังโหลดรายการโปรเจกต์...</span>
      </section>
    );
  }

  if (projectsQuery.isError) {
    return (
      <section
        className="panel data-state"
        data-testid="project-picker"
        aria-label="โหลดโปรเจกต์ไม่สำเร็จ"
      >
        <p className="eyebrow">{TARGET_LABELS[target]}</p>
        <strong>โหลดโปรเจกต์ไม่สำเร็จ</strong>
        <p>กรุณาลองใหม่อีกครั้ง หรือติดต่อผู้ดูแลระบบ</p>
      </section>
    );
  }

  const projects = projectsQuery.data?.items ?? [];

  if (projects.length === 0) {
    return (
      <section
        className="panel data-state"
        data-testid="project-picker"
        aria-label="ยังไม่มีโปรเจกต์"
      >
        <p className="eyebrow">{TARGET_LABELS[target]}</p>
        <strong>ยังไม่มีโปรเจกต์</strong>
        <p>สร้างโปรเจกต์ใหม่ก่อนเริ่มใช้งาน {TARGET_LABELS[target]}</p>
      </section>
    );
  }

  return (
    <section
      className="panel project-picker-panel"
      data-testid="project-picker"
      aria-label={`เลือกโปรเจกต์สำหรับ ${TARGET_LABELS[target]}`}
    >
      <div className="panel-heading">
        <p className="eyebrow">{TARGET_LABELS[target]}</p>
        <h2>เลือกโปรเจกต์</h2>
        <span className="panel-note">{projects.length} รายการ</span>
      </div>
      <div className="project-card-list">
        {projects.map((project) => (
          <button
            type="button"
            className="project-card"
            key={project.id}
            onClick={() => handleProjectClick(project)}
            data-testid={`project-picker-item-${project.id}`}
          >
            <FolderOpen aria-hidden="true" size={18} />
            <span>
              <strong>{project.name}</strong>
              <small>
                {project.code} / {project.status}
              </small>
            </span>
          </button>
        ))}
      </div>
    </section>
  );
};
