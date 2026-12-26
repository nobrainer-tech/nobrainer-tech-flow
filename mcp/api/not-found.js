// Vercel Function for a wrong address under /api: Vercel serves public/404.html for every other
// missing path, but keeps its own error page for /api.
import { readFileSync } from "node:fs";

const page = readFileSync(new URL("../public/404.html", import.meta.url), "utf8");

function notFound(request) {
  return new Response(request.method === "HEAD" ? null : page, {
    status: 404,
    headers: { "content-type": "text/html; charset=utf-8", "cache-control": "public, max-age=0, must-revalidate" },
  });
}

export { notFound as GET, notFound as POST, notFound as DELETE, notFound as PUT, notFound as PATCH, notFound as OPTIONS, notFound as HEAD };

// Build for x86_64 even when `vercel build` runs on an arm64 machine (owner rule for prebuilt uploads).
export const config = { architecture: "x86_64" };
