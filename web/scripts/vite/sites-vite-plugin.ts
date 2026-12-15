// Vendored from @openai/sites-vite-plugin 0.2.0 (openai/sites#9).
// See sites-vite-plugin.LICENSE for the upstream MIT license.
import { access, cp, mkdir, readFile, rm, writeFile } from "node:fs/promises";
import { resolve } from "node:path";
import type { Plugin } from "vite";

async function exists(path: string): Promise<boolean> {
  try {
    await access(path);
    return true;
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code === "ENOENT") return false;
    throw error;
  }
}

/**
 * Keeps the local Vinext starter self-contained. The hosted Sites runtime can
 * provide its own auth middleware; local builds only need the artifact-copy
 * part of the plugin.
 */
export function sites(options: { mockAuth?: boolean } = {}): Plugin {
  void options;
  let root = process.cwd();
  let command: "build" | "serve" = "build";

  return {
    name: "sites",
    configResolved(config) {
      root = config.root;
      command = config.command;
    },
    async closeBundle() {
      if (command !== "build") return;
      const outputDirectory = resolve(root, "dist", ".openai");
      const hostingConfig = resolve(root, ".openai", "hosting.json");
      const drizzleSource = resolve(root, "drizzle");
      await rm(outputDirectory, { recursive: true, force: true });
      await mkdir(outputDirectory, { recursive: true });
      await cp(hostingConfig, resolve(outputDirectory, "hosting.json"));
      const wranglerConfig = resolve(root, "dist", "server", "wrangler.json");
      if (await exists(wranglerConfig)) {
        const config = JSON.parse(await readFile(wranglerConfig, "utf8"));
        if ("legacy_env" in config) {
          delete config.legacy_env;
          await writeFile(wranglerConfig, `${JSON.stringify(config)}\n`);
        }
      }
      if (await exists(drizzleSource)) {
        await cp(drizzleSource, resolve(outputDirectory, "drizzle"), { recursive: true });
      }
    },
  };
}
