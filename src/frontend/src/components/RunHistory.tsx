import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { ArrowLeft, ArrowRight, GitCompare, History, X } from "lucide-react";

import {
  fetchRevisionPage,
  fetchRevisionPair,
  type Revision,
} from "../services/runHistory";
import { compareRevisions, type RevisionLine } from "./revisionComparison";
import { readableReference, revisionText as t } from "./revisionLabels";
import "./RunHistory.css";

const dateFormat = new Intl.DateTimeFormat("th-TH-u-ca-buddhist", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "Asia/Bangkok",
});
const money = new Intl.NumberFormat("th-TH", {
  style: "currency",
  currency: "THB",
});
const label = (run: Revision) => `V${run.version} · ${run.id.slice(0, 8)}`;

type Props = {
  projectId: string;
  projectName: string;
  page: "canvas" | "documents";
  openRun?: string;
};

export default function RunHistory(props: Props) {
  const [opened, setOpened] = useState(false);
  return (
    <div className="revision-trigger">
      <button
        type="button"
        aria-haspopup="dialog"
        onClick={() => setOpened(true)}
      >
        <History size={16} aria-hidden />
        {t.history}
      </button>
      {props.openRun && (
        <Link to={`/projects/${props.projectId}/${props.page}`}>
          {t.currentLink}
        </Link>
      )}
      {opened && <HistoryDialog {...props} dismiss={() => setOpened(false)} />}
    </div>
  );
}

function HistoryDialog({
  projectId,
  projectName,
  openRun,
  dismiss,
}: Props & { dismiss: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [page, setPage] = useState(0);
  const [base, setBase] = useState<Revision>();
  const [target, setTarget] = useState<Revision>();
  const [comparing, setComparing] = useState(false);
  const history = useQuery({
    queryKey: ["run-history", projectId, page],
    queryFn: ({ signal }) => fetchRevisionPage(projectId, signal, { page }),
    enabled: !comparing,
    gcTime: 0,
    retry: false,
  });
  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => element?.close();
  }, []);
  const root = `/projects/${projectId}`;
  return (
    <dialog
      className="revision-dialog"
      ref={dialog}
      onCancel={dismiss}
      aria-labelledby="history-title"
    >
      <header className="revision-bar">
        <div>
          <p className="eyebrow" title={projectName}>
            {readableReference(projectName)}
          </p>
          <h2 id="history-title">{t.heading}</h2>
        </div>
        <button type="button" onClick={dismiss} aria-label={t.close}>
          <X size={18} aria-hidden />
        </button>
      </header>
      {comparing && base && target ? (
        <Comparison
          projectId={projectId}
          base={base}
          target={target}
          back={() => setComparing(false)}
        />
      ) : (
        <>
          <p>{t.select}</p>
          <div className="revision-pair">
            <span>A · {base ? label(base) : t.base}</span>
            <ArrowRight size={14} aria-hidden />
            <span>B · {target ? label(target) : t.target}</span>
            <button
              type="button"
              disabled={!base || !target}
              onClick={() => setComparing(true)}
            >
              <GitCompare size={15} aria-hidden />
              {t.compare}
            </button>
          </div>
          <section className="revision-scroll" aria-label={t.choose}>
            {history.isPending ? (
              <p role="status">{t.loading}</p>
            ) : history.isError ? (
              <p role="alert">
                {t.error}{" "}
                <button type="button" onClick={() => void history.refetch()}>
                  {t.retry}
                </button>
              </p>
            ) : history.data.runs.length === 0 ? (
              <p role="status">{t.empty}</p>
            ) : (
              history.data.runs.map((run) => {
                const ready = run.status === "completed";
                const draft =
                  run.draft_status && run.draft_status !== "promoted";
                const selected = openRun ? run.id === openRun : run.is_current;
                const query = `?run_id=${encodeURIComponent(run.id)}`;
                return (
                  <article
                    key={run.id}
                    aria-current={selected ? "true" : undefined}
                    className="revision-row"
                  >
                    <div>
                      <strong>V{run.version}</strong> ·{" "}
                      {draft
                        ? `${t.draft} · ${run.draft_status}`
                        : run.is_current && ready
                          ? t.current
                          : ready
                            ? t.previous
                            : run.status}
                      <small>
                        <time dateTime={run.created_at}>
                          {dateFormat.format(new Date(run.created_at))} ICT
                        </time>{" "}
                        ·{" "}
                        <code title={run.id}>{readableReference(run.id)}</code>
                      </small>
                    </div>
                    {ready ? (
                      <>
                        <div className="revision-links">
                          <Link
                            onClick={dismiss}
                            to={root + "/canvas" + query}
                            aria-label={`${t.canvas} ${label(run)}`}
                          >
                            {t.canvas}
                          </Link>
                          <Link
                            onClick={dismiss}
                            to={root + "/documents" + query}
                            aria-label={`${t.documents} ${label(run)}`}
                          >
                            {t.documents}
                          </Link>
                        </div>
                        <div className="revision-choice">
                          <label>
                            <input
                              type="radio"
                              name="revision-a"
                              checked={base?.id === run.id}
                              onChange={() => setBase(run)}
                              aria-label={`${t.base} ${label(run)}`}
                            />
                            A
                          </label>
                          <label>
                            <input
                              type="radio"
                              name="revision-b"
                              checked={target?.id === run.id}
                              onChange={() => setTarget(run)}
                              aria-label={`${t.target} ${label(run)}`}
                            />
                            B
                          </label>
                        </div>
                      </>
                    ) : (
                      <small>
                        {t.notReady} · {run.status}
                      </small>
                    )}
                  </article>
                );
              })
            )}
          </section>
          <footer className="revision-bar">
            <button
              type="button"
              disabled={!page}
              onClick={() => setPage(page - 1)}
            >
              <ArrowLeft size={14} aria-hidden />
              {t.prev}
            </button>
            <span aria-live="polite">
              {t.page} {page + 1}
            </span>
            <button
              type="button"
              disabled={history.isError || !history.data?.has_more}
              onClick={() => setPage(page + 1)}
            >
              {t.next}
              <ArrowRight size={14} aria-hidden />
            </button>
          </footer>
        </>
      )}
    </dialog>
  );
}

