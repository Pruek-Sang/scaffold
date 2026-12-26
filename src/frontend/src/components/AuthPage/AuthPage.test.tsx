import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import * as api from "../../services/scaffoldApi";
import { useAuthStore } from "../../stores/authStore";
import { AuthPage } from "./AuthPage";

// Every case here runs without the drawing: signing in must not depend on it.
vi.mock("./HouseShowcase", () => {
  throw new Error("the drawing failed to load");
});

const TOTP_TOGGLE = "ใช้รหัสยืนยันสองขั้นตอน (TOTP)";
const TOTP_FIELD = "รหัสยืนยัน 6 หลัก";
const session = {
  access_token: "fresh",
  expires_in: 900,
  token_type: "bearer",
} as const;

function Landing() {
  const { pathname, search, hash } = useLocation();
  return <output>{pathname + search + hash}</output>;
}

function open(path: "/login" | "/register", returnTo?: string) {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter
        initialEntries={[
          { pathname: path, state: returnTo ? { returnTo } : null },
        ]}
      >
        <Routes>
          <Route path="/login" element={<AuthPage mode="login" />} />
          <Route path="/register" element={<AuthPage mode="register" />} />
          <Route path="*" element={<Landing />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

function type(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

function signIn() {
  type("อีเมล", "user@example.test");
  type("รหัสผ่าน", "synthetic-pass");
  fireEvent.click(screen.getByRole("button", { name: "เข้าสู่ระบบ" }));
}

beforeEach(() => {
  vi.spyOn(console, "error").mockImplementation(() => undefined);
});

afterEach(() => {
  cleanup();
  useAuthStore.getState().clearAuth();
  vi.restoreAllMocks();
});

it("opens the code field when the account needs one and sends the code", async () => {
  const login = vi
    .spyOn(api, "loginUser")
    .mockRejectedValueOnce(
      new api.ApiError("ต้องใช้รหัสยืนยัน", 401, "E401005"),
    )
    .mockResolvedValueOnce(session);
  open("/login", "/projects/p1/canvas?run_id=r2#level");
  expect(screen.queryByLabelText(TOTP_FIELD)).toBeNull();
  signIn();
  expect(await screen.findByLabelText(TOTP_FIELD)).toBeVisible();
  expect(screen.getByRole("alert")).toHaveTextContent("ต้องใช้รหัสยืนยัน");
  type(TOTP_FIELD, "123456");
  fireEvent.click(screen.getByRole("button", { name: "เข้าสู่ระบบ" }));
  await waitFor(() =>
    expect(screen.getByRole("status")).toHaveTextContent(
      "/projects/p1/canvas?run_id=r2#level",
    ),
  );
  expect(login.mock.calls.map(([payload]) => payload.totp_code)).toEqual([
    undefined,
    "123456",
  ]);
  expect(useAuthStore.getState().accessToken).toBe("fresh");
});

it("does not send a code that was typed and then hidden", async () => {
  const login = vi.spyOn(api, "loginUser").mockResolvedValue(session);
  open("/login");
  const toggle = screen.getByRole("button", { name: TOTP_TOGGLE });
  fireEvent.click(toggle);
  type(TOTP_FIELD, "12");
  fireEvent.click(toggle);
  expect(screen.queryByLabelText(TOTP_FIELD)).toBeNull();
  signIn();
  await waitFor(() =>
    expect(screen.getByRole("status")).toHaveTextContent("/"),
  );
  expect(login).toHaveBeenCalledExactlyOnceWith({
    email: "user@example.test",
    password: "synthetic-pass",
    totp_code: undefined,
  });
});

it("keeps the reader's destination and drops the old error on the way to register", async () => {
  vi.spyOn(api, "loginUser")
    .mockRejectedValueOnce(
      new api.ApiError("อีเมลหรือรหัสผ่านไม่ถูกต้อง", 401, "E401001"),
    )
    .mockResolvedValueOnce(session);
  const register = vi
    .spyOn(api, "registerUser")
    .mockResolvedValue({} as Awaited<ReturnType<typeof api.registerUser>>);
  open("/login", "/catalog");
  signIn();
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "อีเมลหรือรหัสผ่านไม่ถูกต้อง",
  );
  expect(screen.queryByLabelText(TOTP_FIELD)).toBeNull();
  fireEvent.click(screen.getByRole("link", { name: "สร้างบัญชี" }));
  expect(
    await screen.findByRole("heading", { name: "สร้างบัญชี" }),
  ).toBeVisible();
  expect(screen.queryByRole("alert")).toBeNull();
  type("ชื่อที่แสดง", "Somchai");
  type("อีเมล", "user@example.test");
  type("รหัสผ่าน", "synthetic-pass");
  fireEvent.click(
    screen.getByRole("button", { name: "สร้างบัญชีและเข้าใช้งาน" }),
  );
  await waitFor(() =>
    expect(screen.getByRole("status")).toHaveTextContent("/catalog"),
  );
  expect(register).toHaveBeenCalledExactlyOnceWith({
    display_name: "Somchai",
    email: "user@example.test",
    password: "synthetic-pass",
  });
});
