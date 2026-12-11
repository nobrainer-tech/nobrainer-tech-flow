import { readdirSync, readFileSync } from "node:fs";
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

// OpenCode 2.x: skills come from a skill transform, and the bootstrap goes into the
// outgoing model request. The context hook edits only that request, never the stored
// session, so every agent request carries the block once and compaction cannot drop it.
const readSkill = (name) => {
  const file = path.join(skillsDirectory, name, "SKILL.md");
  const text = readFileSync(file, "utf8").replace(/\r\n/g, "\n");
  const match = /^---\n([\s\S]*?)\n---\n?([\s\S]*)$/.exec(text);
  if (!match) return undefined;
  const field = (key) => {
    const line = match[1].split("\n").find((entry) => entry.startsWith(`${key}:`));
    const value = line?.slice(key.length + 1).trim();
    return value?.startsWith('"') ? JSON.parse(value) : value;
  };
  const id = field("name");
  const description = field("description");
  if (!id || !description) return undefined;
  return { id, name: id, description, path: file, content: match[2].trim() };
};

// An unreadable skill is skipped; the bootstrap hook still registers.
const flowSkills = () => {
  try {
    return readdirSync(skillsDirectory, { withFileTypes: true })
      .filter((entry) => entry.isDirectory())
      .map((entry) => {
        try {
          return readSkill(entry.name);
        } catch {
          return undefined;
        }
      })
      .filter(Boolean);
  } catch {
    return [];
  }
};

const addBootstrapToRequest = (messages) => {
  if (!Array.isArray(messages)) return;
  const firstUser = messages.find((message) => message?.role === "user");
  if (!firstUser) return;
  const bootstrap = getBootstrap().trimEnd();
  if (typeof firstUser.content === "string") {
    if (!firstUser.content.startsWith(bootstrap)) {
      firstUser.content = `${bootstrap}\n\n${firstUser.content}`;
    }
    return;
  }
  if (!Array.isArray(firstUser.content)) return;
  const texts = firstUser.content.filter(
    (part) => part?.type === "text" && typeof part.text === "string",
  );
  if (texts.some((part) => part.text.startsWith(bootstrap))) return;
  if (texts.length > 0) {
    texts[0].text = `${bootstrap}\n\n${texts[0].text}`;
  } else {
    // After compaction (or with an attachment-only first message) there is no text to prefix.
    firstUser.content.unshift({ type: "text", text: bootstrap });
  }
};

// One default export serves both majors: OpenCode 1.x calls server(), OpenCode 2.x
// reads id and setup() and ignores server().
export default {
  id: "nobrainer-tech-flow",
  server: NoBrainerTechSkillsPlugin,
  async setup(ctx) {
    const skills = flowSkills();
    await ctx.skill.transform((editor) => {
      // A skill the user installed under the same ID keeps precedence.
      for (const skill of skills) {
        if (!editor.get(skill.id)) editor.add({ ...skill });
      }
    });
    await ctx.session.hook("context", (event) => {
      try {
        addBootstrapToRequest(event.messages);
      } catch {
        // Advisory context must never break the host's request.
      }
    });
  },
};
