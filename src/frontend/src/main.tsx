import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter } from "react-router-dom";

import App from "./App";
import {
  configureAuthTokenProvider,
  configureAuthTokenRenewal,
} from "./services/scaffoldApi";
import "./styles.css";
import { storeRenewedToken, useAuthStore } from "./stores/authStore";

const rootElement = document.getElementById("root");

if (!rootElement) {
  throw new Error("Root element #root was not found.");
}

configureAuthTokenProvider(() => useAuthStore.getState().accessToken);
configureAuthTokenRenewal((expired, renewed) =>
  storeRenewedToken(expired, renewed),
);

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      refetchOnWindowFocus: false,
      retry: false,
      staleTime: 20_000,
    },
  },
});

createRoot(rootElement).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
