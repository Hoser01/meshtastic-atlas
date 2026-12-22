import { execFileSync, spawnSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { readExecutionProfile } from "./execution-profile.mjs";

const [command, ...args] = process.argv.slice(2);
if (!["dev", "build"].includes(command)) throw new Error("Expected dev or build.");
const projectRoot = fileURLToPath(new URL("../", import.meta.url));
if (!process.env.NEXT_PUBLIC_ATLAS_REVISION) {
  try {
    process.env.NEXT_PUBLIC_ATLAS_REVISION = execFileSync("git", ["rev-parse", "--short", "HEAD"], {
      cwd: projectRoot,
      encoding: "utf8",
    }).trim() || "DEV";
  } catch {
    process.env.NEXT_PUBLIC_ATLAS_REVISION = "DEV";
  }
}
const localEnvironment = `${projectRoot}.env.local`;
if (existsSync(localEnvironment)) {
  for (const line of readFileSync(localEnvironment, "utf8").split(/\r?\n/)) {
    const match = line.match(/^([A-Za-z_][A-Za-z0-9_]*)=(.*)$/);
    if (!match || process.env[match[1]] !== undefined) continue;
    process.env[match[1]] = match[2].replace(/^(['"])(.*)\1$/, "$2");
  }
}
if (process.env.ATLAS_REQUIRE_CARTO_API_KEY === "1" && !process.env.NEXT_PUBLIC_CARTO_API_KEY) {
  throw new Error("ATLAS_REQUIRE_CARTO_API_KEY=1 but NEXT_PUBLIC_CARTO_API_KEY is not loaded; aborting build.");
}
const managedLinux = readExecutionProfile() === "managed-linux";

if (managedLinux && command === "build") {
  const result = spawnSync("bash", [
    fileURLToPath(new URL("./build-verified.sh", import.meta.url)), ...args,
  ], { stdio: "inherit" });
  if (result.error) throw result.error;
  process.exit(result.status ?? 1);
}

// Import in this process so the preview owner retains its PID and signals.
const cli = new URL(managedLinux
  ? "../node_modules/vite/bin/vite.js"
  : "../node_modules/vinext/dist/cli.js", import.meta.url);
process.argv = [process.execPath, fileURLToPath(cli), command,
  ...(!managedLinux && command === "dev" ? ["--port", "5173"] : []), ...args];
await import(cli.href);
