// Sycamore.app: starts the server if it is not running, shows it in a window of its own, and stops it again on quitting.
import Cocoa
import WebKit

let env = ProcessInfo.processInfo.environment
let root = URL(fileURLWithPath: Bundle.main.object(forInfoDictionaryKey: "SycamoreRoot") as? String ?? FileManager.default.currentDirectoryPath)
let port = Int(env["SYCAMORE_PORT"] ?? "") ?? 7431
let home = URL(string: "http://127.0.0.1:\(port)/")!
let log = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Logs/Sycamore.log")

class App: NSObject, NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate, WKUIDelegate {
    var window: NSWindow!, web: WKWebView!, note: NSTextField!, title: NSKeyValueObservation?
    var server: Process?, started = Date.distantPast, quitting = false
    var wanted: String?                                   // the path of a sheet to show, without its ending

    func applicationDidFinishLaunching(_ n: Notification) {
        web = WKWebView(frame: NSRect(x: 0, y: 0, width: 1180, height: 860))
        web.navigationDelegate = self
        web.uiDelegate = self
        web.allowsBackForwardNavigationGestures = true
        web.pageZoom = UserDefaults.standard.object(forKey: "zoom") as? Double ?? 1
        web.isHidden = true
        note = NSTextField(wrappingLabelWithString: "")
        note.alignment = .center
        note.textColor = .secondaryLabelColor
        note.font = .systemFont(ofSize: 15)
        window = makeWindow(web.frame)
        window.title = "Sycamore"
        window.minSize = NSSize(width: 560, height: 400)
        window.delegate = self
        window.isReleasedWhenClosed = false
        window.tabbingMode = .disallowed
        let box = NSView(frame: web.frame)
        web.autoresizingMask = [.width, .height]
        note.frame = NSRect(x: 40, y: box.bounds.midY - 60, width: box.bounds.width - 80, height: 120)
        note.autoresizingMask = [.width, .minYMargin, .maxYMargin]
        box.addSubview(note)
        box.addSubview(web)
        window.contentView = box
        title = web.observe(\.title) { [weak self] web, _ in
            self?.window.title = (web.title ?? "").replacingOccurrences(of: " - Sycamore", with: "").nonEmpty ?? "Sycamore"
        }
        NSApp.mainMenu = menu()
        present()
        connect()
    }

    // ---- a sheet that was double-clicked or dropped on the icon. When that also starts Sycamore, this comes before applicationDidFinishLaunching
    func application(_ a: NSApplication, open urls: [URL]) {
        guard let u = urls.first(where: { $0.isFileURL }) else { return }
        wanted = u.deletingPathExtension().path
        guard web != nil else { return }
        front()
        if web.url != nil { show() }
        if urls.count > 1 { ask("Sycamore shows one sheet at a time.\n\nOnly \(u.deletingPathExtension().lastPathComponent) was opened.", ["OK"]) { _ in } }
    }

    func show() {
        guard let name = wanted else { return }
        wanted = nil
        web.callAsyncJavaScript("while (!window.sheet) await new Promise(r => setTimeout(r, 40)); await sheet.open(name)", arguments: ["name": name], in: nil, in: .page)
    }

    func load() {                                         // the list, or at once the sheet that was double-clicked
        var u = URLComponents(url: home, resolvingAgainstBaseURL: false)!
        u.fragment = wanted
        wanted = nil
        web.load(URLRequest(url: u.url!))
    }

    // ---- the server
    enum Answer { case ours, other, none }

    func look(_ done: @escaping (Answer) -> Void) {
        var r = URLRequest(url: home, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 3)
        r.httpMethod = "GET"
        URLSession.shared.dataTask(with: r) { data, response, error in
            let ours = data.flatMap { String(data: $0, encoding: .utf8) }?.contains("<title>Sycamore</title>") ?? false
            let none = (error as? URLError)?.code == .cannotConnectToHost
            DispatchQueue.main.async { done(ours ? .ours : none ? .none : .other) }
        }.resume()
    }

    func connect() {
        look { [self] answer in
            switch answer {
            case .ours: load()
            case .none: start()
            case .other: fail("Another program is using port \(port), so Sycamore cannot start.", "Quit that program, then open Sycamore again.")
            }
        }
    }

    func start() {
        let p = Process()
        started = Date()
        p.executableURL = root.appendingPathComponent(".venv/bin/python")
        p.arguments = ["-m", "sycamore"]
        p.currentDirectoryURL = root
        p.environment = env.merging(["SYCAMORE_PARENT": "\(getpid())", "SYCAMORE_PORT": "\(port)", "PYTHONDONTWRITEBYTECODE": "1"]) { $1 }
        FileManager.default.createFile(atPath: log.path, contents: nil)
        if let f = try? FileHandle(forWritingTo: log) { p.standardOutput = f; p.standardError = f }
        p.standardInput = FileHandle.nullDevice
        p.terminationHandler = { _ in DispatchQueue.main.async { self.stopped() } }
        server = p
        DispatchQueue.global().async {                    // macOS may ask about the Documents folder here, and this waits for the answer
            do { try p.run() } catch {
                DispatchQueue.main.async { self.server = nil; self.fail("The Sycamore server could not be started.", "\(error.localizedDescription)\n\n\(root.path) should contain .venv/bin/python. If it does not, run this there:\nuv sync --no-dev --frozen") }
            }
        }
        wait()
    }

