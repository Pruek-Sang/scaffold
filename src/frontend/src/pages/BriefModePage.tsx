import {
  ArrowRight,
  Check,
  Moon,
  Send,
  ShieldCheck,
  SlidersHorizontal,
  Sun,
} from "lucide-react";
import { useState } from "react";

import {
  answerStats,
  autoCreatedItems,
  briefMessages,
  floorPlans,
  footerStats,
  limitedQuestions,
  shellNavItems,
} from "./briefModeContent";
import type {
  BriefAnswerStat,
  BriefChatMessage,
  BriefFooterStat,
  FloorPlan,
  FloorRoom,
  ShellNavItem,
} from "./briefModeTypes";

type BriefTheme = "night" | "day";

const themeOptions: Array<{
  id: BriefTheme;
  label: string;
  description: string;
}> = [
  {
    id: "night",
    label: "Night CAD",
    description: "Deep navy focus mode",
  },
  {
    id: "day",
    label: "Day Review",
    description: "High-contrast light review mode",
  },
];

function getInitialTheme(): BriefTheme {
  if (typeof window === "undefined") {
    return "night";
  }

  return new URLSearchParams(window.location.search).get("theme") === "day"
    ? "day"
    : "night";
}

export function BriefModePage() {
  const [theme, setTheme] = useState<BriefTheme>(getInitialTheme);

  const handleThemeChange = (nextTheme: BriefTheme) => {
    setTheme(nextTheme);

    const url = new URL(window.location.href);
    if (nextTheme === "night") {
      url.searchParams.delete("theme");
    } else {
      url.searchParams.set("theme", nextTheme);
    }
    window.history.replaceState(null, "", url);
  };

  return (
    <div className="app-shell" data-page="brief-mode" data-theme={theme}>
      <TopBar theme={theme} onThemeChange={handleThemeChange} />
      <div className="workspace">
        <Sidebar items={shellNavItems} />
        <main className="brief-page" aria-labelledby="brief-page-title">
          <section className="brief-chat-panel" aria-label="Brief conversation">
            <div className="brief-section-header">
              <div>
                <p className="eyebrow">Brief Mode</p>
                <h1 id="brief-page-title">สร้าง Initial Model จาก brief</h1>
              </div>
              <span className="compact-badge">3/5 questions</span>
            </div>
            <ChatThread messages={briefMessages} />
            <ChatInput />
          </section>

          <PreviewPanel />
        </main>
      </div>
    </div>
  );
}

function TopBar({
  theme,
  onThemeChange,
}: {
  theme: BriefTheme;
  onThemeChange: (theme: BriefTheme) => void;
}) {
  return (
    <header className="topbar">
      <div className="brand-lockup" aria-label="SCAFFOLD">
        <div className="brand-mark">S</div>
        <span className="brand-name">SCAFFOLD</span>
        <span className="topbar-tab" aria-current="page">
          Brief mode
        </span>
      </div>
      <div className="project-meta">
        <div className="theme-switcher" aria-label="Theme mode">
          {themeOptions.map((option) => {
            const Icon = option.id === "night" ? Moon : Sun;

            return (
              <button
                key={option.id}
                type="button"
                className={
                  theme === option.id ? "theme-option active" : "theme-option"
                }
                aria-pressed={theme === option.id}
                aria-label={`${option.label}: ${option.description}`}
                onClick={() => onThemeChange(option.id)}
              >
                <Icon aria-hidden="true" size={13} />
                <span>{option.label}</span>
              </button>
            );
          })}
        </div>
        <span className="save-state">
          <Check aria-hidden="true" size={14} />
          autosaved
        </span>
        <span>New project · untitled</span>
      </div>
    </header>
  );
}

function Sidebar({ items }: { items: ShellNavItem[] }) {
  return (
    <nav className="sidebar" aria-label="Project navigation">
      {items.map((item) => (
        <button
          key={item.label}
          type="button"
          className={item.active ? "nav-item active" : "nav-item"}
          aria-label={item.label}
          aria-current={item.active ? "page" : undefined}
          title={item.label}
        >
          {item.shortLabel}
        </button>
      ))}
    </nav>
  );
}

function ChatThread({ messages }: { messages: BriefChatMessage[] }) {
  return (
    <div className="chat-thread" role="log" aria-live="polite">
      {messages.map((message) => (
        <ChatMessage key={message.id} message={message} />
      ))}
    </div>
  );
}

function ChatMessage({ message }: { message: BriefChatMessage }) {
  const isUser = message.author === "user";

  return (
    <article
      className={isUser ? "message user-message" : "message bot-message"}
    >
      <div className={isUser ? "avatar user-avatar" : "avatar bot-avatar"}>
        {message.avatar}
      </div>
      <div className="message-body">
        <p>{message.text}</p>
        {message.includesAutoModel ? <AutoCreatedModelCard /> : null}
        {message.includesStats ? <AnswerStatsCard stats={answerStats} /> : null}
      </div>
    </article>
  );
}

