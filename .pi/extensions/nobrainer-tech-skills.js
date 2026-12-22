import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const extensionDirectory = dirname(fileURLToPath(import.meta.url));
const packageRoot = resolve(extensionDirectory, "../..");
const bootstrapPath = resolve(packageRoot, "adapters", "bootstrap.md");

let cachedBootstrap;

export default function NoBrainerTechSkillsPiExtension(pi) {
  // Skills come only from the package manifest (package.json "pi.skills"), so the
  // user's package filters ("skills": [] or a selection) decide what loads. Paths an
  // extension returns from resources_discover bypass those filters.
  pi.on("context", async (event) => {
    // Context changes are ephemeral: the host rebuilds the message list for every
    // request, so the bootstrap is added to each request that does not carry it yet.
    // Recognising the added block itself keeps one request from receiving it twice,
    // including right after a compaction.
    try {
      if (event.messages.some(messageContainsBootstrap)) return;
      const index = firstNonCompactionSummaryIndex(event.messages);
      const message = {
        role: "user",
        content: [{ type: "text", text: getBootstrap() }],
        // The message it stands before keeps its timestamp for the whole context window. A new
        // one per request would change the start of the request for an extension that reads it,
        // and with it the provider's cache match.
        timestamp: (event.messages[index] ?? event.messages[0])?.timestamp ?? Date.now(),
      };
      return {
        messages: [
          ...event.messages.slice(0, index),
          message,
          ...event.messages.slice(index),
        ],
      };
    } catch {
      // The bootstrap is advisory context: a missing or unreadable file must never
      // fail the host's request.
      return;
    }
  });
}

function getBootstrap() {
  if (cachedBootstrap === undefined) {
    cachedBootstrap = readFileSync(bootstrapPath, "utf8");
  }
  return cachedBootstrap;
}

// Only a user message that starts with the whole bootstrap counts. A question or a
// quote that merely mentions the marker, or a compaction summary, must not suppress it.
function messageContainsBootstrap(message) {
  if (message?.role !== "user") return false;
  const bootstrap = getBootstrap().trimEnd();
  const content = message.content;
  if (typeof content === "string") return content.startsWith(bootstrap);
  if (!Array.isArray(content)) return false;
  return content.some(
    (part) =>
      part?.type === "text" && typeof part.text === "string" && part.text.startsWith(bootstrap),
  );
}

function firstNonCompactionSummaryIndex(messages) {
  let index = 0;
  while (messages[index]?.role === "compactionSummary") index += 1;
  return index;
}
