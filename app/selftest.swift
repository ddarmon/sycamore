// Compiled instead of window.swift for tests/app.sh: a window off the screen that takes key events without being in front, and a script of them.
import Cocoa
import WebKit

var page: App { NSApp.delegate as! App }
let patience = Double(env["PATIENCE"] ?? "") ?? 1      // PATIENCE=3 waits three times as long for a slow computer

class Hidden: NSWindow {
    override var isKeyWindow: Bool { true }
    override var isMainWindow: Bool { true }
    override func constrainFrameRect(_ r: NSRect, to s: NSScreen?) -> NSRect { r }
}

class Application: NSApplication {
    override func finishLaunching() {      // macOS says at this moment which file was double-clicked. Here that is the first argument
        if CommandLine.arguments.count > 1 { page.application(self, open: [URL(fileURLWithPath: CommandLine.arguments[1])]) }
        super.finishLaunching()
    }
    // Menu commands without a target go to the hidden window, as they go to the window in front
    override func sendAction(_ a: Selector, to t: Any?, from s: Any?) -> Bool { t == nil ? page.window.firstResponder?.tryToPerform(a, with: s) ?? false : super.sendAction(a, to: t, from: s) }
    override func target(forAction a: Selector, to t: Any?, from s: Any?) -> Any? { t ?? page.window.firstResponder }
}

extension App {
    func makeWindow(_ r: NSRect) -> NSWindow { Hidden(contentRect: r.offsetBy(dx: -9000, dy: -9000), styleMask: [.titled, .closable, .resizable], backing: .buffered, defer: false) }
    func present() {
        NSApp.setActivationPolicy(.accessory)
        window.orderFrontRegardless()
        window.makeFirstResponder(web)
        Task { @MainActor in if env["SYCAMORE_FILES"] == nil { await self.script() } else { await self.files() } }
    }
    func front() {}

    // Started with a sheet outside the folder, as by a double-click. SYCAMORE_FILES is that folder
    func files() async {
        var bad = 0
        let away = URL(fileURLWithPath: env["SYCAMORE_FILES"]!), inside = URL(fileURLWithPath: env["SYCAMORE_DIR"]!)
        func ok(_ n: String, _ good: Bool, _ got: String = "") { bad += good ? 0 : 1; print(good ? "ok  " : "FAIL", n, good ? "" : got); fflush(stdout) }
        func shows(_ n: String) async -> Bool { await until("window.sheet?.name.split('/').pop() === '\(n)' && document.body.dataset.page === 'sheet' && sheet.last != null") }
        func has(_ u: URL, _ s: String) -> Bool { ((try? String(contentsOf: u, encoding: .utf8)) ?? "").contains(s) }
        let first = away.appendingPathComponent("50% of β, #1.sycamore"), second = inside.appendingPathComponent("In the folder.sycamore"), third = away.appendingPathComponent("v1.2.sycamore")
        ok("a double-click starts Sycamore with that sheet", await shows("50% of β, #1"), await get("[window.sheet?.name, document.querySelector('#status').textContent]")); ok("its name is on the window", window.title == "50% of β, #1", window.title)
        try? await Task.sleep(nanoseconds: 500_000_000)
        await key("\u{1b}", 53); await type("b"); await key("\r", 36); await type("11+x"); _ = await until("sheet.cells.some(c => sheet.view.get(c.id).field?.value === '11+x')")          // not saved yet when the next sheet is opened
        application(NSApp, open: [second]); ok("another one while it runs", await shows("In the folder"), await get("sheet.name")); ok("the first was saved where it is", has(first, "11+x"), (try? String(contentsOf: first, encoding: .utf8)) ?? "no file")
        ok("a sheet in the folder goes by its name", await get("sheet.name") == "\"In the folder\"", await get("sheet.name"))
        application(NSApp, open: [third, first]); ok("the first of several", await shows("v1.2"), await get("sheet.name"))
        ok("and it says so", await asks()); window.attachedSheet.map { window.endSheet($0) }; try? await Task.sleep(nanoseconds: 600_000_000)
        await key("o", 31, .command); ok("the list has all three", await until("document.querySelectorAll('#library tbody a').length === 3 && document.querySelectorAll('.place').length === 2"), await get("[...document.querySelectorAll('#library tbody a')].map(a => a.dataset.name)")); await picture("list-files")
        application(NSApp, open: [third]); ok("from the list", await shows("v1.2"), await get("sheet.name")); try? await Task.sleep(nanoseconds: 500_000_000)
        await key("\u{1b}", 53); await type("b"); await key("\r", 36); await type("22+x")
        print(bad == 0 ? "ALL PASS" : "\(bad) FAILED"); print("server \(server?.processIdentifier ?? 0)"); fflush(stdout)
        NSApp.terminate(nil)
    }

