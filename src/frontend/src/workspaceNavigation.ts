type AppPage =
  | "command"
  | "brief"
  | "canvas"
  | "workflow"
  | "handoff"
  | "schedule"
  | "engineerReview"
  | "validation"
  | "documents"
  | "audit";

export type ShellPage = AppPage | "dashboard" | "catalog" | "project";
export type ThemeMode = "night" | "day";
export function getInitialTheme(): ThemeMode {
  if (typeof window === "undefined") {
    return "night";
  }

  return new URLSearchParams(window.location.search).get("theme") === "day"
    ? "day"
    : "night";
}

export function getActivePage(pathname: string): ShellPage {
  if (pathname === "/" || pathname === "") {
    return "dashboard";
  }
  if (pathname.startsWith("/catalog")) {
    return "catalog";
  }
  if (pathname.startsWith("/projects/")) {
    if (pathname.endsWith("/brief")) {
      return "brief";
    }
    if (pathname.endsWith("/canvas")) {
      return "canvas";
    }
    if (pathname.endsWith("/documents")) {
      return "documents";
    }
    if (pathname.endsWith("/schedule")) {
      return "schedule";
    }
    if (pathname.endsWith("/engineer/review")) {
      return "engineerReview";
    }
    return "project";
  }
  if (pathname.startsWith("/brief")) {
    return "brief";
  }
  if (pathname.startsWith("/canvas") || pathname.startsWith("/architecture")) {
    return "canvas";
  }
  if (pathname.startsWith("/handoff")) {
    return "handoff";
  }
  if (pathname.startsWith("/validation")) {
    return "validation";
  }
  if (pathname.startsWith("/documents")) {
    return "documents";
  }
  if (pathname.startsWith("/audit")) {
    return "audit";
  }
  if (pathname.startsWith("/workflow")) {
    return "workflow";
  }
  return "command";
}
