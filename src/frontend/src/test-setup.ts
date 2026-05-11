// Mock scrollIntoView which is not implemented in jsdom
Element.prototype.scrollIntoView = () => {};

// Extend expect with jest-dom matchers
import "@testing-library/jest-dom/vitest";
