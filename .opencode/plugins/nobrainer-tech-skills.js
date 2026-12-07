import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "url";

const currentDirectory = path.dirname(fileURLToPath(import.meta.url));
const skillsDirectory = path.resolve(currentDirectory, "../../skills");
const bootstrapPath = path.resolve(currentDirectory, "../../adapters/bootstrap.md");
let bootstrapCache;

const getBootstrap = () => {
  if (bootstrapCache === undefined) {
    bootstrapCache = readFileSync(bootstrapPath, "utf8");
  }
  return bootstrapCache;
};

const syntheticPartId = (message) => `${message.info?.id ?? "message"}-nobrainer-bootstrap`;

// Only the block this plugin added counts: a text part that starts with the whole
// bootstrap, or the synthetic part it created. A user message that merely mentions or
// quotes the marker must still receive the bootstrap.
const hasBootstrap = (message) => {
  const bootstrap = getBootstrap().trimEnd();
  return message.parts.some(
    (part) =>
      part?.type === "text" &&
      ((part.synthetic === true && part.id === syntheticPartId(message)) ||
        (typeof part.text === "string" && part.text.startsWith(bootstrap))),
  );
};

export const NoBrainerTechSkillsPlugin = async () => ({
  config: async (config) => {
    config.skills = config.skills || {};
    config.skills.paths = config.skills.paths || [];
    if (!config.skills.paths.includes(skillsDirectory)) {
      config.skills.paths.push(skillsDirectory);
    }
  },
  "experimental.chat.messages.transform": async (_input, output) => {
    try {
      if (!Array.isArray(output.messages)) return;
      const firstUser = output.messages.find((message) => message.info?.role === "user");
      if (!firstUser || !Array.isArray(firstUser.parts) || hasBootstrap(firstUser)) {
        return;
      }
      const bootstrap = getBootstrap().trimEnd();
      const textPart = firstUser.parts.find(
        (part) => part.type === "text" && typeof part.text === "string",
      );
      if (textPart) {
        textPart.text = `${bootstrap}\n\n${textPart.text}`;
        return;
      }
      // After compaction (or with an attachment-only first message) the first user
      // message has no text part to prefix, so add one for this request only.
      firstUser.parts.unshift({
        id: syntheticPartId(firstUser),
        sessionID: firstUser.info?.sessionID,
        messageID: firstUser.info?.id,
        type: "text",
        text: bootstrap,
        synthetic: true,
      });
    } catch {
      // The bootstrap is advisory context: a missing or unreadable file must never
      // break the host's prompt loop.
    }
  },
});

export default NoBrainerTechSkillsPlugin;
