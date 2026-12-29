// The window itself. The self-test (selftest.swift) has its own version, which stays off the screen.
import Cocoa

typealias Application = NSApplication

extension App {
    func makeWindow(_ r: NSRect) -> NSWindow { NSWindow(contentRect: r, styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false) }
    func present() {
        if !window.setFrameUsingName("Sycamore") { window.center() }
        window.setFrameAutosaveName("Sycamore")
        window.makeKeyAndOrderFront(nil)
        NSApp.activate()
    }
    func front() {
        window.deminiaturize(nil)
        window.makeKeyAndOrderFront(nil)
        NSApp.activate()
    }
}