    func key(_ s: String, _ code: UInt16 = 0, _ f: NSEvent.ModifierFlags = []) async {
        for t in [NSEvent.EventType.keyDown, .keyUp] {
            let e = NSEvent.keyEvent(with: t, location: .zero, modifierFlags: f, timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: window.windowNumber, context: nil, characters: s, charactersIgnoringModifiers: s, isARepeat: false, keyCode: code)!
            if t == .keyDown, f.contains(.command) { if !window.performKeyEquivalent(with: e) { _ = NSApp.mainMenu!.performKeyEquivalent(with: e) } } else { window.sendEvent(e) }
        }
        try? await Task.sleep(nanoseconds: 35_000_000)
    }
    func type(_ s: String) async {
        let codes: [Character: UInt16] = ["a": 0, "b": 11, "x": 7, "w": 13, "/": 44, "1": 18, "2": 19, "+": 24, "=": 24, "^": 22, " ": 49, "X": 7, "T": 17, "_": 27, "i": 34, "d": 2]
        for c in s { await key(String(c), codes[c] ?? 0, c.isUppercase || "+^_".contains(c) ? .shift : []) }
    }
    func get(_ s: String) async -> String { ((try? await web.callAsyncJavaScript("return JSON.stringify(await (\(s)))", arguments: [:], in: nil, contentWorld: .page)) as? String) ?? "nil" }
    func until(_ s: String, _ seconds: Double = 12) async -> Bool {
        let end = Date().addingTimeInterval(seconds * patience)
        while Date() < end { if await get(s) == "true" { return true }; try? await Task.sleep(nanoseconds: 60_000_000) }
        return false
    }
    func asks() async -> Bool {      // whether a question appears
        let end = Date().addingTimeInterval(8 * patience)
        while Date() < end { if window.attachedSheet != nil { return true }; try? await Task.sleep(nanoseconds: 60_000_000) }
        return false
    }
    func picture(_ name: String) async {
        guard let to = env["SYCAMORE_PICTURES"], let i = try? await web.takeSnapshot(configuration: nil), let t = i.tiffRepresentation, let p = NSBitmapImageRep(data: t)?.representation(using: .png, properties: [:]) else { return }
        try? p.write(to: URL(fileURLWithPath: "\(to)/\(name).png"))
    }

