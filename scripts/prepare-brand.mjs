import { cp, mkdir } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const target = path.join(root, "frontend", "public", "brand");
await mkdir(target, { recursive: true });
await cp(path.join(root, "assets", "brand"), target, { recursive: true });
