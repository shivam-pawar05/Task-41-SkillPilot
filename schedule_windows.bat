@echo off
REM Windows Task Scheduler - run once as Administrator to create the daily task (07:00)
REM Edit the paths below to match your installation.

schtasks /Create /TN "DB Daily Health Check" /TR "python C:\db_health_check\health_check.py" /SC DAILY /ST 07:00 /F

REM Run now to test:   schtasks /Run /TN "DB Daily Health Check"
REM Remove the task:   schtasks /Delete /TN "DB Daily Health Check" /F
