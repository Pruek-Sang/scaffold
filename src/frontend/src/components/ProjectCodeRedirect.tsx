import { useQuery } from "@tanstack/react-query";
import { Navigate, useLocation, useParams } from "react-router-dom";

import { fetchProjectByCode } from "../services/scaffoldApi";

/**
 * UX #5 (Option A): friendly entry route `/p/:projectCode`.
 *
 * Resolves a human-readable project code (e.g. PRJ-001) to its UUID and
 * redirects to the canonical canvas route. Falls back to the dashboard when no
 * project matches. Internal routing stays UUID-based — this is purely an
 * additive, shareable entry point.
 */
export default function ProjectCodeRedirect() {
  const { search, hash } = useLocation();
  const { projectCode } = useParams<{ projectCode: string }>();

  const query = useQuery({
    enabled: Boolean(projectCode),
    queryKey: ["project-by-code", projectCode],
    queryFn: ({ signal }) =>
      projectCode ? fetchProjectByCode(projectCode, signal) : null,
  });

  if (!projectCode) {
    return <Navigate to="/" replace />;
  }
  if (query.isPending) {
    return (
      <section className="canvas-empty-state" aria-label="Resolving project">
        <div className="brand-mark">SC</div>
        <p className="eyebrow">Project</p>
        <h2>กำลังเปิดโปรเจกต์ {projectCode}…</h2>
      </section>
    );
  }
  if (query.data) {
    return (
      <Navigate
        to={{ pathname: `/projects/${query.data.id}/canvas`, search, hash }}
        replace
      />
    );
  }
  return <Navigate to="/" replace />;
}
