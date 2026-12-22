// OpsBoard.app — one window, four tabs, each tab is a local HTML page made by a script.
//
//   ⌘1 今日安排   plan.py serve on 127.0.0.1 (you tick boxes in the page; agents tick from the terminal)
//   ⌘2 运行看板   health.py page      (runs.jsonl + tasks.json → "is everything OK?")
//   ⌘3 项目       progress.py page    (where every project stands, what waits for you)
//   ⌘4 股票（演示）portfolio_demo.py page (made-up data: shows how to plug in any local script)
//
// The tab contract: run `<python> -I <script> page --out <cache>` (30 s timeout); the script prints the
// path of the HTML it wrote as its last line; exit 0 = show it, otherwise show the output as an error.
// The app never writes your data itself; it starts the plan server and runs page scripts. The one write it
// asks for: after you drag projects on the 项目 tab (↕ 排序), it runs `progress.py order --set …`.
//
// Data folder: `--home DIR` launch argument, else $OPSKIT_HOME, else ~/.ops-kit.
//   open OpsBoard.app --args --home ~/.ops-kit-demo
// Optional $OPSKIT_HOME/app.json: {"python": "/opt/homebrew/bin/python3"}
// Build: app/build.sh
import Cocoa
import WebKit

let fm = FileManager.default
let kitDir: String = Bundle.main.object(forInfoDictionaryKey: "OpsKitDir") as? String
    ?? URL(fileURLWithPath: CommandLine.arguments[0]).deletingLastPathComponent().path
let dataHome: String = {
    let a = CommandLine.arguments
    if let i = a.firstIndex(of: "--home"), i + 1 < a.count { return (a[i + 1] as NSString).expandingTildeInPath }
    if let e = ProcessInfo.processInfo.environment["OPSKIT_HOME"], !e.isEmpty { return (e as NSString).expandingTildeInPath }
    return NSHomeDirectory() + "/.ops-kit"
}()
let cacheDir = dataHome + "/cache"
let python: String = {
    if let d = fm.contents(atPath: dataHome + "/app.json"),
       let o = try? JSONSerialization.jsonObject(with: d) as? [String: Any], let p = o["python"] as? String { return p }
    return "/usr/bin/python3"
}()
let planPorts = [8790, 8791, 8792]

struct Tab {
    let title: String
    let script: String          // relative to kitDir
    let key: String
    var web: WKWebView!
    var busy = false
    var last: Date? = nil
    var status = ""
}

final class AppDelegate: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKScriptMessageHandler {
    var window: NSWindow!
    var seg: NSSegmentedControl!
    var container = NSView()
    var tabs = [Tab(title: "今日安排", script: "opskit/plan.py", key: "1"),
                Tab(title: "运行看板", script: "opskit/health.py", key: "2"),
                Tab(title: "项目", script: "opskit/progress.py", key: "3"),
                Tab(title: "股票（演示）", script: "opskit/portfolio_demo.py", key: "4")]
    var server: Process?
    var planPort: Int?

