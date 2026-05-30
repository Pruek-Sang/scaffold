// Mock scrollIntoView which is not implemented in jsdom
Element.prototype.scrollIntoView = () => {};

// Extend expect with jest-dom matchers
import "@testing-library/jest-dom/vitest";

import { afterEach } from "vitest";

// jsdom shares localStorage/sessionStorage across tests in the same file.
// Clear them between tests so persisted state (e.g. the Brief conversation
// snapshot — Bug #0) from one test never leaks into the next.
afterEach(() => {
  try {
    window.localStorage.clear();
    window.sessionStorage.clear();
  } catch {
    // storage may be unavailable in some environments — ignore
  }
});
