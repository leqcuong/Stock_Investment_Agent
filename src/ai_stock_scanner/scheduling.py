"""Windows Task Scheduler support (ADR-005 item 3). The app only PRINTS the task definition; the owner registers it.

Task Scheduler is a nudge, not the logic: every trigger runs the same idempotent command (`ai-scanner run --auto`), which
decides from the exchange calendar and the run table whether there is anything to do. Three triggers:
  * daily 15:40 (machine local time; the machine clock must be Vietnam time, UTC+7),
  * at logon (catch-up after the machine was off),
  * on resume from sleep (Power-Troubleshooter event 1).
Runs only while you are logged on (InteractiveToken, no stored password); "run whether logged on or not" is refused.
Whether the resume trigger fires on this laptop's Modern Standby is untested (ADR-005 P6): logon plus the digest's
LATE label are the fallback.
A second, optional task (`schedule xml --task fundamentals`) reads financial statements weekly, Saturday 09:00;
`--task backtest` re-checks the filter after it, Saturday 11:00.
"""
from __future__ import annotations

import datetime as dt
import os
import subprocess
from pathlib import Path
from xml.sax.saxutils import escape

TASK_NAME = "AI Stock Scanner daily run"
FUNDAMENTALS_TASK = "AI Stock Scanner weekly statements"
BACKTEST_TASK = "AI Stock Scanner weekly backtest"
REMIND_TASK = "AI Stock Scanner session reminder"
SEND_TASK = "AI Stock Scanner alert resend"
RESUME_QUERY = ("<QueryList><Query Id=\"0\" Path=\"System\"><Select Path=\"System\">*[System[Provider[@Name='Microsoft-Windows-"
                "Power-Troubleshooter'] and EventID=1]]</Select></Query></QueryList>")


def _current_user() -> str:
    name, domain = os.environ.get("USERNAME", ""), os.environ.get("USERDOMAIN", "")
    return f"{domain}\\{name}" if domain else name


def task_xml(exe: Path, workdir: Path, *, config: Path | None = None, daily_at: dt.time = dt.time(15, 40),
             first_day: dt.date | None = None, user: str | None = None) -> str:
    user = user or _current_user()             # a logon trigger for ANY user needs administrator rights; this one does not
    start = dt.datetime.combine(first_day or dt.date.today(), daily_at).strftime("%Y-%m-%dT%H:%M:%S")
    triggers = f"""    <CalendarTrigger>
      <StartBoundary>{start}</StartBoundary>
      <Enabled>true</Enabled>
      <ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>
    </CalendarTrigger>
    <LogonTrigger><Enabled>true</Enabled><UserId>{escape(user)}</UserId></LogonTrigger>
    <EventTrigger>
      <Enabled>true</Enabled>
      <Subscription>{escape(RESUME_QUERY)}</Subscription>
    </EventTrigger>"""
    return _xml("Analyses holdings after the Vietnam close, writes the digest and a verified backup. Analysis only: it never "
                "places an order.", triggers, "run --auto --quiet", exe, workdir, config, "PT2H")


def fundamentals_task_xml(exe: Path, workdir: Path, *, config: Path | None = None, at: dt.time = dt.time(9, 0),
                          first_day: dt.date | None = None) -> str:
    """Weekly, Saturday morning (no session, no price refresh competing): `ai-scanner fundamentals` reads the statements
    that are due. A missed Saturday runs when the machine is next on (StartWhenAvailable)."""
    return _xml("Reads the quarterly financial statements of the names of interest through vnstock (your own key). Analysis "
                "only: it never places an order.", _saturday(at, first_day), "fundamentals", exe, workdir, config, "PT3H")


