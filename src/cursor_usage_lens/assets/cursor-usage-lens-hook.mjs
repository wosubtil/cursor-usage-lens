#!/usr/bin/env node

import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { execFileSync } from "node:child_process";

const usageDirectory = process.env.CURSOR_USAGE_LENS_USAGE_DIR
  ?? path.join(os.homedir(), ".cursor", "usage");
const usageFile = path.join(usageDirectory, "events.jsonl");

async function readStdin() {
  let data = "";
  process.stdin.setEncoding("utf8");
  for await (const chunk of process.stdin) data += chunk;
  return data;
}

function repositoryFor(workspaceRoot) {
  if (!workspaceRoot) return { root: null, name: null };
  try {
    const root = execFileSync(
      "git",
      ["-C", workspaceRoot, "rev-parse", "--show-toplevel"],
      { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] },
    ).trim();
    return { root, name: path.basename(root) };
  } catch {
    return { root: workspaceRoot, name: path.basename(workspaceRoot) };
  }
}

try {
  const raw = await readStdin();
  if (raw) {
    const payload = JSON.parse(raw);
    const workspaceRoots = Array.isArray(payload.workspace_roots)
      ? payload.workspace_roots.filter((value) => typeof value === "string")
      : [];
    const repository = repositoryFor(workspaceRoots[0] ?? null);
    const event = {
      timestamp: new Date().toISOString(),
      event: payload.hook_event_name ?? null,
      conversationId: payload.conversation_id ?? null,
      generationId: payload.generation_id ?? null,
      model: payload.model ?? null,
      repository: repository.name,
      repositoryRoot: repository.root,
      workspaceRoots,
      cursorVersion: payload.cursor_version ?? null,
      collectorVersion: 1,
    };
    fs.mkdirSync(usageDirectory, { recursive: true });
    fs.appendFileSync(usageFile, `${JSON.stringify(event)}\n`, "utf8");
  }
} catch (error) {
  process.stderr.write(`[cursor-usage-lens] ${error.message}\n`);
} finally {
  // The observer is fail-open and must never interrupt Cursor.
  process.stdout.write(JSON.stringify({ continue: true }));
}
