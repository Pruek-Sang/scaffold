import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, FolderOpen, Loader2, Plus } from "lucide-react";
import { type FC, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import {
  archiveProject,
  fetchProjects,
  type ProjectRead,
} from "../services/scaffoldApi";
import { CreateProjectPanel } from "./CreateProjectPanel";

interface ProjectPickerPageProps {
  target: "brief" | "canvas" | "documents";
  onChoose?: (projectId: string) => void;
  accountId?: string;
}

const TARGET_LABELS: Record<ProjectPickerPageProps["target"], string> = {
  brief: "Brief Mode",
  canvas: "Canvas 2D",
  documents: "Documents",
};

export const ProjectPickerPage: FC<ProjectPickerPageProps> = ({
  target,
  onChoose,
  accountId,
}) => {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [archiveError, setArchiveError] = useState<string | null>(null);

  const projectsQuery = useQuery({
    queryFn: ({ signal }) => fetchProjects(signal),
    queryKey: accountId
      ? ["projects", "picker", target, accountId]
      : ["projects", "picker", target],
  });

  const handleProjectClick = (project: ProjectRead) => {
    if (onChoose) return onChoose(project.id);
    navigate(`/projects/${project.id}/${target}`);
  };

  const archiveMutation = useMutation({
    mutationFn: archiveProject,
    onError: (error: Error) => {
      setArchiveError(error.message || "Archive failed");
    },
    onSuccess: async () => {
      setArchiveError(null);
      await queryClient.invalidateQueries({ queryKey: ["projects"] });
    },
  });

  const handleArchiveProject = (project: ProjectRead) => {
    const ok = window.confirm(
      `Archive project "${project.name}"? It will disappear from active project lists, but audit evidence is retained.`,
    );
    if (!ok) {
      return;
    }
    archiveMutation.mutate(project.id);
  };

  if (projectsQuery.isPending) {
    return (
      <section
        className="panel data-state"
        data-testid="project-picker"
        aria-label="กำลังโหลดรายการโปรเจกต์"
      >
        <Loader2 className="spin-icon" aria-hidden="true" size={22} />
        <span role="status">กำลังโหลดรายการโปรเจกต์...</span>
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
  const gallery = target === "brief" && !onChoose && (
    <Link
      className="secondary-action"
      to="/houses"
      state={{ fromWorkspace: true }}
    >
      เลือกภาพจากคลังแบบบ้าน
    </Link>
  );

  if (projects.length === 0 && !showCreateForm) {
    return (
      <section
        className="panel data-state"
        data-testid="project-picker"
        aria-label="ยังไม่มีโปรเจกต์"
      >
        <p className="eyebrow">{TARGET_LABELS[target]}</p>
        <strong>ยังไม่มีโปรเจกต์</strong>
        {gallery}
        <p>สร้างโปรเจกต์ใหม่ก่อนเริ่มใช้งาน {TARGET_LABELS[target]}</p>
        <button
          className="primary-action"
          type="button"
          data-testid="picker-create-button"
          onClick={() => setShowCreateForm(true)}
          style={{ marginTop: 12 }}
        >
          <Plus aria-hidden="true" size={17} />
          สร้างโปรเจกต์
        </button>
      </section>
    );
  }

  if (showCreateForm) {
    return (
      <section
        className="panel"
        data-testid="project-picker"
        aria-label="สร้างโปรเจกต์ใหม่"
      >
        <CreateProjectPanel
          targetRoute={target}
          onCreated={onChoose}
          onClose={() => setShowCreateForm(false)}
        />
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
        {gallery}
        <span className="panel-note">{projects.length} รายการ</span>
      </div>
      <button
        className="primary-action"
        type="button"
        data-testid="picker-create-button"
        onClick={() => setShowCreateForm(true)}
        style={{ marginBottom: 12 }}
      >
        <Plus aria-hidden="true" size={17} />
        สร้างโปรเจกต์ใหม่
      </button>
      {archiveError ? (
        <p className="field-error" role="alert">
          {archiveError}
        </p>
      ) : null}
      <div className="project-card-list">
        {projects.map((project) => (
          <article
            className="project-card project-card-with-actions"
            key={project.id}
            data-testid={`project-picker-item-${project.id}`}
          >
            <button
              type="button"
              className="project-card-main"
              onClick={() => handleProjectClick(project)}
            >
              <FolderOpen aria-hidden="true" size={18} />
              <span>
                <strong>{project.name}</strong>
                <small>
                  {project.code} / {project.status}
                </small>
              </span>
            </button>
            {!onChoose && (
              <button
                type="button"
                className="project-archive-button"
                data-testid={`project-archive-button-${project.id}`}
                aria-label={`Archive project ${project.name}`}
                disabled={archiveMutation.isPending}
                onClick={() => handleArchiveProject(project)}
              >
                <Archive aria-hidden="true" size={15} />
                <span>Archive</span>
              </button>
            )}
          </article>
        ))}
      </div>
    </section>
  );
};
