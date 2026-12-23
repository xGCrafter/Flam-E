"""The line protocol between the window and the engine.

The window (Electron) starts the engine as a child process. Each line on stdin is one JSON
command, each line on stdout is one JSON event. No network port is opened.
"""

from __future__ import annotations

import datetime
import json
import queue
import sys
import threading

from app.service import history
from app.service.engine import Engine


class Bridge:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def handle(self, message: dict) -> list[dict]:
        """One command in, a list of events out. A bad command gives an error event, never a crash."""
        if not isinstance(message, dict):
            return [{"type": "error", "message": "a command must be a JSON object", "command": None}]
        try:
            return self.run(message)
        except Exception as error:  # a broken command must not stop the sensor
            return [{"type": "error", "message": repr(error), "command": message.get("cmd")}]

    def run(self, message: dict) -> list[dict]:
        engine = self.engine
        command = message.get("cmd")
        now = engine.clock()
        if command == "start_session":
            engine.start_session()
            return [engine.state_event(now)]
        if command == "end_session":
            engine.end_session()
            return [engine.state_event(now)]
        if command == "pause":
            engine.pause(float(message.get("minutes", 60)))
            return [engine.state_event(now)]
        if command == "resume":
            engine.resume()
            return [engine.state_event(now)]
        if command == "meeting":
            engine.set_meeting(bool(message.get("on")))
            return [engine.state_event(now)]
        if command == "get_state":
            return [engine.state_event(now)]
        if command == "get_settings":
            return [{"type": "settings", "values": engine.settings.all()}]
        if command == "set_settings":
            return [{"type": "settings", "values": engine.update_settings(message.get("values", {}))}]
        if command == "get_day":
            day = self.day_from(message.get("day"), now)
            cells = history.day_cells(engine.conn, engine.classifier.classify, day, now)
            return [{"type": "day", "day": day.isoformat(), "cells": cells}]
        if command == "get_week":
            monday = history.monday_of(self.day_from(message.get("day"), now))
            days = history.week_days(engine.conn, engine.classifier.classify, monday, now)
            start = history.day_start(monday)
            counts = engine.growl_counts(start, start + 7 * 86400)
            return [{"type": "week", "monday": monday.isoformat(), "days": days, **counts}]
        if command == "nudge_feedback":
            engine.nudge_feedback(int(message["id"]), bool(message["fair"]))
            return []
        if command == "rescue_response":
            response = message.get("response")
            if not isinstance(response, str):
                return [{"type": "error", "message": "rescue response must be a string",
                         "command": command}]
            try:
                return engine.respond_rescue(response)
            except ValueError as error:
                return [{"type": "error", "message": str(error), "command": command}]
        if command == "shield_off":
            return engine.shield_off()
        if command == "shutdown":
            engine.shutdown()
            return []
        if command == "delete_recent":
            deleted = engine.delete_recent(float(message.get("minutes", 30)))
            return [{"type": "deleted", "rows": deleted}]
        if command == "delete_all":
            return [{"type": "deleted", "rows": engine.delete_all(), "all": True}, engine.state_event(now)]
        if command == "export":
            count = engine.export_csv(str(message["path"]), bool(message.get("include_apps")))
            return [{"type": "exported", "path": message["path"], "rows": count}]
        return [{"type": "error", "message": "unknown command", "command": command}]

    def day_from(self, text, now: float) -> datetime.date:
        if text:
            return datetime.date.fromisoformat(text)
        return datetime.date.fromtimestamp(now)


def send(event: dict) -> None:
    sys.stdout.write(json.dumps(event, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def read_commands(commands: "queue.Queue[dict | None]") -> None:
    """Runs in a thread: puts each stdin line on the queue. None means stdin closed."""
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            commands.put(json.loads(line))
        except ValueError:
            commands.put({"cmd": "bad_json"})
    commands.put(None)


def run_forever(engine: Engine) -> None:
    """Main loop: one tick a second, commands in between. Ends when the window closes stdin."""
    bridge = Bridge(engine)
    commands: "queue.Queue[dict | None]" = queue.Queue()
    threading.Thread(target=read_commands, args=(commands,), daemon=True).start()
    send({"type": "ready"})
    send(engine.state_event(engine.clock()))
    while True:
        try:
            message = commands.get(timeout=1.0)
        except queue.Empty:
            message = {}
        if message is None:
            return
        if message:
            for event in bridge.handle(message):
                send(event)
        try:
            events = engine.tick()
        except Exception as error:  # one bad sample must not end the engine
            events = [{"type": "error", "message": "sensor problem: " + repr(error)}]
        for event in events:
            send(event)
