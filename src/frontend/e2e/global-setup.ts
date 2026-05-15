import { request } from "@playwright/test";

/**
 * Global setup for live E2E tests: pre-warm Cloud Run backends by hitting
 * the health endpoint until it responds.  This converts per-test cold-start
 * latency (10–30s) into a one-time warmup cost.
 *
 * Only runs when LIVE_API_URL is set (i.e., CD post-deploy-smoke).
 */
export default async function globalSetup(): Promise<void> {
  const apiUrl = process.env.LIVE_API_URL;
  if (!apiUrl) return;

  const healthUrl = `${apiUrl}/health`;
  const maxAttempts = 5;
  const timeoutMs = 30_000;

  const ctx = await request.newContext();

  for (let attempt = 1; attempt <= maxAttempts; attempt += 1) {
    try {
      const response = await ctx.get(healthUrl, { timeout: timeoutMs });
      if (response.ok()) {
        console.log(
          `[global-setup] Backend warm after ${attempt} attempt(s): ${healthUrl}`,
        );
        await ctx.dispose();
        return;
      }
      console.log(
        `[global-setup] Attempt ${attempt}/${maxAttempts}: status ${response.status()}`,
      );
    } catch (error) {
      console.log(
        `[global-setup] Attempt ${attempt}/${maxAttempts}: ${String(error)}`,
      );
    }

    // Wait 2s before retrying (except after the last attempt)
    if (attempt < maxAttempts) {
      await new Promise((resolve) => setTimeout(resolve, 2_000));
    }
  }

  await ctx.dispose();
  console.log(
    `[global-setup] WARNING: Backend did not respond after ${maxAttempts} attempts. Tests may be slow.`,
  );
}