function AutoCreatedModelCard() {
  return (
    <div className="message-card-stack">
      <section className="message-card" aria-labelledby="auto-created-title">
        <h2 id="auto-created-title">สิ่งที่ถูกสร้างอัตโนมัติ</h2>
        <ul>
          {autoCreatedItems.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      </section>

      <section
        className="message-card warning-card"
        aria-labelledby="limited-questions-title"
      >
        <h2 id="limited-questions-title">ขอข้อมูลเพิ่ม 3 จุดเท่านั้น</h2>
        <ol>
          {limitedQuestions.map((question) => (
            <li key={question}>{question}</li>
          ))}
        </ol>
        <p className="card-note">
          ที่เหลือ Omnia เดาให้แล้ว — แก้ที่หลังบน Canvas ได้เจ้าค่ะ
        </p>
      </section>
    </div>
  );
}

function AnswerStatsCard({ stats }: { stats: BriefAnswerStat[] }) {
  return (
    <div className="answer-block">
      <div className="lod-shift">
        <span>LOD</span>
        <strong>100 → 200</strong>
      </div>
      <div className="stats-grid" aria-label="Updated model statistics">
        {stats.map((stat) => (
          <div className="stat-cell" key={stat.label}>
            <span>{stat.label}</span>
            <strong>
              {stat.unit === "✓" ? (
                <>
                  <Check aria-hidden="true" size={15} />
                  {stat.value}
                </>
              ) : (
                <>
                  {stat.value}
                  <small>{stat.unit}</small>
                </>
              )}
            </strong>
          </div>
        ))}
      </div>
      <div className="action-row" aria-label="Brief actions">
        <button className="primary-action" type="button">
          เปิด Canvas
          <ArrowRight aria-hidden="true" size={15} />
        </button>
        <button className="secondary-action" type="button">
          <SlidersHorizontal aria-hidden="true" size={15} />
          ปรับห้อง
        </button>
        <button className="secondary-action" type="button">
          <ShieldCheck aria-hidden="true" size={15} />
          ส่งวิศวกร
        </button>
      </div>
    </div>
  );
}

function ChatInput() {
  return (
    <form className="chat-input" aria-label="Adjust generated model">
      <label className="sr-only" htmlFor="brief-input">
        พิมพ์เพื่อปรับ Model หรือถาม Omnia
      </label>
      <input
        id="brief-input"
        type="text"
        placeholder="พิมพ์เพื่อปรับ Model หรือถาม Omnia..."
      />
      <button type="submit" aria-label="ส่งข้อความ">
        <Send aria-hidden="true" size={17} />
      </button>
    </form>
  );
}

function PreviewPanel() {
  return (
    <aside className="preview-panel" aria-labelledby="preview-title">
      <div className="preview-heading">
        <div>
          <p className="eyebrow">LIVE PREVIEW</p>
          <h2 id="preview-title">LOD 200 snapshot</h2>
        </div>
        <span className="live-status">updated now</span>
      </div>

      <div className="floor-stack">
        {floorPlans.map((floorPlan) => (
          <MiniFloorPlan key={floorPlan.id} floorPlan={floorPlan} />
        ))}
      </div>

      <PreviewStatsFooter stats={footerStats} />
    </aside>
  );
}

function MiniFloorPlan({ floorPlan }: { floorPlan: FloorPlan }) {
  return (
    <section
      className="floor-plan-card"
      aria-labelledby={`${floorPlan.id}-title`}
    >
      <div className="floor-plan-title" id={`${floorPlan.id}-title`}>
        {floorPlan.title}
      </div>
      <div
        className="mini-plan"
        role="img"
        aria-label={`${floorPlan.title} plan`}
      >
        <div className="plan-grid" aria-hidden="true" />
        {floorPlan.rooms.map((room) => (
          <PlanRoom key={room.id} room={room} />
        ))}
        <div className="stair-core" aria-hidden="true">
          ST
        </div>
      </div>
    </section>
  );
}

function PlanRoom({ room }: { room: FloorRoom }) {
  const style = {
    left: `${room.x}%`,
    top: `${room.y}%`,
    width: `${room.width}%`,
    height: `${room.height}%`,
  };

  return (
    <div className={`plan-room ${room.tone}`} style={style}>
      <span>{room.label}</span>
      {room.meta ? <strong>{room.meta}</strong> : null}
    </div>
  );
}

function PreviewStatsFooter({ stats }: { stats: BriefFooterStat[] }) {
  return (
    <dl className="preview-stats-footer" aria-label="Model summary">
      {stats.map((stat) => (
        <div
          className={stat.emphasis ? "footer-stat lod" : "footer-stat"}
          key={stat.label}
        >
          <dt>{stat.label}</dt>
          <dd>{stat.value}</dd>
        </div>
      ))}
    </dl>
  );
}
