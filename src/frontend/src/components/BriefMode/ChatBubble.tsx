import { Check, X } from "lucide-react";
import type { FC } from "react";

import { PropertyBadge } from "./PropertyBadge";
import type {
  ChatMessage,
  CorrectionProposal,
  ExtractedProperty,
} from "./types";

function cn(...classes: (string | false | null | undefined)[]): string {
  return classes.filter(Boolean).join(" ");
}

function formatTimestamp(date: Date): string {
  const h = date.getHours().toString().padStart(2, "0");
  const m = date.getMinutes().toString().padStart(2, "0");
  return `${h}:${m}`;
}

interface ChatBubbleProps {
  message: ChatMessage;
  onPropertyClick?: (property: ExtractedProperty) => void;
  onConfirmCorrection?: (correction: CorrectionProposal) => void;
  onRejectCorrection?: (correction: CorrectionProposal) => void;
  onFollowUpClick?: (question: string) => void;
  mutationsPending?: boolean;
}

export const ChatBubble: FC<ChatBubbleProps> = ({
  message,
  onPropertyClick,
  onConfirmCorrection,
  onRejectCorrection,
  onFollowUpClick,
  mutationsPending,
}) => {
  const isUser = message.role === "user";

  return (
    <article
      className={cn(
        "flex w-full gap-2",
        isUser ? "justify-end" : "justify-start",
      )}
      aria-label={
        isUser ? "ข้อความของคุณ" : "ข้อความจากระบบ"
      }
    >
      <div
        className={cn(
          "max-w-[85%] min-w-0 rounded-xl px-4 py-2.5 shadow-sm",
          isUser
            ? "bg-emerald-600/85 text-white"
            : "bg-slate-800/70 text-gray-100",
        )}
      >
        {/* Content text */}
        <p className="whitespace-pre-wrap break-words text-sm leading-relaxed">
          {message.content}
        </p>

        {/* Property badges row */}
        {message.properties && message.properties.length > 0 ? (
          <div
            className="mt-2 flex flex-wrap gap-1.5"
            role="list"
            aria-label="ค่าพารามิเตอร์ที่สกัดได้"
          >
            {message.properties.map((prop) => (
              <PropertyBadge
                key={prop.id}
                property={prop}
                onClick={onPropertyClick}
              />
            ))}
          </div>
        ) : null}

        {/* Follow-up questions */}
        {message.followUpQuestions && message.followUpQuestions.length > 0 ? (
          <div className="mt-2.5 border-t border-slate-600/50 pt-2">
            <p className="mb-1 text-[11px] font-semibold text-slate-400">
              คำถามเพิ่มเติม
            </p>
            <ol className="list-inside list-decimal space-y-1">
              {message.followUpQuestions.map((question, index) => (
                <li key={index}>
                  <button
                    type="button"
                    onClick={() => onFollowUpClick?.(question)}
                    className="text-left text-xs text-emerald-400 hover:text-emerald-300 hover:underline focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-emerald-500"
                  >
                    {question}
                  </button>
                </li>
              ))}
            </ol>
          </div>
        ) : null}

        {/* Correction proposals */}
        {message.corrections && message.corrections.length > 0 ? (
          <div className="mt-2.5 border-t border-slate-600/50 pt-2">
            {message.corrections.map((correction, index) => (
              <div
                key={index}
                className="mb-2 rounded-lg border border-amber-500/30 bg-amber-500/10 p-2"
              >
                <p className="text-xs text-amber-300">
                  ตรวจพบการแก้ไข:{" "}
                  <strong>{correction.field}</strong> จาก{" "}
                  <span className="line-through opacity-60">
                    {correction.previousValue}
                  </span>{" "}
                  → <strong>{correction.newValue}</strong>
                </p>
                <p className="mb-1.5 text-[11px] text-amber-400/70">
                  ยืนยันไหมคะ?
                </p>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => onConfirmCorrection?.(correction)}
                    disabled={correction.handled || mutationsPending}
                    className="inline-flex items-center gap-1 rounded-md bg-emerald-600/60 px-2.5 py-1 text-[11px] font-medium text-white hover:bg-emerald-600 focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-emerald-500 disabled:cursor-not-allowed disabled:opacity-40"
                    aria-label={`ยืนยันการแก้ไข ${correction.field}`}
                  >
                    <Check aria-hidden="true" className="h-3 w-3" />
                    ใช่
                  </button>
                  <button
                    type="button"
                    onClick={() => onRejectCorrection?.(correction)}
                    disabled={correction.handled || mutationsPending}
                    className="inline-flex items-center gap-1 rounded-md bg-slate-600/50 px-2.5 py-1 text-[11px] font-medium text-slate-300 hover:bg-slate-600 focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-slate-500 disabled:cursor-not-allowed disabled:opacity-40"
                    aria-label={`ปฏิเสธการแก้ไข ${correction.field}`}
                  >
                    <X aria-hidden="true" className="h-3 w-3" />
                    ไม่
                  </button>
                </div>
              </div>
            ))}
          </div>
        ) : null}

        {/* Spec generated notification */}
        {message.specGenerated && message.specId ? (
          <div className="mt-2.5 border-t border-slate-600/50 pt-2">
            <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/30 bg-emerald-500/15 px-2.5 py-0.5 text-[11px] font-medium text-emerald-300">
              <Check aria-hidden="true" className="h-3 w-3" />
              LOD 100 Draft · {message.specId}
            </span>
          </div>
        ) : null}

        {/* Timestamp */}
        <p
          className={cn(
            "mt-1 text-right text-[10px]",
            isUser ? "text-emerald-200/60" : "text-slate-500",
          )}
        >
          {formatTimestamp(message.timestamp)}
        </p>
      </div>
    </article>
  );
};