def backtest_task_xml(exe: Path, workdir: Path, *, config: Path | None = None, at: dt.time = dt.time(11, 0),
                      first_day: dt.date | None = None) -> str:
    """Weekly, Saturday 11:00 (spec v6 F21.1): replays the filter on the stored data and records whether it still works."""
    return _xml("Re-checks the stock filter on past sessions and records the result. It changes no setting and never places an order.",
                _saturday(at, first_day), "backtest run", exe, workdir, config, "PT1H")


def _saturday(at: dt.time, first_day: dt.date | None) -> str:
    day = first_day or dt.date.today()
    day += dt.timedelta(days=(5 - day.weekday()) % 7)
    return f"""    <CalendarTrigger>
      <StartBoundary>{dt.datetime.combine(day, at).strftime("%Y-%m-%dT%H:%M:%S")}</StartBoundary>
      <Enabled>true</Enabled>
      <ScheduleByWeek><WeeksInterval>1</WeeksInterval><DaysOfWeek><Saturday /></DaysOfWeek></ScheduleByWeek>
    </CalendarTrigger>"""


def _daily_triggers(times: tuple[dt.time, ...], first_day: dt.date | None) -> str:
    day = first_day or dt.date.today()
    return "\n".join(f"""    <CalendarTrigger>
      <StartBoundary>{dt.datetime.combine(day, t).strftime("%Y-%m-%dT%H:%M:%S")}</StartBoundary>
      <Enabled>true</Enabled>
      <ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>
    </CalendarTrigger>""" for t in times)


def remind_task_xml(exe: Path, workdir: Path, *, config: Path | None = None, first_day: dt.date | None = None) -> str:
    """Daily 15:00 (spec v4 F14): the command itself stays silent unless the price source's session is ending or over."""
    return _xml("Reminds you by phone when the price source's session has ended or is about to. It never places an order.",
                _daily_triggers((dt.time(15, 0),), first_day), "alerts remind", exe, workdir, config, "PT5M")


def send_task_xml(exe: Path, workdir: Path, *, config: Path | None = None, first_day: dt.date | None = None) -> str:
    """Daily 16:30 and 20:00 (spec v4 F12.6): retries messages that could not be sent; nothing waiting = no message."""
    return _xml("Sends alert messages that are still waiting. It analyses nothing and never places an order.",
                _daily_triggers((dt.time(16, 30), dt.time(20, 0)), first_day), "alerts send", exe, workdir, config, "PT5M")


def _xml(description: str, triggers: str, args: str, exe: Path, workdir: Path, config: Path | None, limit: str) -> str:
    args += f' --config "{config}"' if config else ""
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>{escape(description)}</Description>
  </RegistrationInfo>
  <Triggers>
{triggers}
  </Triggers>
  <Principals>
    <Principal id="Author">
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>{limit}</ExecutionTimeLimit>
    <Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{escape(str(exe))}</Command>
      <Arguments>{escape(args)}</Arguments>
      <WorkingDirectory>{escape(str(workdir))}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""


def write_task_file(xml: str, path: Path) -> None:
    """schtasks /XML wants UTF-16 with a byte-order mark."""
    path.write_bytes(b"\xff\xfe" + xml.encode("utf-16-le"))


def clock_warning(now: dt.datetime | None = None) -> str | None:
    off = (now or dt.datetime.now().astimezone()).utcoffset()
    if off != dt.timedelta(hours=7):
        return (f"This machine's clock is UTC{off.total_seconds() / 3600:+g}, not Vietnam time (UTC+7). The 15:40 trigger uses "
                "the machine's local time, so it would fire at the wrong hour. Fix the time zone, or edit StartBoundary.")
    return None


def task_status(run=subprocess.run, name: str = TASK_NAME) -> tuple[bool, str]:
    """(registered, detail) from a read-only `schtasks /Query`. Registering is left to the owner."""
    try:
        r = run(["schtasks", "/Query", "/TN", name, "/FO", "LIST"], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"could not query the scheduler ({type(exc).__name__})"
    return (r.returncode == 0), ("registered" if r.returncode == 0 else "not registered")
