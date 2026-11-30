#!/usr/bin/env python3
"""
Daily database health-check: collects key metrics from an Oracle database,
formats a concise report and emails it via SMTP.

Steps:
  1. Connect to the database and collect metrics (session count, tablespace usage)
  2. Format metrics into a concise report
  3. Send the report via SMTP to a predefined address
(Step 4 - scheduling - see schedule_cron.txt / schedule_windows.bat)
"""
import configparser
import logging
import os
import smtplib
import socket
import sys
from datetime import datetime
from email.message import EmailMessage

import oracledb

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(BASE_DIR, "config.ini")

logging.basicConfig(
    filename=os.path.join(BASE_DIR, "health_check.log"),
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)


def load_config():
    cfg = configparser.ConfigParser()
    if not cfg.read(CONFIG_FILE):
        raise FileNotFoundError(f"Config file not found: {CONFIG_FILE}")
    return cfg


# ---------- Step 1: connect and collect metrics ----------
def collect_metrics(db_cfg, warn_pct, crit_pct):
    conn = oracledb.connect(
        user=db_cfg["user"], password=db_cfg["password"], dsn=db_cfg["dsn"]
    )
    try:
        cur = conn.cursor()

        cur.execute("SELECT name FROM v$database")
        db_name = cur.fetchone()[0]

        cur.execute("SELECT instance_name, status, startup_time FROM v$instance")
        inst, status, startup = cur.fetchone()

        cur.execute(
            "SELECT COUNT(*), "
            "SUM(CASE WHEN status='ACTIVE' THEN 1 ELSE 0 END) "
            "FROM v$session WHERE type = 'USER'"
        )
        total_sessions, active_sessions = cur.fetchone()
        active_sessions = active_sessions or 0

        cur.execute("SELECT value FROM v$parameter WHERE name = 'sessions'")
        max_sessions = int(cur.fetchone()[0])

        cur.execute(
            """
            SELECT t.tablespace_name,
                   ROUND(t.used_space * p.value / 1048576, 1)       AS used_mb,
                   ROUND(t.tablespace_size * p.value / 1048576, 1)  AS total_mb,
                   ROUND(t.used_percent, 1)                         AS used_pct
              FROM dba_tablespace_usage_metrics t,
                   (SELECT TO_NUMBER(value) value FROM v$parameter
                     WHERE name = 'db_block_size') p
             ORDER BY t.used_percent DESC
            """
        )
        tablespaces = []
        for name, used_mb, total_mb, used_pct in cur.fetchall():
            flag = "OK"
            if used_pct >= crit_pct:
                flag = "CRITICAL"
            elif used_pct >= warn_pct:
                flag = "WARNING"
            tablespaces.append((name, used_mb, total_mb, used_pct, flag))
    finally:
        conn.close()

    return {
        "db_name": db_name,
        "instance": inst,
        "status": status,
        "startup": startup,
        "total_sessions": total_sessions,
        "active_sessions": active_sessions,
        "max_sessions": max_sessions,
        "tablespaces": tablespaces,
    }


# ---------- Step 2: format the report ----------
def format_report(m):
    lines = []
    lines.append(f"DATABASE HEALTH CHECK - {m['db_name']} ({m['instance']})")
    lines.append(f"Generated : {datetime.now():%Y-%m-%d %H:%M:%S} on {socket.gethostname()}")
    lines.append(f"Status    : {m['status']}    Up since: {m['startup']:%Y-%m-%d %H:%M}")
    lines.append("")
    pct = 100.0 * m["total_sessions"] / m["max_sessions"] if m["max_sessions"] else 0
    lines.append("SESSIONS")
    lines.append(
        f"  Total user sessions : {m['total_sessions']} / {m['max_sessions']} ({pct:.1f}%)"
    )
    lines.append(f"  Active sessions     : {m['active_sessions']}")
    lines.append("")
    lines.append("TABLESPACE USAGE")
    lines.append(f"  {'Tablespace':<20}{'Used MB':>10}{'Total MB':>12}{'Used %':>8}  Flag")
    for name, used, total, p, flag in m["tablespaces"]:
        lines.append(f"  {name:<20}{used:>10}{total:>12}{p:>8}  {flag}")

    problems = [t for t in m["tablespaces"] if t[4] != "OK"]
    lines.append("")
    lines.append(
        "SUMMARY: all tablespaces within limits."
        if not problems
        else f"SUMMARY: {len(problems)} tablespace(s) need attention."
    )
    subject_flag = "ATTENTION" if problems else "OK"
    subject = f"[{subject_flag}] DB health check - {m['db_name']} - {datetime.now():%Y-%m-%d}"
    return subject, "\n".join(lines)


# ---------- Step 3: send via SMTP ----------
def send_email(smtp_cfg, subject, body):
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = smtp_cfg["sender"]
    msg["To"] = smtp_cfg["recipient"]
    msg.set_content(body)

    host, port = smtp_cfg["host"], int(smtp_cfg["port"])
    use_tls = smtp_cfg.get("use_tls", "true").lower() == "true"
    with smtplib.SMTP(host, port, timeout=30) as server:
        if use_tls:
            server.starttls()
        if smtp_cfg.get("username"):
            server.login(smtp_cfg["username"], smtp_cfg["password"])
        server.send_message(msg)


def main():
    try:
        cfg = load_config()
        thresholds = cfg["thresholds"]
        metrics = collect_metrics(
            cfg["database"],
            float(thresholds["tablespace_warning_pct"]),
            float(thresholds["tablespace_critical_pct"]),
        )
        subject, body = format_report(metrics)
        print(body)
        send_email(cfg["smtp"], subject, body)
        logging.info("Health check report sent: %s", subject)
    except Exception as exc:  # noqa: BLE001
        logging.exception("Health check failed")
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
