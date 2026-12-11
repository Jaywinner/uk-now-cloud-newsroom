import { mkdir, readFile, rename, writeFile } from "node:fs/promises";
import path from "node:path";

const DATA_DIR = path.resolve(process.env.UKNOW_DATA_DIR || ".data");
const DECISIONS_FILE = path.join(DATA_DIR, "decisions.json");

export async function readDecisions() {
  try {
    const value = JSON.parse(await readFile(DECISIONS_FILE, "utf8"));
    return value && typeof value === "object" && !Array.isArray(value) ? value : {};
  } catch (error) {
    if (error.code === "ENOENT") return {};
    throw error;
  }
}

export async function writeDecisions(decisions) {
  await mkdir(DATA_DIR, {recursive: true});
  const temporary = `${DECISIONS_FILE}.${process.pid}.tmp`;
  await writeFile(temporary, `${JSON.stringify(decisions, null, 2)}\n`, "utf8");
  await rename(temporary, DECISIONS_FILE);
}
