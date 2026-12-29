import { expect, type Page, type Response } from "@playwright/test";

/** The page asks for a stored job. Wait for its file and read the metadata of exactly that file. */
export async function issuedExport(page: Page, answer: Response, code: string): Promise<unknown> {
  expect(answer.status()).toBe(202);
  const { batch_id: batchId } = await answer.json() as { batch_id: string };
  const { authorization } = await answer.request().allHeaders();
  const headers = { Authorization: authorization! };
  const target = new URL(answer.url());
  const list = `${target.origin}${target.pathname.slice(0, target.pathname.lastIndexOf("/"))}?batch_id=${batchId}`;
  let id = "";
  await expect.poll(async () => {
    const response = await page.request.get(list, { headers });
    expect(response.status()).toBe(200);
    const rows = await response.json() as Array<{ id: string; document_code: string }>;
    id = rows.find(row => row.document_code === code)?.id ?? "";
    return id;
  }, { message: `${code} must be issued by its own batch`, timeout: 280_000 }).not.toBe("");
  const metadata = await page.request.get(`${target.origin}/api/v1/exports/${id}/metadata`, { headers });
  expect(metadata.status()).toBe(200);
  return metadata.json();
}