    func wait() {
        guard server != nil, !quitting else { return }
        if Date().timeIntervalSince(started) > 4 { note.stringValue = "Starting…\n\nIf macOS asks whether Sycamore may use your Documents folder, choose Allow. Your sheets are there." }
        look { [self] answer in
            if answer == .ours { if web.url == nil { load() } } else { DispatchQueue.main.asyncAfter(deadline: .now() + 0.15) { self.wait() } }
        }
    }

    func stopped() {
        guard !quitting, server != nil else { return }
        server = nil
        if Date().timeIntervalSince(started) > 10 { return start() }      // the page notices the new server by itself
        let said = (try? String(contentsOf: log, encoding: .utf8))?.split(separator: "\n").suffix(4).joined(separator: "\n") ?? ""
        let denied = said.contains("Operation not permitted")
        fail("The Sycamore server stopped right after it started.", denied ? "macOS does not let Sycamore use your Documents folder. Allow it in System Settings, under Privacy & Security, Files & Folders, then open Sycamore again." : said + "\n\nThe full message is in \(log.path).")
    }

    func fail(_ what: String, _ why: String) {
        let a = NSAlert()
        a.messageText = what
        a.informativeText = why
        a.addButton(withTitle: "Quit")
        a.runModal()
        quitting = true
        NSApp.terminate(nil)
    }

    // ---- quitting: what was typed last is saved first
    func applicationShouldTerminateAfterLastWindowClosed(_ a: NSApplication) -> Bool { true }
    func windowShouldClose(_ w: NSWindow) -> Bool { NSApp.terminate(nil); return false }
    func applicationSupportsSecureRestorableState(_ a: NSApplication) -> Bool { true }

    func applicationShouldTerminate(_ a: NSApplication) -> NSApplication.TerminateReply {
        if quitting || web.url == nil || web.isHidden { return .terminateNow }
        var answered = false
        let finish = { (saved: Bool) in
            if answered { return }
            answered = true
            if !saved {
                let q = NSAlert()
                q.messageText = "This sheet could not be saved."
                q.informativeText = "If you quit now, your last changes are lost."
                q.addButton(withTitle: "Do Not Quit")
                q.addButton(withTitle: "Quit Anyway")
                if q.runModal() == .alertFirstButtonReturn { return NSApp.reply(toApplicationShouldTerminate: false) }
            }
            self.quitting = true
            NSApp.reply(toApplicationShouldTerminate: true)
        }
        web.callAsyncJavaScript("return await sheet.save()", in: nil, in: .page) { r in
            if case .success(let v) = r { finish(v as? Bool ?? false) } else { finish(false) }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 8) { finish(false) }
        return .terminateLater
    }

    func applicationWillTerminate(_ n: Notification) {
        quitting = true
        if let p = server, p.isRunning { p.terminate(); p.waitUntilExit() }
    }

    // ---- the page
    func webView(_ w: WKWebView, didFinish n: WKNavigation!) {
        if web.isHidden { web.isHidden = false; window.makeFirstResponder(web) }
    }
    func webViewWebContentProcessDidTerminate(_ w: WKWebView) { w.reload() }
    func webView(_ w: WKWebView, decidePolicyFor a: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let u = a.request.url, u.host != home.host || u.port != home.port else { return decisionHandler(.allow) }
        if a.navigationType == .linkActivated { NSWorkspace.shared.open(u) }
        decisionHandler(.cancel)
    }
    func ask(_ text: String, _ buttons: [String], field: NSTextField? = nil, _ done: @escaping (Bool) -> Void) {
        let a = NSAlert(), parts = text.components(separatedBy: "\n\n")
        a.messageText = parts[0]
        a.informativeText = parts.dropFirst().joined(separator: "\n\n")
        buttons.forEach { a.addButton(withTitle: $0) }
        a.accessoryView = field
        a.window.initialFirstResponder = field
        a.beginSheetModal(for: window) { done($0 == .alertFirstButtonReturn) }
    }
    func webView(_ w: WKWebView, runJavaScriptAlertPanelWithMessage m: String, initiatedByFrame f: WKFrameInfo, completionHandler done: @escaping () -> Void) { ask(m, ["OK"]) { _ in done() } }
    func webView(_ w: WKWebView, runJavaScriptConfirmPanelWithMessage m: String, initiatedByFrame f: WKFrameInfo, completionHandler done: @escaping (Bool) -> Void) { ask(m, ["OK", "Cancel"], done) }
    func webView(_ w: WKWebView, runJavaScriptTextInputPanelWithPrompt m: String, defaultText d: String?, initiatedByFrame f: WKFrameInfo, completionHandler done: @escaping (String?) -> Void) {
        let t = NSTextField(frame: NSRect(x: 0, y: 0, width: 220, height: 24))
        t.stringValue = d ?? ""
        ask(m, ["OK", "Cancel"], field: t) { done($0 ? t.stringValue : nil) }
    }

