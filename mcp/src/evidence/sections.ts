// Role pack sections of the evidence card (#279): each bound to the commit its records ran at.
// The server cannot see Git, so "older" means a commit an earlier section of this contract
// named before a newer one replaced it; the client checks HEAD itself (flow_evidence.py section).
import { ToolError } from "../errors.ts";
import { MAX_HEADS, MAX_SECTIONS, itemId, type TokenState } from "../token.ts";

export type SectionInput = { role: string; commit: string };
export type SectionOutcome = { role: string; commit: string; items: string[]; dropped?: string[] };

/** Check the section's commit against the token before any record is applied. */
export function openSection(state: TokenState, section: SectionInput): string[] {
  if (!/^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$/.test(section.role) || !/^[0-9a-f]{40}$/.test(section.commit)) {
    throw new ToolError("INVALID_INPUT", "section is invalid", "section.role is a pack role in kebab-case; section.commit is the full 40-character commit");
  }
  const commit = Buffer.from(section.commit.slice(0, 8), "hex");
  const at = state.heads.findIndex((h) => h.equals(commit));
  const head = state.heads.length - 1;
  if (at >= 0 && at < head) {
    throw new ToolError(
      "SECTION_STALE",
      `section ${section.role} names commit ${section.commit.slice(0, 12)}, older than the head an earlier section named`,
      "run the pack's checks again at the current commit and send them with that commit",
    );
  }
  if (at === head && head >= 0) return [];
  // A commit this contract has not seen yet is the new head: sections of the old one no longer count.
  const dropped = state.sections.map((s) => s.role);
  state.heads = [...state.heads, commit].slice(-MAX_HEADS);
  state.sections = [];
  return dropped;
}

/** Record which items this call's accepted records covered under the section's role. */
export function closeSection(state: TokenState, section: SectionInput, accepted: number[], dropped: string[]): SectionOutcome {
  let entry = state.sections.find((s) => s.role === section.role);
  if (!entry) {
    if (state.sections.length >= MAX_SECTIONS) {
      throw new ToolError("INPUT_TOO_LARGE", `a contract holds at most ${MAX_SECTIONS} pack sections`, "send records for one of the roles already recorded");
    }
    entry = { role: section.role, mask: 0 };
    state.sections.push(entry);
  }
  for (const i of accepted) entry.mask |= 1 << i;
  const out: SectionOutcome = { role: section.role, commit: section.commit.slice(0, 12), items: maskItems(entry.mask) };
  if (dropped.length) out.dropped = dropped;
  return out;
}

export const maskItems = (mask: number): string[] =>
  Array.from({ length: 16 }, (_, i) => i).filter((i) => (mask & (1 << i)) !== 0).map(itemId);