    func script() async {
        var bad = 0
        let board = NSPasteboard.general, held = (board.pasteboardItems ?? []).map { i in i.types.compactMap { t in i.data(forType: t).map { (t, $0) } } }      // the whole clipboard, to put it back
        func ok(_ n: String, _ good: Bool, _ got: String = "") { bad += good ? 0 : 1; print(good ? "ok  " : "FAIL", n, good ? "" : got); fflush(stdout) }
        ok("the server starts and the list appears", await until("document.body.dataset.page === 'library'", 25)); _ = await until("document.querySelectorAll('#library tbody a').length > 0", 3)
        await picture("list")
        ok("the window has the name of the page", window.title == "Sycamore", window.title)
        await key("n", 45, .command)
        ok("Command N makes a sheet", await until("sheet.name === 'Sheet 1' && document.activeElement?.tagName === 'MATH-FIELD'"), await get("[sheet.name, document.activeElement?.tagName]"))
        let line = "sheet.view.get(sheet.cells[%].id).field.value"
        func l(_ i: Int) -> String { line.replacingOccurrences(of: "%", with: "\(i)") }
        await type("1/2+x"); await key("\r", 36)
        let half = await get(l(0)); ok("a fraction as it is typed", ["\"\\\\frac{1}{2}+x\"", "\"\\\\frac12+x\""].contains(half), half)
        ok("and its value", await until("sheet.view.get(sheet.cells[0].id).res?.parts?.[0]?.tex?.length > 0"), await get("sheet.view.get(sheet.cells[0].id).res"))
        await key("b", 11, .command); await type("w"); await type("^T "); await key("b", 11, .command); await type("x")
        _ = await until(l(1) + ".includes('mathbf{x')")      // a slow computer shows the letters later
        ok("Command B makes the next letter bold", await get(l(1)).contains("mathbf{w"), await get(l(1))); ok("and only that one", await get("sheet.cells.length === 2") == "true")
        let before = await get(l(1)); await type("+a"); _ = await until(l(1) + ".endsWith('+a')"); let typed = await get(l(1)); await key("z", 6, .command); _ = await until("!" + l(1) + ".endsWith('+a')"); let undone = await get(l(1))
        ok("Command Z undoes", typed != before && undone != typed, undone)
        let clips = board.changeCount; await key("a", 0, .command); await key("c", 8, .command); for _ in 0..<100 where board.changeCount == clips { try? await Task.sleep(nanoseconds: 100_000_000) }
        await key("\r", 36); _ = await until("sheet.cells.length > 2"); await key("v", 9, .command)
        ok("a formula can be copied and pasted", await until(l(2) + ".includes('mathbf{w')"), await get(l(2)))
        board.clearContents(); board.writeObjects(held.map { x in let i = NSPasteboardItem(); x.forEach { i.setData($0.1, forType: $0.0) }; return i })
        await key("\u{1b}", 53); await key("\u{7f}", 51); try? await Task.sleep(nanoseconds: 300_000_000)
        ok("Backspace in command mode stays on the sheet", await get("document.body.dataset.page") == "\"sheet\"")
        await type("b"); await key("\r", 36); await type("(a+b)^2=a^2+b^2"); await key("\r", 36, .control)
        ok("a claim gets its verdict", await until("[...document.querySelectorAll('.check')].some(x => x.textContent.includes('Not always true'))"), await get("[...document.querySelectorAll('.check')].map(x => x.textContent)"))
        await picture("sheet")
        await type("b"); await key("\r", 36); await key("l", 37, .command); _ = await asks()
        func inside(_ v: NSView) -> [NSView] { [v] + v.subviews.flatMap(inside) }
        let asks = window.attachedSheet.map { inside($0.contentView!) } ?? []; ok("Command L asks for a number", !asks.isEmpty)
        (asks.first { ($0 as? NSTextField)?.isEditable == true } as? NSTextField)?.stringValue = "1"; (asks.first { ($0 as? NSButton)?.title == "OK" } as? NSButton)?.performClick(nil); try? await Task.sleep(nanoseconds: 600_000_000)
        ok("and inserts that result", await until("sheet.cells.some(c => sheet.view.get(c.id).field?.value.includes('htmlData{ref='))"), await get("sheet.cells.map(c => c.latex)")); await key("\u{1b}", 53)
        let z = web.pageZoom; larger(); ok("Larger", web.pageZoom > z); actual()
        await key("o", 31, .command); ok("Command O goes back to the list", await until("document.body.dataset.page === 'library' && document.querySelector('#library tbody a')?.dataset.name === 'Sheet 1'"), await get("document.body.dataset.page"))
        await key("\r", 36); ok("Return opens the last sheet", await until("sheet.name === 'Sheet 1' && sheet.cells.length > 3"), await get("[sheet.name, sheet.cells.length]")); ok("its name is on the window", window.title == "Sheet 1", window.title)
        try? await Task.sleep(nanoseconds: 500_000_000)
        if let p = server {
            let old = p.processIdentifier; started = .distantPast; kill(old, SIGKILL); _ = await get("sheet.evaluate()")
            for _ in 0..<200 where server == nil || server!.processIdentifier == old || !server!.isRunning { try? await Task.sleep(nanoseconds: 100_000_000) }
            ok("a server that crashes is started again", server != nil && server!.processIdentifier != old && server!.isRunning)
        } else { ok("the app started the server", false) }
        ok("and the page goes on with it", await until("!/not running|Working/.test(document.querySelector('#status').textContent)", 40), await get("[document.querySelector('#status').textContent, sheet.cells.map(c => [c.latex, sheet.view.get(c.id).res?.parts?.length ?? null])]"))
        if let to = env["SYCAMORE_PICTURES"] {
            let info = NSPrintInfo(dictionary: [.jobDisposition: NSPrintInfo.JobDisposition.save, .jobSavingURL: URL(fileURLWithPath: "\(to)/print.pdf")]); info.horizontalPagination = .fit
            let op = web.printOperation(with: info); op.view?.frame = web.bounds; op.showsPrintPanel = false; op.showsProgressPanel = false; op.runModal(for: window, delegate: nil, didRun: nil, contextInfo: nil)
            try? await Task.sleep(nanoseconds: 1_500_000_000)
        }
        await key("\u{1b}", 53); await type("b"); await key("\r", 36); await type("77+x")                 // not run and not saved yet: quitting must save it
        print(bad == 0 ? "ALL PASS" : "\(bad) FAILED"); print("server \(server?.processIdentifier ?? 0)"); fflush(stdout)
        NSApp.terminate(nil)
    }
}
