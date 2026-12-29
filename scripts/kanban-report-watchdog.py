#!/usr/bin/env python3
"""Kanban report watchdog (no-agent cron).

Read-only sweep of the active board:
  - running cards with stale heartbeat  -> alert
  - gated cards whose parent is blocked -> alert + create recovery card R (coordinator)
  - ready cards not claimed for a while -> alert
  - blocked cards not yet alerted       -> alert
  - long active cards                   -> progress digest (every 15 min)

Recovery card creation uses the idempotency key `recovery-<W>` so repeated
ticks never duplicate. Prints only when there is something to say; empty
stdout = silent.
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import time

BOARD = os.environ.get("KANBAN_BOARD", "default")
DB = os.environ.get("KANBAN_DB") or os.path.expanduser("~/.hermes/kanban.db")
STATE = os.environ.get("KANBAN_WATCHDOG_STATE") or os.path.expanduser(
    "~/.hermes/scripts/kanban_report_watchdog_state.json"
)
NOW = int(time.time())
STALE_HEARTBEAT = 600
READY_UNCLAIMED = 600
BLOCKED_ALERT = 300
DIGEST_AFTER = 900
DIGEST_EVERY = 900
REALERT = 1800
RECENT_DAYS = 7
MAX_RECOVERY_PER_TICK = 3

TERMINAL = {"done", "archived"}
FAILED_PARENT = {"blocked", "cancelled"}


def hermes_bin() -> str | None:
    for p in (
        os.path.expanduser("~/.hermes/hermes-agent/venv/bin/hermes"),
        shutil.which("hermes"),
    ):
        if p and os.path.exists(p):
            return p
    return None


def load_state() -> dict:
    try:
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_state(state: dict) -> None:
    try:
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        tmp = STATE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False)
        os.replace(tmp, STATE)
    except Exception:
        pass


def fmt_age(seconds: int) -> str:
    if seconds < 3600:
        return f"{seconds // 60} 分"
    return f"{seconds / 3600:.1f} 小時"


def create_recovery_card(w_card: sqlite3.Row, m_card: sqlite3.Row, reason: str) -> str | None:
    """Create R assigned to coordinator; idempotent by recovery-<W> key."""
    exe = hermes_bin()
    if not exe:
        return None
    body = (
        f"復原卡：worker 卡 {w_card['id']} 失敗（status={w_card['status']}）。\n"
        f"merge 卡 {m_card['id']} 因此 gated。\n"
        f"失敗原因/證據：{reason or '無'}\n\n"
        "請 coordinator 決定：kanban unblock（重試）、kanban archive（放棄，archived 也算 gating 滿足）、"
        "reassign/改派、或升級 aeon-builder / opencode-researcher；完成後 complete 本 R。\n"
        f"不要讓 secretary 代做。"
    )
    cmd = [
        exe, "kanban", "--board", BOARD, "create",
        f"[recovery] {w_card['id']} blocked → 決定重試/放棄/升級",
        "--assignee", "coordinator",
        "--body", body,
        "--idempotency-key", f"recovery-{w_card['id']}",
        "--json",
    ]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
        if out.returncode != 0:
            return None
        data = json.loads(out.stdout.strip())
        return data.get("task_id") or data.get("id")
    except Exception:
        return None


def main() -> None:
    if not os.path.exists(DB):
        return
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    cutoff = NOW - RECENT_DAYS * 86400

    tasks = {
        r["id"]: r
        for r in con.execute(
            "SELECT id,title,status,assignee,created_at,started_at,"
            "last_heartbeat_at,completed_at,tenant,last_failure_error FROM tasks WHERE created_at >= ?",
            (cutoff,),
        )
    }
    if not tasks:
        return

    parents: dict[str, list[str]] = {}
    children: dict[str, list[str]] = {}
    for r in con.execute("SELECT parent_id, child_id FROM task_links"):
        parents.setdefault(r["child_id"], []).append(r["parent_id"])
        children.setdefault(r["parent_id"], []).append(r["child_id"])

    last_event: dict[str, int] = {}
    for r in con.execute(
        "SELECT task_id, MAX(created_at) AS ts FROM task_events GROUP BY task_id"
    ):
        if r["ts"]:
            last_event[r["task_id"]] = int(r["ts"])

    state = load_state()
    alerts: list[str] = []
    digests: list[str] = []
    recoveries = 0

    def once(card_id: str, kind: str, msg: str, event_ts: int = 0) -> None:
        key = f"{card_id}:{kind}"
        prev = state.get(key) or {}
        last = int(prev.get("at") or 0)
        prev_event = int(prev.get("event") or 0)
        if last and NOW - last < REALERT and event_ts <= prev_event:
            return
        state[key] = {"at": NOW, "event": event_ts}
        alerts.append(msg)

    for tid, t in tasks.items():
        status = t["status"] or ""
        if status in TERMINAL:
            continue
        title = (t["title"] or "")[:48]
        who = t["assignee"] or "?"
        age = NOW - int(t["created_at"] or NOW)
        hb = int(t["last_heartbeat_at"] or 0)
        ev = last_event.get(tid, 0)

        if status == "running":
            if hb and NOW - hb > STALE_HEARTBEAT:
                once(tid, "stale", f"⚠️ [{tid}] {who} 執行中但已 {fmt_age(NOW - hb)} 無心跳：{title}", ev)
            elif not hb and age > STALE_HEARTBEAT:
                once(tid, "noheartbeat", f"⚠️ [{tid}] {who} 執行中但沒有任何心跳（{fmt_age(age)}）：{title}", ev)
            elif age > DIGEST_AFTER and (ev == 0 or NOW - ev > DIGEST_EVERY):
                digests.append(f"⏳ [{tid}] {who} 執行中（{fmt_age(age)}，最後事件 {fmt_age(NOW - ev) if ev else '無'}）：{title}")

        elif status in ("todo", "ready"):
            failed = [p for p in parents.get(tid, []) if p in tasks and tasks[p]["status"] in FAILED_PARENT]
            active_parents = [
                p for p in parents.get(tid, [])
                if p in tasks and (tasks[p]["status"] or "") not in TERMINAL
            ]
            if failed:
                once(tid, "gated", f"⚠️ [{tid}] 被 parent {failed[0]}（blocked）卡住，需 unblock/archive：{title}", ev)
                # recovery card: one per blocked parent, assigned to coordinator
                if recoveries < MAX_RECOVERY_PER_TICK:
                    for pid in failed:
                        key = f"recovery:{pid}"
                        if state.get(key):
                            continue
                        w = tasks.get(pid)
                        if not w:
                            continue
                        reason = w["last_failure_error"] or ""
                        rid = create_recovery_card(w, t, reason)
                        state[key] = {"at": NOW, "event": ev, "r": rid or ""}
                        if rid:
                            recoveries += 1
                            alerts.append(f"🛠 已建立復原卡 {rid}（assignee=coordinator）處理 {pid} 的失敗")
                        else:
                            alerts.append(f"⚠️ 無法建立復原卡（{pid}），請人工處理")
            elif active_parents:
                # Dependency-gated todo/ready (usually M waiting for W) is not
                # a coordinator queue delay; do not emit a progress digest.
                continue
            elif status == "ready" and age > READY_UNCLAIMED:
                once(tid, "unclaimed", f"⚠️ [{tid}] ready 但 {fmt_age(age)} 未被 dispatcher claim：{title}", ev)
            elif age > DIGEST_AFTER and (ev == 0 or NOW - ev > DIGEST_EVERY):
                digests.append(f"⏳ [{tid}] {who} 排隊中（{fmt_age(age)}）：{title}")

        elif status == "blocked":
            if age > BLOCKED_ALERT:
                once(tid, "blocked", f"⛔ [{tid}] {who} blocked（{fmt_age(age)}）：{title}", ev)

    if digests:
        alerts.extend(digests[:5])

    def db_status(cid: str) -> str | None:
        if not cid:
            return None
        row = con.execute("SELECT status FROM tasks WHERE id = ?", (cid,)).fetchone()
        return (row["status"] if row else None)

    for key in list(state):
        if key.startswith("recovery:"):
            # Keep a recovery marker only while the blocked parent or its
            # recovery card is still live. Once the parent is done/archived
            # (or gone), the marker is historical and should not accumulate.
            pid = key.split(":", 1)[1]
            rec = state.get(key) or {}
            rid = rec.get("r") or ""
            pstat = db_status(pid)
            rstat = db_status(rid) if rid else None
            if pstat is None or pstat in TERMINAL or rstat in TERMINAL:
                state.pop(key, None)
            continue
        cid = key.split(":", 1)[0]
        if cid not in tasks or (tasks[cid]["status"] or "") in TERMINAL:
            state.pop(key, None)

    save_state(state)
    if alerts:
        print("\n".join(alerts))


if __name__ == "__main__":
    main()
