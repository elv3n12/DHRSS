"""Mac preferences. AppKit owns the controls and the shared controller owns playback."""
import webbrowser

import AppKit as A
import objc

from profiles import LABELS

WIDTH = 468
TITLE = "DHRSS   ·   Preferences"
GUIDE = "https://github.com/elv3n12/DHRSS#quick-start"
KEY = "https://developer.spotify.com/dashboard/soloist"
DOWNLOADS = "https://developer.spotify.com/personal/documentation/soloist/reference/downloads-and-updates"


def frame(x, y, w, h):
    return A.NSMakeRect(x, y, w, h)


class DHRSSPreferenceWindow(A.NSWindow):
    def performKeyEquivalent_(self, event):
        # The menu bar belongs to the status app. Route editing shortcuts to the field editor.
        if event.modifierFlags() & A.NSEventModifierFlagCommand:
            key = event.charactersIgnoringModifiers()
            editor = self.firstResponder()
            action = {"a": "selectAll:", "v": "paste:", "x": "cut:", "c": "copy:"}.get(key)
            if action and isinstance(editor, A.NSTextView) and editor.isFieldEditor():
                return A.NSApp.sendAction_to_from_(action, editor, self)
            if key == "w":
                self.performClose_(None)
                return True
        return objc.super(DHRSSPreferenceWindow, self).performKeyEquivalent_(event)


class DHRSSSurface(A.NSVisualEffectView):
    def isFlipped(self):
        return True


class DHRSSActions(A.NSObject):
    # AppKit can call us while Tcl_DoOneEvent holds Tk's non-recursive lock.
    # Even StringVar.get(), set() and root.after() can deadlock here. Only touch
    # native controls and post work to the same queue as the status bar menu.
    def perform_(self, sender):
        ui = self.panel
        ui.post(ui.actions[sender.tag()])

    def controlTextDidChange_(self, notification):
        ui = self.panel
        if notification.object() in (ui.name, ui.address):
            ui.post(ui.sync_text)

    def windowWillClose_(self, notification):
        ui = self.panel
        ui.key.setStringValue_("")
        ui.post(ui.clear_key)