    // ---- the menus. The page sees Command keys first, so its own ones (B, L, S) keep working
    func js(_ s: String) { web.evaluateJavaScript(s + "; null") }
    @objc func newSheet() { js("sheet.fresh()") }
    @objc func allSheets() { js("sheet.library()") }
    @objc func saveSheet() { js("sheet.save()") }
    @objc func help() { js("document.querySelector('#keys').open || document.querySelector('#keys').showModal()") }
    @objc func reload() { web.callAsyncJavaScript("return await sheet.save()", in: nil, in: .page) { _ in self.web.reload() } }
    @objc func folder() { NSWorkspace.shared.open(env["SYCAMORE_DIR"].map { URL(fileURLWithPath: $0) } ?? root.appendingPathComponent("sheets")) }
    func zoom(_ z: Double) { web.pageZoom = min(3, max(0.5, z)); UserDefaults.standard.set(web.pageZoom, forKey: "zoom") }
    @objc func larger() { zoom(web.pageZoom * 1.1) }
    @objc func smaller() { zoom(web.pageZoom / 1.1) }
    @objc func actual() { zoom(1) }
    @objc func printSheet() {
        let info = NSPrintInfo.shared.copy() as! NSPrintInfo
        info.horizontalPagination = .fit
        info.topMargin = 40; info.bottomMargin = 40; info.leftMargin = 36; info.rightMargin = 36
        let op = web.printOperation(with: info)
        op.jobTitle = window.title
        op.view?.frame = web.bounds
        op.runModal(for: window, delegate: nil, didRun: nil, contextInfo: nil)
    }

    func menu() -> NSMenu {
        let bar = NSMenu()
        func add(_ name: String, _ items: [(String, Selector?, String, NSEvent.ModifierFlags)?]) -> NSMenu {
            let m = NSMenu(title: name)
            for i in items {
                guard let (t, s, k, f) = i else { m.addItem(.separator()); continue }
                let item = NSMenuItem(title: t, action: s, keyEquivalent: k)
                item.keyEquivalentModifierMask = f
                if let s, responds(to: s) { item.target = self }
                m.addItem(item)
            }
            let top = NSMenuItem()
            top.submenu = m
            bar.addItem(top)
            return m
        }
        let c = NSEvent.ModifierFlags.command
        _ = add("Sycamore", [("About Sycamore", #selector(NSApplication.orderFrontStandardAboutPanel(_:)), "", c), nil, ("Hide Sycamore", #selector(NSApplication.hide(_:)), "h", c),
                             ("Hide Others", #selector(NSApplication.hideOtherApplications(_:)), "h", [.command, .option]), nil, ("Quit Sycamore", #selector(NSApplication.terminate(_:)), "q", c)])
        _ = add("File", [("New Sheet", #selector(newSheet), "n", c), ("All Sheets", #selector(allSheets), "o", c), nil, ("Save", #selector(saveSheet), "s", c), ("Show Sheets in Finder", #selector(folder), "", c), nil,
                         ("Print…", #selector(printSheet), "p", c), nil, ("Close", #selector(NSWindow.performClose(_:)), "w", c)])
        _ = add("Edit", [("Undo", Selector(("undo:")), "z", c), ("Redo", Selector(("redo:")), "z", [.command, .shift]), nil, ("Cut", #selector(NSText.cut(_:)), "x", c), ("Copy", #selector(NSText.copy(_:)), "c", c),
                         ("Paste", #selector(NSText.paste(_:)), "v", c), ("Select All", #selector(NSText.selectAll(_:)), "a", c)])
        _ = add("View", [("Larger", #selector(larger), "+", c), ("Smaller", #selector(smaller), "-", c), ("Actual Size", #selector(actual), "0", c), nil, ("Reload", #selector(reload), "r", c), nil,
                         ("Enter Full Screen", #selector(NSWindow.toggleFullScreen(_:)), "f", [.command, .control])])
        NSApp.windowsMenu = add("Window", [("Minimize", #selector(NSWindow.performMiniaturize(_:)), "m", c), ("Zoom", #selector(NSWindow.performZoom(_:)), "", c)])
        NSApp.helpMenu = add("Help", [("Sycamore Help", #selector(help), "?", c)])
        return bar
    }
}

extension String { var nonEmpty: String? { isEmpty ? nil : self } }

let app = Application.shared, delegate = App()
app.setActivationPolicy(.regular)
app.delegate = delegate
app.run()
