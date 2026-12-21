// wechat_read — READ-ONLY access to the WeChat for Mac window through the macOS Accessibility API.
//
// Not affiliated with or endorsed by Tencent. Automating WeChat may conflict with its terms of
// service; use it only on your own account, at your own risk. This tool only reads what the
// window already shows: it cannot send messages, click links, open Moments, decrypt the local
// database or read credentials, and it never will (see README).
//
//   wechat_read list               chat list rows: name, last-message preview, time, unread / muted flags
//   wechat_read select <prefix>    open the chat whose title starts with <prefix> (like clicking it;
//                                  this may mark its unread messages as read)
//   wechat_read msgs               messages loaded in the open chat: type | sender: text
//   wechat_read scrolltop          scroll the open chat to the top so older messages load (~40 per call)
//
// Needs Accessibility permission for the app that runs it (System Settings → Privacy & Security →
// Accessibility). Build: swiftc -O wechat_read.swift -o wechat_read
//
// Element names below match the WeChat for Mac build tested by the author (3.x / 4.x, Chinese UI).
// WeChat can rename them in any update; then `list` prints nothing. See README → 已知限制.
import Cocoa
import ApplicationServices

func attr(_ e: AXUIElement, _ k: String) -> AnyObject? {
    var v: AnyObject?
    return AXUIElementCopyAttributeValue(e, k as CFString, &v) == .success ? v : nil
}
func str(_ e: AXUIElement, _ k: String) -> String { attr(e, k).map { "\($0)" } ?? "" }
func kids(_ e: AXUIElement) -> [AXUIElement] { attr(e, kAXChildrenAttribute) as? [AXUIElement] ?? [] }
func find(_ e: AXUIElement, depth: Int = 0, _ pred: (AXUIElement) -> Bool) -> AXUIElement? {
    if pred(e) { return e }
    if depth > 8 { return nil }
    for k in kids(e) { if let r = find(k, depth: depth + 1, pred) { return r } }
    return nil
}
func fail(_ msg: String) -> Never { FileHandle.standardError.write((msg + "\n").data(using: .utf8)!); exit(1) }

let args = CommandLine.arguments
guard args.count >= 2, ["list", "select", "msgs", "scrolltop"].contains(args[1]) else {
    fail("usage: wechat_read list | select <prefix> | msgs | scrolltop")
}
guard AXIsProcessTrusted() else { fail("No Accessibility permission for this terminal/app. Grant it in System Settings, then retry.") }
guard let app = NSRunningApplication.runningApplications(withBundleIdentifier: "com.tencent.xinWeChat").first else {
    fail("WeChat is not running.")
}
let ax = AXUIElementCreateApplication(app.processIdentifier)
let windows = attr(ax, kAXWindowsAttribute) as? [AXUIElement] ?? []
guard let win = windows.first(where: { str($0, kAXTitleAttribute).contains("聊天") || str($0, kAXTitleAttribute).contains("Chat") }) ?? windows.first else {
    fail("WeChat has no open window (only the background process). Run `open -a WeChat`, then retry.")
}
func table(_ desc: String) -> AXUIElement? {
    find(win) { str($0, kAXRoleAttribute) == "AXTable" && str($0, kAXDescriptionAttribute) == desc }
}
func rows(_ t: AXUIElement) -> [AXUIElement] { kids(t).filter { str($0, kAXRoleAttribute) == "AXRow" } }
func cell(_ row: AXUIElement, _ idPrefix: String) -> AXUIElement? { find(row) { str($0, "AXIdentifier").hasPrefix(idPrefix) } }

switch args[1] {
case "list":
    guard let t = table("会话") else { fail("chat list not found (WeChat UI changed?)") }
    for r in rows(t) { if let c = cell(r, "MMChatsTableCellView") { print(str(c, kAXTitleAttribute).replacingOccurrences(of: "\n", with: " ⏎ ")) } }
case "select":
    guard args.count >= 3 else { fail("select needs a chat name prefix") }
    guard let t = table("会话") else { fail("chat list not found") }
    for r in rows(t) {
        if let c = cell(r, "MMChatsTableCellView"), str(c, kAXTitleAttribute).hasPrefix(args[2]) {
            AXUIElementSetAttributeValue(r, kAXSelectedAttribute as CFString, kCFBooleanTrue)
            print("opened: \(args[2])"); exit(0)
        }
    }
    fail("no chat starts with \(args[2])")
case "msgs":
    guard let t = table("消息") else { fail("no chat is open") }
    print("chat: " + str(win, kAXTitleAttribute))
    for r in kids(t) {
        if let c = cell(r, "MM") {
            let kind = str(c, "AXIdentifier").replacingOccurrences(of: "MessageCellView", with: "").replacingOccurrences(of: "CellView", with: "")
            print(kind + " | " + str(c, kAXTitleAttribute).replacingOccurrences(of: "\n", with: " ⏎ ").prefix(4000))
        }
    }
case "scrolltop":
    guard let t = table("消息"), let area = attr(t, kAXParentAttribute),
          let bar = attr(area as! AXUIElement, kAXVerticalScrollBarAttribute) else { fail("no chat is open") }
    AXUIElementSetAttributeValue(bar as! AXUIElement, kAXValueAttribute as CFString, NSNumber(value: 0.0))
    print("scrolled to top; run msgs again")
default: break
}