class Preferences:
    def __init__(self, owner):
        self.owner = owner
        self.actions = []
        self.target = DHRSSActions.alloc().init()
        self.target.panel = self
        self.previous = None
        self.height = 0
        self.editing_ip = False
        style = (A.NSWindowStyleMaskTitled | A.NSWindowStyleMaskClosable |
                 A.NSWindowStyleMaskMiniaturizable | A.NSWindowStyleMaskFullSizeContentView)
        win = self.window = DHRSSPreferenceWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            frame(0, 0, WIDTH, 410), style, A.NSBackingStoreBuffered, False)
        win.setReleasedWhenClosed_(False)
        win.setTitle_(TITLE)
        win.setTitleVisibility_(A.NSWindowTitleHidden)
        win.setTitlebarAppearsTransparent_(True)
        win.setMovableByWindowBackground_(True)
        win.setDelegate_(self.target)
        win.setOpaque_(False)
        win.setBackgroundColor_(A.NSColor.clearColor())
        win.setAppearance_(A.NSAppearance.appearanceNamed_(A.NSAppearanceNameDarkAqua))
        glass = self.glass = DHRSSSurface.alloc().initWithFrame_(frame(0, 0, WIDTH, 410))
        glass.setMaterial_(A.NSVisualEffectMaterialHUDWindow)
        glass.setBlendingMode_(A.NSVisualEffectBlendingModeBehindWindow)
        glass.setState_(A.NSVisualEffectStateActive)
        win.setContentView_(glass)
        self.white = A.NSColor.whiteColor()
        self.blue = A.NSColor.colorWithSRGBRed_green_blue_alpha_(0.42, 0.73, 1, 1)
        self.light = self.white.colorWithAlphaComponent_(0.73)
        shade = self.shape(0)
        shade.setFrame_(glass.bounds())
        shade.setAutoresizingMask_(A.NSViewWidthSizable | A.NSViewHeightSizable)
        shade.setFillColor_(A.NSColor.colorWithSRGBRed_green_blue_alpha_(0.048, 0.057, 0.095, 0.63))
        self.groups = [self.shape(14) for _ in range(3)]
        self.rules = [self.shape(0) for _ in range(5)]
        for rule in self.rules:
            rule.setFillColor_(self.white.colorWithAlphaComponent_(0.105))
        self.icon = self.shape(12)
        self.icon.setFillColor_(A.NSColor.systemBlueColor())
        self.symbol("waveform", "DHRSS", 30, 48, 29, self.white)
        self.heading = self.text("DHRSS", 20, A.NSFontWeightBold)
        self.status = self.text("", 12, color=self.light)
        self.status.setLineBreakMode_(A.NSLineBreakByWordWrapping)
        self.status.setMaximumNumberOfLines_(2)
        self.service_row = self.label("Activate Service", "power")
        self.service_text = self.text("OFF", 11, A.NSFontWeightSemibold, self.light)
        self.service_text.setAlignment_(A.NSTextAlignmentRight)
        self.play = self.switch("Activate Service", self.toggle)
        self.output = self.label("Network player", "hifispeaker.2")
        self.player = A.NSPopUpButton.alloc().initWithFrame_pullsDown_(frame(0, 0, 210, 26), False)
        self.bind(self.player, self.select)
        self.player.setAccessibilityLabel_("Network player")
        self.current_player = self.text("", 13, color=self.white)
        self.current_player.setAlignment_(A.NSTextAlignmentRight)
        self.current_player.setLineBreakMode_(A.NSLineBreakByTruncatingTail)
        self.address = self.field("Local IPv4 address")
        self.scan = self.button("", self.rescan, "arrow.clockwise", "Scan again")
        self.name_label = self.label("Device name in Spotify", "music.note")
        self.name = self.field("Device name in Spotify")
        self.name.setStringValue_(owner.name.get())
        self.key_label = self.label("Spotify Soloist Key", "key")
        self.key = self.field("Paste your key", secure=True)
        self.change = self.button("Change key", self.edit_key)
        self.get_key = self.button("Get key ↗", lambda: webbrowser.open(KEY))
        self.saved = self.text("Saved", 12, color=self.light)
        self.saved.setAlignment_(A.NSTextAlignmentRight)
        self.auto_label = self.label("Start playback from Spotify", "play.circle")
        self.autoplay = self.switch("Start playback from Spotify", self.set_options)
        self.covers_label = self.label("Update cover art and track info", "photo")
        self.covers = self.switch("Update cover art and track info", self.set_options)
        self.hint = self.text("", 12, color=self.light)
        self.hint.setMaximumNumberOfLines_(2)
        self.hint.setLineBreakMode_(A.NSLineBreakByWordWrapping)
        self.advanced = self.button("Advanced settings", owner.toggle_advanced)
        self.advanced.setImagePosition_(A.NSImageLeading)
        self.guide = self.button("Setup guide ↗", lambda: webbrowser.open(GUIDE))
        self.profile_label = self.text("Player profile", 13)
        self.profile = A.NSPopUpButton.alloc().initWithFrame_pullsDown_(frame(0, 0, 260, 26), False)
        self.profile.setAccessibilityLabel_("Player profile")
        self.bind(self.profile, self.set_profile)
        self.test = self.button("Check setup", lambda: owner.start(True))
        self.install = self.button("Import Soloist…", self.choose)
        self.download = self.button("Get Soloist ↗", lambda: webbrowser.open(DOWNLOADS))
        self.refresh()
        win.center()

    def post(self, callback):
        self.owner.events.put(("preferences", callback))

    def sync_text(self):
        # Read the latest edit once back in the controller. A burst of changes
        # only writes each distinct value once. Never queue the Soloist key.
        o = self.owner
        if o.active:
            return
        name = str(self.name.stringValue())
        if o.name.get() != name:
            o.name.set(name)
        if self.editing_ip:
            address = str(self.address.stringValue())
            if o.ip.get() != address:
                o.ip.set(address)

    def clear_key(self):
        self.owner.key.set("")

    def add(self, view):
        self.glass.addSubview_(view)
        return view

    def shape(self, radius):
        view = self.add(A.NSBox.alloc().initWithFrame_(frame(0, 0, 32, 32)))
        view.setBoxType_(A.NSBoxCustom)
        view.setTitlePosition_(A.NSNoTitle)
        view.setBorderType_(A.NSLineBorder if radius else A.NSNoBorder)
        view.setBorderWidth_(0.65 if radius else 0)
        view.setBorderColor_(self.white.colorWithAlphaComponent_(0.12))
        view.setCornerRadius_(radius)
        view.setFillColor_(self.white.colorWithAlphaComponent_(0.075))
        return view

    def text(self, value, size, weight=A.NSFontWeightRegular, color=None):
        label = self.add(A.NSTextField.labelWithString_(value))
        label.setFont_(A.NSFont.systemFontOfSize_weight_(size, weight))
        label.setTextColor_(color or self.white)
        return label

    def symbol(self, icon, name, x=0, y=0, size=17, color=None):
        img = A.NSImage.imageWithSystemSymbolName_accessibilityDescription_(icon, name)
        view = self.add(A.NSImageView.imageViewWithImage_(img))
        view.setImageScaling_(A.NSImageScaleProportionallyUpOrDown)
        view.setContentTintColor_(color or self.blue)
        view.setFrame_(frame(x, y, size, size))
        return view

    def label(self, title, icon):
        return self.symbol(icon, title), self.text(title, 13, A.NSFontWeightMedium)

    def bind(self, control, callback):
        control.setTarget_(self.target)
        control.setAction_("perform:")
        control.setTag_(len(self.actions))
        self.actions.append(callback)
        return self.add(control)

    def button(self, title, action, icon=None, hint=None):
        b = A.NSButton.buttonWithTitle_target_action_(title, None, None)
        b.setAccessibilityLabel_(hint or title)
        b.setToolTip_(hint or title)
        b.setFont_(A.NSFont.systemFontOfSize_weight_(12, A.NSFontWeightMedium))
        if icon:
            b.setImage_(A.NSImage.imageWithSystemSymbolName_accessibilityDescription_(icon, hint))
            b.setImagePosition_(A.NSImageOnly)
        b.setBordered_(False)
        b.setContentTintColor_(self.blue)
        return self.bind(b, action)

    def field(self, title, secure=False):
        cls = A.NSSecureTextField if secure else A.NSTextField
        f = self.add(cls.alloc().initWithFrame_(frame(0, 0, 180, 22)))
        f.setDelegate_(self.target)
        f.setAccessibilityLabel_(title)
        f.setPlaceholderString_(title)
        f.setFont_(A.NSFont.systemFontOfSize_(13))
        f.setBordered_(False)
        f.setBezeled_(False)
        f.setDrawsBackground_(False)
        f.setAlignment_(A.NSTextAlignmentRight)
        f.setTextColor_(self.white)
        f.cell().setUsesSingleLineMode_(True)
        f.cell().setScrollable_(True)
        return f

    def switch(self, title, callback):
        switch = A.NSSwitch.alloc().initWithFrame_(frame(0, 0, 40, 24))
        switch.setAccessibilityLabel_(title)
        return self.bind(switch, callback)

    def select(self):
        selected = self.player.indexOfSelectedItem()
        if selected < 0:
            return
        if selected == self.player.numberOfItems() - 1:
            self.editing_ip = True
            self.owner.ip.set("")
            self.address.setStringValue_("")
            self.refresh()
            self.window.makeFirstResponder_(self.address)
        else:
            self.editing_ip = False
            self.owner.ip.set(str(self.player.titleOfSelectedItem()))

    def rescan(self):
        self.editing_ip = False
        self.owner.scan()

    def edit_key(self):
        self.owner.edit_key()
        self.refresh()
        self.window.makeFirstResponder_(self.key)

    def set_profile(self):
        detected = self.owner.detected
        selected = str(self.profile.titleOfSelectedItem())
        if not self.owner.active and detected and selected in {LABELS[k] for k in detected.allowed}:
            self.owner.profile.set(selected)
            self.owner.changed()

    def set_options(self):
        self.owner.autoplay.set(bool(self.autoplay.state()))
        self.owner.covers.set(bool(self.covers.state()))
        self.owner.changed()

    def toggle(self):
        self.window.makeFirstResponder_(None)
        # Finalize the field editor even when activation follows the last
        # keystroke immediately, including activation from the menu bar.
        self.sync_text()
        try:
            if not self.owner.active:
                self.owner.key.set(str(self.key.stringValue()))
            self.owner.toggle()
            self.play.setState_(int(self.owner.service_on))
            if self.owner.active:
                self.key.setStringValue_("")
        finally:
            self.clear_key()

    def choose(self):
        panel = A.NSOpenPanel.openPanel()
        panel.setTitle_("Import Soloist for Linux ARM64")
        panel.setCanChooseDirectories_(False)
        panel.setAllowsMultipleSelection_(False)
        panel.setAllowedFileTypes_(["gz"])
        if panel.runModal() == A.NSModalResponseOK:
            self.owner.import_file(str(panel.URL().path()))

    def refresh(self):
        o = self.owner
        active, status = o.active, o.status.get()
        address = o.ip.get()
        key_field = bool(o.key_entry.grid_info())
        state = (active, status, tuple(o.players), address, o.pending, o.searching, key_field, o.expanded,
                 o.autoplay.get(), o.covers.get(), o.profile.get(), o.detected, o.hint.get(),
                 o.play.instate(["disabled"]), o.service_on, self.editing_ip)
        if state == self.previous:
            return
        self.previous = state
        brief = status.replace("Streaming  ·  Stereo WAV, 24-bit / 44.1 kHz", "Streaming  ·  24-bit / 44.1 kHz")
        self.status.setStringValue_(brief or ("Choose a player" if not address else "Ready"))
        self.status.setToolTip_(status)
        self.status.setTextColor_(self.blue if active else self.light)
        self.current_player.setStringValue_(address)
        self.current_player.setToolTip_(address)
        self.play.setState_(int(o.service_on))
        self.service_text.setStringValue_(o.service_label.get())
        self.service_text.setTextColor_(self.blue if o.service_on else self.light)
        self.play.setEnabled_(not o.play.instate(["disabled"]))
        choices = list(o.players)
        if not self.editing_ip and address and address not in choices:
            choices.insert(0, address)
        if not address:
            choices.insert(0, "Choose a player")
        choices.append("Enter IP address…")
        if list(self.player.itemTitles()) != choices:
            self.player.removeAllItems()
            self.player.addItemsWithTitles_(choices)
        self.player.selectItemAtIndex_(choices.index(address) if address in choices else 0)
        if not address:
            self.player.itemAtIndex_(0).setEnabled_(False)
        self.player.setHidden_(self.editing_ip)
        self.address.setHidden_(not self.editing_ip)
        self.scan.setEnabled_(not active and not o.searching)
        self.key.setHidden_(not key_field)
        self.get_key.setHidden_(not key_field)
        self.change.setHidden_(key_field)
        self.saved.setHidden_(key_field)
        self.name.setEditable_(not active)
        self.name.setTextColor_(self.light if active else self.white)
        self.address.setEditable_(not active)
        for widget in (self.key, self.change, self.profile, self.player, self.autoplay, self.covers):
            widget.setEnabled_(not active)
        self.test.setEnabled_(not o.check.instate(["disabled"]))
        self.install.setEnabled_(not o.importer.instate(["disabled"]))
        self.autoplay.setState_(int(o.autoplay.get()))
        self.covers.setState_(int(o.covers.get()))
        values = [LABELS[k] for k in o.detected.allowed] if o.detected else []
        if list(self.profile.itemTitles()) != values:
            self.profile.removeAllItems()
            self.profile.addItemsWithTitles_(values)
        if values:
            self.profile.selectItemWithTitle_(o.profile.get())
        hint = o.hint.get()
        if active and not o.first and o.detected and o.choice().mode(o.detected) != "catalogue":
            hint = "Turn off the service to change your settings."
        self.hint.setStringValue_(hint)
        self.advanced.setImage_(A.NSImage.imageWithSystemSymbolName_accessibilityDescription_(
            "chevron.down" if o.expanded else "chevron.right", None))
        self.layout(key_field)

    def layout(self, key_field):
        o = self.owner
        auto, covers = bool(o.autoplay_btn.grid_info()), bool(o.covers_btn.grid_info())
        profile = o.expanded and bool(o.combo.grid_info())
        options = int(auto) + int(covers)
        detail = 42 if profile else 0
        advanced = 56 + detail if o.expanded else 0
        height = 390 + (options * 42 + 12 if options else 0) + advanced
        if height != self.height:
            rect = self.window.frame()
            rect.origin.y += rect.size.height - height
            rect.size.height = height
            self.window.setFrame_display_(rect, True)
            self.height = height

        def place(view, x, y, w, h, visible=True):
            view.setHidden_(not visible)
            if visible:
                view.setFrame_(frame(x, y, w, h))

        def row(label, y, visible=True):
            icon, name = label
            place(icon, 33, y+12, 18, 18, visible)
            place(name, 60, y+12, 245, 19, visible)

        place(self.icon, 22, 40, 45, 45)
        place(self.heading, 79, 38, 210, 26)
        place(self.status, 79, 65, WIDTH-105, 32)
        place(self.groups[0], 18, 108, WIDTH-36, 176)
        for i in range(3):
            place(self.rules[i], 60, 152+i*44, WIDTH-96, 1)
        row(self.service_row, 109)
        place(self.service_text, 337, 123, 46, 18)
        place(self.play, 394, 117, 41, 26)
        row(self.output, 153)
        locked = o.active
        place(self.current_player, 191, 166, 240, 21, locked)
        place(self.player, 187, 160, 218, 29, not self.editing_ip and not locked)
        place(self.address, 186, 165, 215, 22, self.editing_ip and not locked)
        place(self.scan, 407, 160, 33, 28, not locked)
        row(self.name_label, 197)
        place(self.name, 220, 210, 211, 21)
        row(self.key_label, 241)
        place(self.saved, 376 if locked else 283, 254, 55, 22, not key_field)
        place(self.change, 346, 249, 91, 28, not key_field and not locked)
        place(self.key, 201, 254, 151, 23, key_field)
        place(self.get_key, 354, 249, 85, 28, key_field)
        y = 296
        place(self.groups[1], 18, y, WIDTH-36, 42*options, bool(options))
        row(self.auto_label, y, auto)
        place(self.autoplay, 394, y+8, 41, 26, auto)
        place(self.rules[3], 60, y+42, WIDTH-96, 1, covers)
        row(self.covers_label, y+42, covers)
        place(self.covers, 394, y+50, 41, 26, covers)
        y += (42*options + 12 if options else 0)
        place(self.hint, 26, y, WIDTH-52, 33)
        place(self.advanced, 15, y+36, 153, 27)
        place(self.guide, WIDTH-123, y+36, 104, 27)
        y += 71
        place(self.groups[2], 18, y, WIDTH-36, 48+detail, o.expanded)
        place(self.profile_label, 33, y+14, 102, 22, profile)
        place(self.profile, 149, y+7, 289, 29, profile)
        place(self.rules[4], 33, y+42, WIDTH-66, 1, profile)
        y += detail
        for button, x, w in ((self.test, 27, 119), (self.install, 163, 138), (self.download, 321, 114)):
            place(button, x, y+10, w, 28, o.expanded)

    def show(self):
        self.refresh()
        self.owner.tray.focus()
        self.window.makeKeyAndOrderFront_(None)
