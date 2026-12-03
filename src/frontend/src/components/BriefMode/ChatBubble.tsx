import { Check, FileSearch, X } from "lucide-react";
import type { FC } from "react";

import { formatValue, labelForKey } from "./briefMappingAdapter";
import { PropertyBadge } from "./PropertyBadge";
import { ACCESS_QUESTION, BriefSiteAccessPlan } from "./BriefSiteAccessPlan";
import type {
  ChatMessage,
  CorrectionProposal,
  ExtractedProperty,
} from "./types";

function formatTimestamp(date: Date): string {
  const hours = date.getHours().toString().padStart(2, "0");
  const minutes = date.getMinutes().toString().padStart(2, "0");
  return `${hours}:${minutes}`;
}

interface ChatBubbleProps {
  message: ChatMessage;
  onPropertyClick?: (property: ExtractedProperty) => void;
  onConfirmCorrection?: (correction: CorrectionProposal) => void;
  onRejectCorrection?: (correction: CorrectionProposal) => void;
  onFollowUpClick?: (question: string) => void;
  onAnswerChoice?: (answer: string) => void;
  mutationsPending?: boolean;
}

export const ChatBubble: FC<ChatBubbleProps> = ({
  message,
  onPropertyClick,
  onConfirmCorrection,
  onRejectCorrection,
  onFollowUpClick,
  onAnswerChoice,
  mutationsPending,
}) => {
  const isUser = message.role === "user";

  return (
    <article
      className={isUser ? "brief-message user" : "brief-message assistant"}
      aria-label={isUser ? "User message" : "Assistant message"}
      data-testid={isUser ? "brief-user-message" : "brief-assistant-message"}
    >
      <div className="brief-avatar" aria-hidden="true">
        {isUser ? "You" : "SC"}
      </div>
      <div className="brief-message-body">
        <p>{message.content}</p>

        {message.properties && message.properties.length > 0 ? (
          <div
            className="brief-message-card"
            aria-label="Extracted BIM parameters"
          >
            <div className="brief-message-card-heading">
              <strong>Extracted BIM parameters</strong>
              <span>{message.properties.length} values</span>
            </div>
            <div className="brief-chip-list" role="list">
              {message.properties.slice(0, 10).map((property) => (
                <PropertyBadge
                  key={property.id}
                  property={property}
                  onClick={onPropertyClick}
                />
              ))}
            </div>
          </div>
        ) : null}

        {message.siteAccessPlan && onAnswerChoice ? (
          <BriefSiteAccessPlan
            plan={message.siteAccessPlan}
            choices={message.followUpChoices?.[ACCESS_QUESTION]}
            onAnswerChoice={onAnswerChoice}
            pending={mutationsPending}
          />
        ) : null}

        {message.followUpQuestions && message.followUpQuestions.length > 0 ? (
          <div className="brief-message-card warning">
            <div className="brief-message-card-heading">
              <strong>Questions to continue</strong>
              <span>{message.followUpQuestions.length}</span>
            </div>
            <ol className="brief-question-list">
              {message.followUpQuestions.map((question) => (
                <li key={question}>
                  {message.followUpChoices?.[question]?.length ? (
                    <div role="group" aria-label={question}>
                      <p>{question}</p>
                      {message.followUpChoices[question].map((answer) => (
                        <button
                          key={answer}
                          type="button"
                          disabled={mutationsPending || !onAnswerChoice}
                          onClick={() => onAnswerChoice?.(answer)}
                        >
                          {answer}
                        </button>
                      ))}
                    </div>
                  ) : (
                    <button
                      type="button"
                      onClick={() => onFollowUpClick?.(question)}
                    >
                      {question}
                    </button>
                  )}
                </li>
              ))}
            </ol>
          </div>
        ) : null}

        {message.citations && message.citations.length > 0 ? (
          <div className="brief-citation-list" aria-label="RAG citations">
            <FileSearch aria-hidden="true" size={14} />
            {message.citations.slice(0, 3).map((citation) => {
              const title = citation.title || citation.sourcePath;
              const pct =
                citation.score >= 0 && citation.score <= 1
                  ? ` (${Math.round(citation.score * 100)}%)`
                  : "";
              return (
                <span key={`${citation.chunkId}-${citation.sourcePath}`}>
                  {title}
                  {pct}
                </span>
              );
            })}
          </div>
        ) : null}

        {message.corrections && message.corrections.length > 0 ? (
          <div className="brief-correction-list">
            {message.corrections.map((correction) => (
              <div
                className="brief-correction-card"
                key={`${correction.field}-${correction.newValue}`}
              >
                <p>
                  เปลี่ยน <strong>{labelForKey(correction.field)}</strong> จาก{" "}
                  <span>
                    {formatValue(correction.field, correction.previousValue)}
                  </span>{" "}
                  เป็น{" "}
                  <strong>
                    {formatValue(correction.field, correction.newValue)}
                  </strong>
                  ?
                </p>
                <div>
                  <button
                    type="button"
                    data-testid="correction-confirm"
                    disabled={correction.handled || mutationsPending}
                    onClick={() => onConfirmCorrection?.(correction)}
                  >
                    <Check aria-hidden="true" size={13} />
                    Confirm
                  </button>
                  <button
                    type="button"
                    data-testid="correction-reject"
                    disabled={correction.handled || mutationsPending}
                    onClick={() => onRejectCorrection?.(correction)}
                  >
                    <X aria-hidden="true" size={13} />
                    Keep old
                  </button>
                </div>
              </div>
            ))}
          </div>
        ) : null}

        {message.specGenerated && message.specId ? (
          <div className="brief-spec-pill" data-spec-id={message.specId}>
            สร้างร่างสเปก BIM สำเร็จ (LOD 200 Draft)
          </div>
        ) : null}

        <time dateTime={message.timestamp.toISOString()}>
          {formatTimestamp(message.timestamp)}
        </time>
      </div>
    </article>
  );
};