    func applicationDidFinishLaunching(_ n: Notification) {
        for i in tabs.indices {
            let w = WKWebView(frame: .zero, configuration: WKWebViewConfiguration())
            w.navigationDelegate = self
            w.setValue(false, forKey: "drawsBackground")
            w.translatesAutoresizingMaskIntoConstraints = false
            tabs[i].web = w
        }
        tabs[2].web.configuration.userContentController.add(self, name: "projOrder")   // 项目 tab: drag to reorder
        buildMenu()
        seg = NSSegmentedControl(labels: tabs.map { $0.title }, trackingMode: .selectOne, target: self, action: #selector(segChanged))
        for i in tabs.indices { seg.setWidth(118, forSegment: i) }
        let refreshBtn = NSButton(title: "刷新", target: self, action: #selector(refreshCurrent))
        refreshBtn.bezelStyle = .rounded; refreshBtn.toolTip = "⌘R"
        let bar = NSVisualEffectView(); bar.material = .titlebar; bar.blendingMode = .withinWindow
        let root = NSView()
        for v in [bar, container, seg, refreshBtn] as [NSView] { v.translatesAutoresizingMaskIntoConstraints = false }
        root.addSubview(bar); root.addSubview(container); bar.addSubview(seg); bar.addSubview(refreshBtn)
        NSLayoutConstraint.activate([
            bar.topAnchor.constraint(equalTo: root.topAnchor), bar.leadingAnchor.constraint(equalTo: root.leadingAnchor),
            bar.trailingAnchor.constraint(equalTo: root.trailingAnchor), bar.heightAnchor.constraint(equalToConstant: 44),
            seg.centerXAnchor.constraint(equalTo: bar.centerXAnchor), seg.centerYAnchor.constraint(equalTo: bar.centerYAnchor),
            refreshBtn.trailingAnchor.constraint(equalTo: bar.trailingAnchor, constant: -14), refreshBtn.centerYAnchor.constraint(equalTo: bar.centerYAnchor),
            container.topAnchor.constraint(equalTo: bar.bottomAnchor), container.leadingAnchor.constraint(equalTo: root.leadingAnchor),
            container.trailingAnchor.constraint(equalTo: root.trailingAnchor), container.bottomAnchor.constraint(equalTo: root.bottomAnchor)])
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1180, height: 860),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        window.contentView = root
        window.setFrameAutosaveName("OpsBoardWindow")
        if !window.setFrameUsingName("OpsBoardWindow") { window.center() }
        show(0)
        morningJump()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        startPlanServer()
        for i in 1..<tabs.count { refresh(i) }
        let t = Timer(timeInterval: 60, repeats: true) { [weak self] _ in      // only the visible demo tab auto-refreshes
            guard let s = self, NSApp.isActive, s.seg.selectedSegment == 3, !s.window.isMiniaturized else { return }
            s.refresh(3)
        }
        RunLoop.main.add(t, forMode: .common)
    }

    // MARK: tabs
    func show(_ i: Int) {
        seg.selectedSegment = i
        container.subviews.forEach { $0.removeFromSuperview() }
        let w = tabs[i].web!
        container.addSubview(w)
        NSLayoutConstraint.activate([w.topAnchor.constraint(equalTo: container.topAnchor), w.bottomAnchor.constraint(equalTo: container.bottomAnchor),
                                     w.leadingAnchor.constraint(equalTo: container.leadingAnchor), w.trailingAnchor.constraint(equalTo: container.trailingAnchor)])
        if i > 0, let l = tabs[i].last, Date().timeIntervalSince(l) > 60 { refresh(i) }
        updateTitle()
    }
    @objc func segChanged() { show(seg.selectedSegment) }
    @objc func tab0() { show(0) }
    @objc func tab1() { show(1) }
    @objc func tab2() { show(2) }
    @objc func tab3() { show(3) }
    @objc func refreshCurrent() { seg.selectedSegment == 0 ? reloadPlan() : refresh(seg.selectedSegment) }

    func updateTitle() {
        let t = tabs[seg.selectedSegment]
        window.title = t.status.isEmpty ? t.title : "\(t.title) · \(t.status)"
    }

    // The 项目 page sends "id1,id2,…" after a drag; ids are checked before they reach the command line.
    func userContentController(_ c: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.name == "projOrder", let s = message.body as? String,
              s.range(of: "^[A-Za-z0-9_.,-]{0,4000}$", options: .regularExpression) != nil else { return }
        let script = kitDir + "/opskit/progress.py"
        DispatchQueue.global(qos: .utility).async {
            let (ok, out) = self.run([script, "order", "--set", s])
            if !ok { NSLog("OpsBoard: project order not saved: \(out)") }
        }
    }

    func run(_ args: [String], timeout: Double = 30) -> (Bool, String) {
        try? fm.createDirectory(atPath: cacheDir, withIntermediateDirectories: true)
        let p = Process()
        p.executableURL = URL(fileURLWithPath: python)
        p.arguments = ["-I"] + args
        var env = ProcessInfo.processInfo.environment; env["OPSKIT_HOME"] = dataHome
        p.environment = env
        let pipe = Pipe(); p.standardOutput = pipe; p.standardError = pipe
        do { try p.run() } catch { return (false, "启动 \(python) 失败：\(error.localizedDescription)") }
        DispatchQueue.global().asyncAfter(deadline: .now() + timeout) { if p.isRunning { p.terminate() } }
        let data = pipe.fileHandleForReading.readDataToEndOfFile()
        p.waitUntilExit()
        return (p.terminationStatus == 0, String(data: data, encoding: .utf8) ?? "")
    }

    func refresh(_ i: Int) {
        if tabs[i].busy { return }
        tabs[i].busy = true
        tabs[i].status = "正在生成…"; updateTitle()
        let script = kitDir + "/" + tabs[i].script
        let frag = tabs[i].web.url?.fragment                                     // keep #p=… / #cur=… across reloads
        DispatchQueue.global(qos: .userInitiated).async {
            let (ok, out) = self.run([script, "page", "--out", cacheDir])
            DispatchQueue.main.async {
                self.tabs[i].busy = false
                self.tabs[i].last = Date()
                let html = out.split(separator: "\n").map(String.init).last { $0.hasSuffix(".html") }
                if ok, let p = html, fm.fileExists(atPath: p) {
                    var c = URLComponents(url: URL(fileURLWithPath: p), resolvingAgainstBaseURL: false)!
                    c.fragment = frag
                    self.tabs[i].web.loadFileURL(c.url!, allowingReadAccessTo: URL(fileURLWithPath: cacheDir))
                    let f = DateFormatter(); f.dateFormat = "HH:mm"
                    self.tabs[i].status = "\(f.string(from: Date())) 更新"
                } else {
                    self.tabs[i].status = "生成失败"
                    self.tabs[i].web.loadHTMLString(self.errorPage("\(self.tabs[i].title)没生成出来",
                        "运行 \(python) -I \(script) page 时出错（或超过 30 秒）。按 ⌘R 重试。\n\n" + out), baseURL: nil)
                }
                self.updateTitle()
            }
        }
    }

    // MARK: 今日安排 (a local server, so clicks in the page can write ticks)
    func ping(_ port: Int) -> Bool {
        var req = URLRequest(url: URL(string: "http://127.0.0.1:\(port)/api/ticks?date=2000-01-01")!); req.timeoutInterval = 0.5
        let sem = DispatchSemaphore(value: 0); var ok = false
        URLSession.shared.dataTask(with: req) { d, r, _ in
            if (r as? HTTPURLResponse)?.statusCode == 200, let d = d,
               let o = try? JSONSerialization.jsonObject(with: d) as? [String: Any], o["ticks"] != nil { ok = true }
            sem.signal()
        }.resume()
        _ = sem.wait(timeout: .now() + 1)
        return ok
    }

    func startPlanServer() {
        DispatchQueue.global(qos: .userInitiated).async {
            var found: Int? = nil
            for port in planPorts {
                let p = Process()
                p.executableURL = URL(fileURLWithPath: python)
                p.arguments = ["-I", kitDir + "/opskit/plan.py", "serve", "--port", String(port), "--exit-with-parent"]
                var env = ProcessInfo.processInfo.environment; env["OPSKIT_HOME"] = dataHome
                p.environment = env
                p.standardOutput = FileHandle.nullDevice; p.standardError = FileHandle.nullDevice
                do { try p.run() } catch { continue }
                for _ in 0..<30 {
                    if !p.isRunning { break }                                    // port taken: our server exited
                    if self.ping(port) { usleep(300_000); if p.isRunning { found = port }; break }
                    usleep(100_000)
                }
                if found != nil { self.server = p; break }
                if p.isRunning { p.terminate() }                                 // port taken by someone else: try the next
            }
            DispatchQueue.main.async {
                self.planPort = found
                if found == nil {
                    self.tabs[0].web.loadHTMLString(self.errorPage("今日安排的本地服务没起来",
                        "试过端口 \(planPorts.map(String.init).joined(separator: "、"))。按 ⌘R 重试。"), baseURL: nil)
                } else { self.reloadPlan() }
            }
        }
    }

    func reloadPlan() {
        guard let port = planPort else { startPlanServer(); return }
        tabs[0].web.load(URLRequest(url: URL(string: "http://127.0.0.1:\(port)/")!))
    }

    // MARK: badges: read the JSON each page embeds in <script id=data>
    func updateBadges(_ w: WKWebView) {
        if w === tabs[1].web {
            let js = "(()=>{try{const D=JSON.parse(document.getElementById('data').textContent);return D.attention.filter(a=>a.level==='crit').length}catch(e){return -1}})()"
            w.evaluateJavaScript(js) { r, _ in
                let n = (r as? Int) ?? -1
                if n > 0 { self.seg.setLabel("运行看板 ✕\(n)", forSegment: 1); NSApp.dockTile.badgeLabel = String(n) }
                else if n == 0 { self.seg.setLabel("运行看板 ✓", forSegment: 1); NSApp.dockTile.badgeLabel = nil }
            }
        }
        if w === tabs[2].web {
            let js = "(()=>{try{return JSON.parse(document.getElementById('data').textContent).projects.reduce((s,p)=>s+p.asks_open,0)}catch(e){return -1}})()"
            w.evaluateJavaScript(js) { r, _ in
                let n = (r as? Int) ?? -1
                self.seg.setLabel(n > 0 ? "项目 ⚠\(n)" : "项目", forSegment: 2)
            }
        }
    }

    func webView(_ w: WKWebView, didFinish n: WKNavigation!) { updateBadges(w); updateTitle() }

    // Links: same-page anchors stay; everything else (runbooks, web links) opens in the default app.
    func webView(_ w: WKWebView, decidePolicyFor a: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        if a.navigationType == .linkActivated, let u = a.request.url {
            let samePage = u.path == w.url?.path && (u.scheme == "file" || u.host == "127.0.0.1")
            if !samePage { NSWorkspace.shared.open(u); decisionHandler(.cancel); return }
        }
        decisionHandler(.allow)
    }

    func errorPage(_ head: String, _ detail: String) -> String {
        let esc = detail.replacingOccurrences(of: "&", with: "&amp;").replacingOccurrences(of: "<", with: "&lt;")
        return "<html><body style='font-family:-apple-system;padding:28px;color:#888'><h2>\(head)</h2><pre style='white-space:pre-wrap'>\(esc)</pre></body></html>"
    }

    // Mornings (5–12h), the first time you open the app each day: jump to 运行看板 to see last night.
    func morningJump() {
        let h = Calendar.current.component(.hour, from: Date())
        guard (5..<12).contains(h) else { return }
        let f = DateFormatter(); f.dateFormat = "yyyy-MM-dd"
        let today = f.string(from: Date())
        if UserDefaults.standard.string(forKey: "lastMorningJump") == today { return }
        UserDefaults.standard.set(today, forKey: "lastMorningJump")
        show(1)
    }

    func applicationDidBecomeActive(_ n: Notification) {
        guard seg != nil else { return }
        morningJump()
        for i in 1..<tabs.count { if let l = tabs[i].last, Date().timeIntervalSince(l) > 600 { refresh(i) } }
    }
    func applicationShouldHandleReopen(_ s: NSApplication, hasVisibleWindows f: Bool) -> Bool { window.makeKeyAndOrderFront(nil); return true }
    func applicationShouldTerminateAfterLastWindowClosed(_ s: NSApplication) -> Bool { true }
    func applicationWillTerminate(_ n: Notification) { if let s = server, s.isRunning { s.terminate() } }   // only the server we started
    @objc func openData() { NSWorkspace.shared.open(URL(fileURLWithPath: dataHome)) }

    func buildMenu() {
        let main = NSMenu()
        let appItem = NSMenuItem(); main.addItem(appItem)
        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "隐藏", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
        appMenu.addItem(withTitle: "退出", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        appItem.submenu = appMenu
        let editItem = NSMenuItem(); main.addItem(editItem)
        let edit = NSMenu(title: "编辑")
        edit.addItem(withTitle: "拷贝", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        edit.addItem(withTitle: "全选", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editItem.submenu = edit
        let viewItem = NSMenuItem(); main.addItem(viewItem)
        let view = NSMenu(title: "显示")
        for (t, s, k) in [(tabs[0].title, #selector(tab0), "1"), (tabs[1].title, #selector(tab1), "2"),
                          (tabs[2].title, #selector(tab2), "3"), (tabs[3].title, #selector(tab3), "4"),
                          ("刷新", #selector(refreshCurrent), "r"), ("打开数据文件夹", #selector(openData), "o")] {
            let it = NSMenuItem(title: t, action: s, keyEquivalent: k); it.target = self; view.addItem(it)
        }
        viewItem.submenu = view
        NSApp.mainMenu = main
    }
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
