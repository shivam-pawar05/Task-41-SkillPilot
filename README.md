# Automated Daily Database Health-Check

Collects session count and tablespace usage from an Oracle database, builds a concise report and emails it via SMTP every day.

## Files
| File | Purpose |
|---|---|
| `health_check.py` | Main script (collect -> format -> send) |
| `config.ini` | DB, SMTP and threshold settings |
| `requirements.txt` | Python dependency (`oracledb`) |
| `schedule_cron.txt` | Cron entry (Linux/macOS) |
| `schedule_windows.bat` | Task Scheduler command (Windows) |

## Implementation steps
1. **Connect and collect metrics** - `collect_metrics()` uses `oracledb` and queries `v$session`, `v$parameter` and `dba_tablespace_usage_metrics`.
2. **Format the report** - `format_report()` builds a plain-text summary with OK/WARNING/CRITICAL flags per tablespace (thresholds in `config.ini`).
3. **Send via SMTP** - `send_email()` sends it to the predefined `recipient` using STARTTLS and login.
4. **Schedule** - use `schedule_cron.txt` (Linux) or `schedule_windows.bat` (Windows) to run daily at 07:00.

## Setup
```
pip install -r requirements.txt
# edit config.ini (DB credentials, SMTP details, recipient)
python health_check.py        # test run
```
The DB user needs SELECT on `v$database`, `v$instance`, `v$session`, `v$parameter` and `dba_tablespace_usage_metrics` (e.g. `GRANT SELECT_CATALOG_ROLE TO <user>;`).

## Sample output
```
DATABASE HEALTH CHECK - ORCL (orcl)
Generated : 2026-11-30 07:00:01 on dbhost
Status    : OPEN    Up since: 2026-11-20 03:12

SESSIONS
  Total user sessions : 42 / 472 (8.9%)
  Active sessions     : 5

TABLESPACE USAGE
  Tablespace             Used MB    Total MB  Used %  Flag
  USERS                    812.0      1024.0    79.3  OK
  SYSTEM                   780.5       900.0    86.7  WARNING

SUMMARY: 1 tablespace(s) need attention.
```

## Notes
- Failures are logged to `health_check.log`.
- Keep `config.ini` private (contains passwords); restrict file permissions, e.g. `chmod 600 config.ini`.
