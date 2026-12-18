#!/usr/bin/env node
// Regenerate openapi.json and src/schema.d.ts from the backend (`pnpm gen:api`).
//
// The schema comes from `python -m app.openapi_export` in backend/, run by the
// first of these that is available:
//   1. --from <file>: a saved schema, e.g. `pnpm gen:api --from /tmp/openapi.json`;
//   2. uv on this machine (CI): `uv run --frozen --no-dev` in backend/;
//   3. the running dev api container (`make up`): `docker compose exec api`.
// The export uses fixed placeholder settings, so every route gives the same file.
// CI regenerates both files and fails if git sees a difference.

import { spawnSync } from "node:child_process";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import openapiTS, { astToString } from "openapi-typescript";

const packageDir = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const repoRoot = resolve(packageDir, "../../..");
const backendDir = resolve(repoRoot, "backend");
const schemaJsonPath = resolve(packageDir, "openapi.json");
const schemaTsPath = resolve(packageDir, "src/schema.d.ts");
const EXPORT = ["python", "-m", "app.openapi_export"];
// Same as the Makefile's COMPOSE.
const COMPOSE = [
  "compose",
  "-f",
  "infra/docker-compose.dev.yml",
  ...(existsSync(resolve(repoRoot, ".env")) ? ["--env-file", ".env"] : []),
];

function run(command, args, cwd) {
  const result = spawnSync(command, args, {
    cwd,
    encoding: "utf8",
    maxBuffer: 64 * 1024 * 1024,
    stdio: ["ignore", "pipe", "inherit"],
  });
  if (result.error?.code === "ENOENT") return null; // command not installed
  if (result.status !== 0) {
    throw new Error(`${command} ${args.join(" ")} failed with exit code ${result.status}`);
  }
  return result.stdout;
}

function hasCommand(command) {
  return spawnSync(command, ["--version"], { stdio: "ignore" }).status === 0;
}

function apiContainerRunning() {
  const out = run("docker", [...COMPOSE, "ps", "--status", "running", "--services"], repoRoot);
  return out?.split("\n").includes("api") ?? false;
}

function exportSchema() {
  const fromIndex = process.argv.indexOf("--from");
  if (fromIndex !== -1) {
    const file = process.argv[fromIndex + 1];
    if (!file) throw new Error("--from needs a file path");
    console.log(`schema: ${file}`);
    // pnpm runs this in the package folder; INIT_CWD is where the command was typed.
    return readFileSync(resolve(process.env.INIT_CWD ?? process.cwd(), file), "utf8");
  }
  if (hasCommand("uv")) {
    console.log("schema: uv run (backend/)");
    return run("uv", ["run", "--frozen", "--no-dev", ...EXPORT], backendDir);
  }
  if (hasCommand("docker") && apiContainerRunning()) {
    console.log("schema: dev api container");
    return run("docker", [...COMPOSE, "exec", "-T", "api", ...EXPORT], repoRoot);
  }
  throw new Error(
    "Cannot export the schema: install uv, start the dev stack (make up), or pass --from <file>.",
  );
}

const HEADER = `// GENERATED FILE. DO NOT EDIT.
// Source: web/packages/api-client/openapi.json (from backend: python -m app.openapi_export)
// Regenerate: pnpm gen:api (in web/)

`;

async function main() {
  const json = exportSchema();
  const schema = JSON.parse(json); // fails loudly on anything but JSON
  writeFileSync(schemaJsonPath, json.endsWith("\n") ? json : `${json}\n`);

  const ast = await openapiTS(schema, {
    alphabetize: false,
    defaultNonNullable: true,
    exportType: false,
  });
  writeFileSync(schemaTsPath, HEADER + astToString(ast));
  console.log(`wrote ${schemaJsonPath}\nwrote ${schemaTsPath}`);
}

main().catch((error) => {
  console.error(error instanceof Error ? error.message : error);
  process.exit(1);
});
