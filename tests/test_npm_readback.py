"""The npm readback waits out registry lag and never asks for a second publish (#247)."""
import http.server
import socketserver
import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / ".github" / "scripts" / "npm_readback.mjs"
WORKFLOW = ROOT / ".github" / "workflows" / "npm-publish.yml"
PACKED = {"name": "flow-demo", "version": "1.2.3", "integrity": "sha512-good"}


def version_doc(integrity="sha512-good"):
    return {"name": "flow-demo", "version": "1.2.3", "dist": {"integrity": integrity}}


class Registry(http.server.ThreadingHTTPServer):
    """Answers 404 for the first `lag` version requests, then serves `doc`."""

    def __init__(self, lag, doc, via_package=False):
        super().__init__(("127.0.0.1", 0), Handler)
        self.lag, self.doc, self.via_package, self.hits = lag, doc, via_package, 0

    def server_bind(self):
        # HTTPServer also looks up the name of the address, which takes 35 seconds on a macOS runner.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        server = self.server
        if self.path == "/flow-demo/1.2.3":
            server.hits += 1
            ready = server.hits > server.lag and not server.via_package
            body = server.doc if ready else None
        elif self.path == "/flow-demo" and server.via_package:
            body = {"name": "flow-demo", "versions": {"1.2.3": server.doc}}
        else:
            body = None
        data = json.dumps(body or {"error": "Not found"}).encode()
        self.send_response(200 if body else 404)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


@unittest.skipUnless(shutil.which("node"), "node is required for the readback script")
class ReadbackTests(unittest.TestCase):
    def run_readback(self, registry, window_ms=30000):  # success ends early
        thread = threading.Thread(target=registry.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(registry.server_close)
        self.addCleanup(registry.shutdown)
        with tempfile.TemporaryDirectory() as tmp:
            pack = Path(tmp) / "flow-pack.json"
            pack.write_text(json.dumps([PACKED]))
            env = {**os.environ, "PACK_JSON": str(pack),
                   "NPM_REGISTRY": "http://127.0.0.1:%d/" % registry.server_address[1],
                   "READBACK_WINDOW_MS": str(window_ms),
                   "READBACK_FIRST_DELAY_MS": "20", "READBACK_MAX_DELAY_MS": "100"}
            return subprocess.run(["node", str(SCRIPT)], env=env, capture_output=True,
                                  text=True, timeout=60)

    def test_a_version_that_appears_after_some_404s_is_verified(self):
        result = self.run_readback(Registry(lag=4, doc=version_doc()))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("REGISTRY_VERIFIED: flow-demo@1.2.3", result.stdout)

    def test_the_package_document_counts_when_the_version_document_still_404s(self):
        result = self.run_readback(Registry(lag=0, doc=version_doc(), via_package=True))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("REGISTRY_VERIFIED", result.stdout)

    def test_a_version_never_served_fails_saying_the_publish_must_not_be_repeated(self):
        result = self.run_readback(Registry(lag=10**6, doc=version_doc()), window_ms=2000)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("PUBLISHED_NOT_YET_READABLE", result.stderr)
        self.assertIn("Do not publish again", result.stderr)
        self.assertIn("registry HTTP 404", result.stderr)

    def test_a_different_tarball_fails_at_once_without_waiting_out_the_window(self):
        result = self.run_readback(Registry(lag=0, doc=version_doc("sha512-other")),
                                   window_ms=60000)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("REGISTRY_MISMATCH", result.stderr)


class WorkflowTests(unittest.TestCase):
    def test_the_job_outlives_the_readback_window_and_a_rerun_skips_the_publish(self):
        text = WORKFLOW.read_text()
        self.assertIn("run: node .github/scripts/npm_readback.mjs", text)
        minutes = int(text.split("timeout-minutes:")[1].split()[0])
        self.assertGreater(minutes, 20 + 5)  # 20-minute readback plus checkout, checks and publish
        publish = text.split("npm publish ")[0].rsplit("- name:", 1)[1]
        self.assertIn('npm view "$spec" version', publish)


if __name__ == "__main__":
    unittest.main()
