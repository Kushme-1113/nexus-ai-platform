import { expect, test } from "@playwright/test";

test("NexusAI login, streaming RAG chat, human approval modal, knowledge base & eval", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 820 });
  await page.goto("/");

  await expect(page.getByRole("heading", { name: "NexusAI" })).toBeVisible();
  await page.screenshot({ path: "../docs/screenshots/01-login.png", fullPage: true });

  // Quick demo login as Workspace Admin
  await page.getByRole("button", { name: /Admin Demo/i }).click();
  await expect(page.getByRole("heading", { name: "NexusAI Platform" })).toBeVisible();

  // Ask a grounded RAG question via chat form
  await page.getByLabel("Ask NexusAI").fill("What is the JWT signing key rotation policy and access token TTL?");
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await expect(page.getByText(/120 minutes/i).first()).toBeVisible({ timeout: 15000 });
  await expect(page.getByText(/Verified Citations/i).first()).toBeVisible();
  await page.screenshot({ path: "../docs/screenshots/02-rag-chat-citations.png", fullPage: true });

  // Trigger Human Approval dialog via n8n escalation prompt
  await page.getByLabel("Ask NexusAI").fill("Summarize SEV1 acknowledgement SLA and trigger n8n workflow escalation.");
  await page.getByRole("button", { name: "Send", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: /Confirm External Workflow Action/i });
  await expect(dialog).toBeVisible({ timeout: 15000 });
  await page.screenshot({ path: "../docs/screenshots/03-human-approval-dialog.png", fullPage: true });
  await dialog.getByRole("button", { name: /Approve & Execute/i }).click();
  await expect(dialog).toBeHidden({ timeout: 10000 });

  // Inspect Knowledge Base tab
  await page.getByRole("button", { name: "Knowledge Base" }).click();
  await expect(page.getByText("Acme Cloud Security Policy")).toBeVisible();
  await page.screenshot({ path: "../docs/screenshots/04-knowledge-base.png", fullPage: true });

  // Run Evaluation Benchmark & verify Telemetry tab
  await page.getByRole("button", { name: "Eval & Telemetry" }).click();
  await page.getByRole("button", { name: /Run RAG Evaluation Suite/i }).click();
  await expect(page.getByText(/Latest Evaluation Benchmark/i)).toBeVisible({ timeout: 15000 });
  await page.screenshot({ path: "../docs/screenshots/05-eval-telemetry.png", fullPage: true });

  // Verify mobile viewport responsiveness
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("button", { name: "RAG Chat & Agent" }).click();
  await expect(page.getByRole("heading", { name: "NexusAI Platform" })).toBeVisible();
  await page.screenshot({ path: "../docs/screenshots/06-mobile-responsive.png", fullPage: true });
});
