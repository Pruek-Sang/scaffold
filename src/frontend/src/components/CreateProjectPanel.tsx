import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Loader2, Plus } from "lucide-react";
import { type FC, useState } from "react";
import { useNavigate } from "react-router-dom";

import { createProject, type ProjectRead } from "../services/scaffoldApi";
import { useAuthStore } from "../stores/authStore";

interface CreateProjectPanelProps {
  /** After successful creation, navigate to this target route under `/projects/:id/`. */
  targetRoute?: string;
  onCreated?: (projectId: string) => void;
  /** Called when the user closes/cancels the form without creating. */
  onClose?: () => void;
}

/**
 * Shared create-project inline form.
 *
 * Uses the real `createProject()` service with the current user id as owner_id.
 * On success, invalidates the `["projects"]` query cache and navigates the user
 * to the project's target route (default: brief Mode).
 */
export const CreateProjectPanel: FC<CreateProjectPanelProps> = ({
  targetRoute = "brief",
  onCreated,
  onClose,
}) => {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const user = useAuthStore((state) => state.user);
  const ownerId = user?.id ?? "";

  const defaultCode = `PRJ-${String(Date.now()).slice(-8)}`;
  const [name, setName] = useState("");
  const [code, setCode] = useState(defaultCode);

  const createMutation = useMutation({
    mutationFn: () =>
      createProject({
        owner_id: ownerId,
        code: code.trim() || defaultCode,
        name: name.trim() || `Project ${code}`,
      }),
    onSuccess: async (project: ProjectRead) => {
      await queryClient.invalidateQueries({ queryKey: ["projects"] });
      // Also invalidate picker-scoped queries
      await queryClient.invalidateQueries({
        queryKey: ["projects", "picker"],
      });
      if (onCreated) onCreated(project.id);
      else navigate(`/projects/${project.id}/${targetRoute}`);
    },
  });

  const handleSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!name.trim()) return;
    createMutation.mutate();
  };

  const errorMessage =
    createMutation.error instanceof Error
      ? createMutation.error.message
      : createMutation.error
        ? "ไม่สามารถสร้างโปรเจกต์ได้"
        : null;

  return (
    <form
      className="create-project-form"
      data-testid="create-project-form"
      onSubmit={handleSubmit}
    >
      <div className="panel-heading">
        <span>สร้างโปรเจกต์ใหม่</span>
        {onClose ? (
          <button
            type="button"
            className="create-project-close"
            onClick={onClose}
            aria-label="ปิดฟอร์ม"
          >
            &times;
          </button>
        ) : null}
      </div>

      <label>
        ชื่อโปรเจกต์
        <input
          data-testid="project-name-input"
          type="text"
          required
          minLength={1}
          placeholder="เช่น บ้านลูกค้า A"
          value={name}
          onChange={(event) => setName(event.target.value)}
          autoFocus
        />
      </label>

      <label>
        รหัสโปรเจกต์
        <input
          data-testid="project-code-input"
          type="text"
          placeholder={defaultCode}
          value={code}
          onChange={(event) => setCode(event.target.value)}
        />
      </label>

      {errorMessage ? (
        <p className="auth-error" role="alert">
          {errorMessage}
        </p>
      ) : null}

      <button
        className={`primary-action${createMutation.isPending ? " pending" : ""}`}
        data-testid="create-project-submit"
        disabled={createMutation.isPending || !name.trim()}
        type="submit"
        aria-busy={createMutation.isPending}
        aria-disabled={createMutation.isPending || !name.trim()}
      >
        {createMutation.isPending ? (
          <>
            <Loader2 className="spin-icon" aria-hidden="true" size={17} />
            <span role="status">กำลังสร้าง...</span>
          </>
        ) : (
          <>
            <Plus aria-hidden="true" size={17} />
            สร้างโปรเจกต์
          </>
        )}
      </button>
    </form>
  );
};
