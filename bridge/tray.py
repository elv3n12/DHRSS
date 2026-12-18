"""Icône de session, menu natif, démarrage facultatif pour le seul compte actif."""
import os
from pathlib import Path
import plistlib
import sys

WINDOWS = sys.platform == "win32"
LABEL = "io.github.elv3n12.dhrss"
ROOT = Path(sys._MEIPASS) if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
VERSION = (ROOT / "VERSION").read_text(encoding="ascii").strip().replace("-beta.", " beta ")


def startup_file():
    if WINDOWS:
        return Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Startup/DHRSS.lnk"
    return Path.home() / "Library/LaunchAgents" / (LABEL + ".plist")


def login(enable):
    """Appelé uniquement après une action explicite dans le menu."""
    target = startup_file()
    if not enable:
        target.unlink(missing_ok=True)
        return
    if not getattr(sys, "frozen", False):
        raise ValueError("Install the desktop app to use this option.")
    exe = Path(sys.executable).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    if WINDOWS:
        import win32com.client
        shortcut = win32com.client.Dispatch("WScript.Shell").CreateShortcut(str(target))
        shortcut.TargetPath = str(exe)
        shortcut.Arguments = "--background"
        shortcut.WorkingDirectory = str(exe.parent)
        shortcut.Save()
    else:
        if "/AppTranslocation/" in str(exe):
            raise ValueError("Move DHRSS to Applications before enabling this option.")
        data = dict(Label=LABEL, ProgramArguments=[str(exe), "--background"],
                    RunAtLoad=True, LimitLoadToSessionType="Aqua")
        with target.open("xb") as file:
            plistlib.dump(data, file)


class Menu:
    def __init__(self, events):
        self.events = events
        self.active = False
        self.message = "DHRSS"
        self.auto = startup_file().exists()

    def labels(self):
        return [self.message[:65], "Activate Service  ·  " + ("ON" if self.active else "OFF"),
                "Preferences…", "Live Monitor…", "Launch at Login", f"About DHRSS · {VERSION}", "Quit DHRSS"]

    def choose(self, index):
        self.events.put(("action", index))


class MacMenu(Menu):
    def __init__(self, events):
        super().__init__(events)
        import AppKit as kit
        self.kit = kit

        class DHRSSMenuTarget(kit.NSObject):
            def choose_(target, sender):
                self.choose(sender.tag())

        self.target = DHRSSMenuTarget.alloc().init()
        self.bar = kit.NSStatusBar.systemStatusBar()
        self.item = self.bar.statusItemWithLength_(kit.NSSquareStatusItemLength)
        button = self.item.button()
        button.setTitle_("")
        image = None
        if hasattr(kit.NSImage, "imageWithSystemSymbolName_accessibilityDescription_"):
            image = kit.NSImage.imageWithSystemSymbolName_accessibilityDescription_("waveform", "DHRSS")
        if not image:
            image = kit.NSApplication.sharedApplication().applicationIconImage().copy()
            image.setSize_((18, 18))
        button.setImage_(image)
        button.setImagePosition_(kit.NSImageOnly)
        button.setAccessibilityLabel_("DHRSS")
        menu = kit.NSMenu.alloc().init()
        menu.setAutoenablesItems_(False)
        self.items = []
        for i, label in enumerate(self.labels()):
            if i in (1, 4, 6):
                menu.addItem_(kit.NSMenuItem.separatorItem())
            row = menu.addItemWithTitle_action_keyEquivalent_(label, "choose:", "")
            row.setTarget_(self.target)
            row.setTag_(i)
            row.setEnabled_(i > 0)
            self.items.append(row)
        self.item.setMenu_(menu)
        self.update(False, self.message)

    def update(self, active, status):
        self.active, self.message = active, status
        for row, label in zip(self.items, self.labels()):
            row.setTitle_(label)
        self.items[1].setState_(int(self.active))
        self.items[4].setState_(int(self.auto))
        self.item.button().setToolTip_(status)

    def focus(self):
        self.kit.NSApplication.sharedApplication().activateIgnoringOtherApps_(True)

    def close(self):
        self.bar.removeStatusItem_(self.item)


class WindowsMenu(Menu):
    def __init__(self, events):
        super().__init__(events)
        import win32api
        import win32con as con
        import win32gui as gui
        self.gui, self.con = gui, con
        self.message_id = con.WM_APP + 12
        self.restart = gui.RegisterWindowMessage("TaskbarCreated")
        cls = gui.WNDCLASS()
        cls.lpszClassName = "DHRSSMenu"
        cls.hInstance = win32api.GetModuleHandle(None)
        cls.lpfnWndProc = {self.message_id: self.clicked, self.restart: self.show}
        atom = gui.RegisterClass(cls)
        self.hwnd = gui.CreateWindow(atom, "DHRSS", 0, 0, 0, 0, 0, 0, 0, cls.hInstance, None)
        self.icon = gui.ExtractIconEx(sys.executable, 0, 1)[1]
        self.icon = self.icon[0] if self.icon else gui.LoadIcon(0, con.IDI_APPLICATION)
        self.show()

    def show(self, *args):
        gui = self.gui
        gui.Shell_NotifyIcon(gui.NIM_ADD, (self.hwnd, 1, gui.NIF_ICON | gui.NIF_MESSAGE | gui.NIF_TIP,
                                           self.message_id, self.icon, "DHRSS"))
        return 0

    def clicked(self, hwnd, message, wparam, action):
        g, c = self.gui, self.con
        if action in (c.WM_LBUTTONUP, c.WM_RBUTTONUP):
            menu = g.CreatePopupMenu()
            try:
                for i, label in enumerate(self.labels()):
                    flags = c.MF_GRAYED if not i else c.MF_STRING
                    if (i == 1 and self.active) or (i == 4 and self.auto):
                        flags |= c.MF_CHECKED
                    g.AppendMenu(menu, flags, i, label)
                x, y = g.GetCursorPos()
                g.SetForegroundWindow(hwnd)
                index = g.TrackPopupMenu(menu, c.TPM_RETURNCMD | c.TPM_RIGHTBUTTON, x, y, 0, hwnd, None)
                if index:
                    self.choose(index)
                g.PostMessage(hwnd, c.WM_NULL, 0, 0)
            finally:
                g.DestroyMenu(menu)
        return 0

    def update(self, active, status):
        self.active, self.message = active, status
        g = self.gui
        g.Shell_NotifyIcon(g.NIM_MODIFY, (self.hwnd, 1, g.NIF_TIP, 0, 0, ("DHRSS · " + status)[:60]))

    def focus(self):
        pass

    def close(self):
        self.gui.Shell_NotifyIcon(self.gui.NIM_DELETE, (self.hwnd, 1))
        self.gui.DestroyWindow(self.hwnd)


Tray = WindowsMenu if WINDOWS else MacMenu
