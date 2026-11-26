#!/usr/bin/env python3
"""Port assigner: assigns and releases TCP ports in the range 9000-9999."""

import json
import os
import socket
import sys
import time

STATE_FILE = os.path.join(os.path.dirname(__file__), ".port_assigner_state.json")
LOCK_FILE = STATE_FILE + ".lock"
PORT_RANGE = range(9000, 10000)


def _acquire_lock(timeout=10.0):
    """Acquire a lock file, retrying until timeout."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            fd = os.open(LOCK_FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.close(fd)
            return
        except FileExistsError:
            time.sleep(0.05)
    raise TimeoutError(f"Could not acquire lock on {LOCK_FILE}")


def _release_lock():
    try:
        os.remove(LOCK_FILE)
    except FileNotFoundError:
        pass


def _load_state():
    if not os.path.exists(STATE_FILE):
        return {"assigned": []}
    with open(STATE_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def _save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f)


def _is_port_in_use(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("127.0.0.1", port))
            return False
        except OSError:
            return True


def assign():
    """Assign a free port and persist it. Returns the port number."""
    _acquire_lock()
    try:
        state = _load_state()
        assigned = set(state.get("assigned", []))
        for port in PORT_RANGE:
            if port in assigned:
                continue
            if _is_port_in_use(port):
                continue
            assigned.add(port)
            state["assigned"] = sorted(assigned)
            _save_state(state)
            return port
        raise RuntimeError("No free ports available in range 9000-9999")
    finally:
        _release_lock()


def release(port):
    """Remove port from the state file."""
    port = int(port)
    _acquire_lock()
    try:
        state = _load_state()
        assigned = set(state.get("assigned", []))
        assigned.discard(port)
        state["assigned"] = sorted(assigned)
        _save_state(state)
    finally:
        _release_lock()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: port_assigner.py assign | release <port>")
        sys.exit(1)

    cmd = sys.argv[1]
    if cmd == "assign":
        print(assign())
    elif cmd == "release":
        if len(sys.argv) < 3:
            print("Usage: port_assigner.py release <port>")
            sys.exit(1)
        release(sys.argv[2])
    else:
        print(f"Unknown command: {cmd}")
        sys.exit(1)
