import { access, cp, rm } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const repositoryRoot = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "..",
);
const exportedFrontend = path.join(repositoryRoot, "frontend", "out");
const publicDirectory = path.join(repositoryRoot, "public");

if (path.relative(repositoryRoot, publicDirectory) !== "public") {
  throw new Error("Refusing to replace an unexpected public directory.");
}

await access(path.join(exportedFrontend, "index.html"));
await rm(publicDirectory, { recursive: true, force: true });
await cp(exportedFrontend, publicDirectory, { recursive: true });

console.log("Prepared the static GreenInvest interface for Vercel's CDN.");
