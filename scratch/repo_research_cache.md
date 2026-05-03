# Repo Research Cache — Raw Notes

## 1. claude-mem (thedotmack/claude-mem)
- **Stars:** 70.1k | **Forks:** 6k | **Type:** TypeScript
- **What:** Persistent memory compression plugin for Claude Code. Automatically captures sessions, compresses with AI, injects context into future sessions.
- **Key features:** 5 lifecycle hooks, SQLite + Chroma vector DB, MCP search tools (3-layer pattern), Web viewer UI at localhost:37777, progressive disclosure, privacy controls
- **Architecture:** Bun worker service, Node.js 18+, SQLite FTS5, Chroma vector DB
- **Install:** `npx claude-mem install` or `/plugin marketplace add thedotmack/claude-mem`

## 2. repomix (yamadashy/repomix)
- **Stars:** 24.1k | **Forks:** 1.2k | **Type:** TypeScript
- **What:** Packs entire repository into a single AI-friendly file (XML/Markdown/JSON/Plain). For feeding codebases to LLMs like Claude, ChatGPT, DeepSeek, etc.
- **Key features:** Token counting, git-aware, security scanning (Secretlint), code compression via Tree-sitter, remote repo support, MCP server, browser extension
- **Install:** `npx repomix` or `npm install -g repomix`
- **Use case:** Essential for RAG pipeline — pack codebase for AI analysis

## 3. everything-claude-code (affaan-m/everything-claude-code)
- **Stars:** 171k | **Forks:** 26.5k | **Type:** Multi-language (TS, Python, Go, Shell, Java, Perl, Markdown)
- **What:** Complete performance optimization system for AI agent harnesses. Skills, instincts, memory optimization, security scanning. Works across Claude Code, Codex, Cursor, OpenCode, Gemini.
- **Key features:** 48 agents, 182 skills, 68 legacy command shims, AgentShield security, ECC dashboard GUI, multi-language rules, PM2 orchestration
- **Install:** `/plugin marketplace add affaan-m/everything-claude-code` then `/plugin install everything-claude-code@everything-claude-code`
- **Scale:** Huge repo, anthropic hackathon winner, 10+ months of daily use

## 4. andrej-karpathy-skills (forrestchang/andrej-karpathy-skills)
- **Stars:** 102k | **Forks:** 10k | **Type:** Markdown only
- **What:** Single CLAUDE.md file implementing 4 principles from Karpathy's observations on LLM coding pitfalls: Think Before Coding, Simplicity First, Surgical Changes, Goal-Driven Execution.
- **Key features:** Extremely lightweight (single file), plugin + manual install, Cursor support
- **Install:** `/plugin marketplace add forrestchang/andrej-karpathy-skills` then `/plugin install andrej-karpathy-skills@karpathy-skills`
- **Philosophy:** "Don't tell it what to do, give it success criteria and watch it go"

## 5. superpowers (obra/superpowers)
- **Stars:** 174k | **Forks:** 15.4k | **Type:** Shell, JavaScript, HTML, Python, TypeScript
- **What:** Complete software development methodology for coding agents. Skills framework + workflow. Brainstorm → Plan → Subagent-driven development → Review → Finish.
- **Key features:** 7-step workflow (brainstorming, git-worktrees, writing-plans, subagent-driven-dev, TDD, code-review, finishing-branch), composable skills, works across all major coding agents
- **Install:** `/plugin install superpowers@claude-plugins-official`
- **Philosophy:** TDD-first, systematic over ad-hoc, complexity reduction, evidence over claims

## 6. awesome-claude-code-subagents (VoltAgent/awesome-claude-code-subagents)
- **Stars:** 18.8k | **Forks:** 2.2k | **Type:** Markdown
- **What:** Curated collection of 131+ specialized Claude Code subagents across 10 categories: core dev, language specialists, infrastructure, QA/security, data/AI, dev experience, specialized domains, business/product, meta/orchestration, research/analysis.
- **Key features:** Plugin-based install per category, interactive installer, independent context windows per agent, granular tool permissions
- **Install:** `/plugin marketplace add VoltAgent/awesome-claude-code-subagents` then install per-category plugins

## 7. anthropics/skills
- **Stars:** 127k | **Forks:** 14.8k | **Type:** Python, HTML, Shell, JavaScript
- **What:** Official Anthropic Agent Skills repository. Contains reference skills for Claude (creative, tech, enterprise, document), the Agent Skills spec, and templates.
- **Key features:** Official source, spec at agentskills.io, docx/pdf/pptx/xlsx creation skills, Apache 2.0 open source
- **Install:** `/plugin marketplace add anthropics/skills`

## 8. awesome-design-md (voltagent/awesome-design-md)
- **Stars:** 68.6k | **Forks:** 8.4k | **Type:** Markdown
- **What:** Collection of DESIGN.md files inspired by popular brand design systems (Claude, Vercel, Stripe, Apple, etc.). Drop into project + tell AI agent to use it = pixel-perfect UI.
- **Key features:** 69+ DESIGN.md files following Google Stitch format, each with preview.html, structured sections (theme, colors, typography, components, layout)
- **How to use:** Copy DESIGN.md into project, tell agent "build me a page that looks like this"

## 9. Prompt-Engineering-Guide (dair-ai/Prompt-Engineering-Guide)
- **Stars:** 74k | **Forks:** 8k | **Type:** MDX, Jupyter Notebook
- **What:** Comprehensive guide for prompt engineering — techniques (zero-shot, few-shot, CoT, RAG, ReAct, ToT), applications, models, risks, papers, tools, notebooks.
- **Key features:** Web version at promptingguide.ai, 13 languages, lecture video, Jupyter notebooks, DAIR.AI Academy courses
- **Not direct agent tooling:** Educational resource for understanding how to prompt LLMs effectively