function Values({ line }: { line?: RevisionLine }) {
  if (!line) return <>—</>;
  return (
    <>
      {readableReference(line.name)}{" "}
      {line.code && (
        <code title={line.code}>{readableReference(line.code)}</code>
      )}
      <small>
        {line.quantity ?? "—"} {line.unit} · {line.status}
      </small>
      {line.geometry && <small>{line.geometry}</small>}
      {line.rate != null && (
        <small>
          {t.rate} {money.format(line.rate)}
        </small>
      )}
      {line.amount != null && <strong>{money.format(line.amount)}</strong>}
      {(line.rate != null || line.amount != null) && (
        <small>{t.vat[line.vatBasis ?? ""] ?? t.vatUnknown}</small>
      )}
    </>
  );
}

function Comparison({
  projectId,
  base,
  target,
  back,
}: {
  projectId: string;
  base: Revision;
  target: Revision;
  back: () => void;
}) {
  const query = useQuery({
    queryKey: ["revision-comparison", projectId, base.id, target.id],
    queryFn: async ({ signal }) =>
      compareRevisions(
        ...(await fetchRevisionPair(projectId, base.id, target.id, signal)),
      ),
    retry: false,
    gcTime: 0,
    refetchOnWindowFocus: false,
  });
  const result = query.data;
  return (
    <>
      <div className="revision-pair">
        <button type="button" onClick={back}>
          <ArrowLeft size={14} aria-hidden />
          {t.back}
        </button>
        <span title={base.id}>A · {label(base)}</span>
        <ArrowRight size={14} aria-hidden />
        <span title={target.id}>B · {label(target)}</span>
      </div>
      <section className="revision-scroll" aria-label={t.changes}>
        {query.isPending ? (
          <p role="status">{t.comparing}</p>
        ) : query.isError || !result ? (
          <p role="alert">
            {t.cannotCompare}{" "}
            <button type="button" onClick={() => void query.refetch()}>
              {t.retry}
            </button>
          </p>
        ) : (
          <>
            <p>{t.scope}</p>
            {result.incomplete && <p role="alert">{t.incomplete}</p>}
            {!!result.unavailable.length && (
              <p role="alert">
                {t.missing} ·{" "}
                {result.unavailable.map((key) => t.sections[key]).join(", ")}{" "}
                <button type="button" onClick={() => void query.refetch()}>
                  {t.retry}
                </button>
              </p>
            )}
            {result.differences.length === 0 &&
              result.unavailable.length < 4 &&
              !result.incomplete && <p role="status">{t.none}</p>}
            {Object.entries(t.sections).map(([section, title]) => {
              const rows = result.differences.filter(
                (row) => row.section === section,
              );
              if (!rows.length) return null;
              return (
                <details key={section} open>
                  <summary>
                    {title} · {rows.length}
                  </summary>
                  <div
                    className="revision-table"
                    tabIndex={0}
                    role="region"
                    aria-label={title}
                  >
                    <table>
                      <thead>
                        <tr>
                          <th scope="col">{t.line}</th>
                          <th scope="col">A · {label(base)}</th>
                          <th scope="col">B · {label(target)}</th>
                          <th scope="col">{t.delta}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {rows.map(
                          ({ before, after, changes, amountChange }, i) => (
                            <tr key={i}>
                              <th scope="row">
                                {(before ?? after)?.discipline}
                                <code
                                  title={(before ?? after)?.ref || undefined}
                                >
                                  {readableReference(
                                    (before ?? after)?.ref || "—",
                                  )}
                                </code>
                              </th>
                              <td>
                                <Values line={before} />
                              </td>
                              <td>
                                <Values line={after} />
                              </td>
                              <td>
                                {changes.map((k) => t.types[k]).join(" · ")}
                                {amountChange != null ? (
                                  <strong>
                                    {amountChange > 0 ? "+" : ""}
                                    {money.format(amountChange)}
                                  </strong>
                                ) : (
                                  // Rooms carry no price to compare.
                                  section !== "plan" && <strong>—</strong>
                                )}
                              </td>
                            </tr>
                          ),
                        )}
                      </tbody>
                    </table>
                  </div>
                </details>
              );
            })}
          </>
        )}
      </section>
      <small>{t.priceNote}</small>
    </>
  );
}
