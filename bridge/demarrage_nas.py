#!/usr/bin/env python3
"""Démarrage idempotent depuis le Planificateur de tâches DSM, compte du propriétaire."""
import os
from pathlib import Path
import resource
import subprocess as sp
import sys
import time

from service import BASE, STATE, command, private_dir, running


def ready():
    if not running():
        return False
    info = sp.run(command("soloist", "ctl", "status", "-D", str(STATE)),
                  stdout=sp.DEVNULL, stderr=sp.DEVNULL, timeout=5)
    return info.returncode == 0


def boot():
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    if os.geteuid() == 0 or os.getuid() != BASE.stat().st_uid:
        sys.exit("In DSM, select the account that owns the Soloist folder.")
    private_dir(BASE)
    private_dir(STATE)
    os.chdir(BASE)
    with (BASE / "demarrage.log").open("w") as log:
        print(time.strftime("%Y-%m-%d %H:%M:%S"), "DSM startup", flush=True, file=log)
        for attempt in range(1, 21):
            try:
                if not running():
                    print("Attempt", attempt, file=log, flush=True)
                    sp.run([sys.executable, str(BASE / "service.py"), "demarrer"],
                           stdin=sp.DEVNULL, stdout=log, stderr=log, timeout=22)
                    time.sleep(2)
                if ready():
                    print(time.strftime("%H:%M:%S"), "Soloist ready", running(), file=log)
                    return
            except (OSError, sp.SubprocessError) as error:
                print(type(error).__name__, file=log, flush=True)
            time.sleep(6)
    sys.exit("Could not confirm Soloist startup.")


if __name__ == "__main__":
    boot()
