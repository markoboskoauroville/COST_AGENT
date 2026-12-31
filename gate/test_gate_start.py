#!/usr/bin/env python3
"""The gate starts and answers on 127.0.0.1 without Tailscale. Standard library only, no paid call.

Run whole, on the Mac:  /Users/markobosko/.pyenv/versions/3.10.14/bin/python3 ~/Developer/COST_AGENT/gate/test_gate_start.py

Starts its own gate on a free port with its own HOME and data folder, and stops it itself. Fake `tailscale` and `ssh`
on PATH: the real Tailscale, the running gate and the VM are not touched.
"""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest

GATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "costagent.py")


class GateStart(unittest.TestCase):
    def start(self, tailscale_script):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for name, body in (("tailscale", tailscale_script), ("ssh", "exit 1")):
            path = os.path.join(tmp.name, name)
            with open(path, "w") as f:
                f.write(f"#!/bin/sh\n{body}\n")
            os.chmod(path, 0o755)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        env = dict(os.environ, HOME=tmp.name, PATH=tmp.name + os.pathsep + os.environ["PATH"],
                   COSTAGENT_DATA=os.path.join(tmp.name, "data"), COSTAGENT_PORT=str(port), COSTAGENT_NO_UI="1")
        gate = subprocess.Popen([sys.executable, GATE, "serve"], env=env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        self.addCleanup(gate.communicate)
        self.addCleanup(gate.kill)          # cleanups run last first: kill, then collect
        deadline = time.time() + 15
        while True:
            if gate.poll() is not None:
                self.fail("the gate died at start:\n" + gate.stderr.read()[-600:])
            try:
                socket.create_connection(("127.0.0.1", port), timeout=1).close()
                break
            except OSError:
                if time.time() > deadline:
                    self.fail("the gate did not listen within 15 s")
                time.sleep(0.1)
        status = subprocess.run([sys.executable, GATE, "status"], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(status.returncode, 0, status.stderr[-600:])
        self.assertIn("pending", json.loads(status.stdout))

    def test_address_not_on_this_mac(self):
        """Tailscale stopped: `tailscale ip -4` still prints the address, but no interface has it."""
        self.start("echo 100.127.255.254")

    def test_no_address_at_all(self):
        self.start("exit 1")


if __name__ == "__main__":
    unittest.main(verbosity=2)
