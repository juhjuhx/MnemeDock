import WebKit
#if os(macOS)
import AppKit
import UniformTypeIdentifiers
#else
import UIKit
#endif

@MainActor final class Client: NSObject, WKNavigationDelegate, WKUIDelegate {
    let view: WKWebView
    let root = "http://127.0.0.1:19435/"
    #if os(macOS)
    var picker: AttachmentPicker?
    let gateway = LocalAPI()
    var existing: ExistingHost?
    var lifetime: Task<Void,Never>?
    var allowVerifiedLoad = false
    #if QA
    var attempts = 0
    #endif
    #endif
    var paired = ""
    var message = ""
    private var exports = [ObjectIdentifier:URL]()
    override init() {
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        #if os(macOS)
        config.setURLSchemeHandler(gateway,forURLScheme:"mneme")
        #endif
        view = WKWebView(frame: .zero, configuration: config)
        super.init()
        view.navigationDelegate = self
        view.uiDelegate = self
        #if !EXISTING_TEST
        home()
        #endif
    }
    func home(_ notice: String = "") {
        #if os(macOS)
        picker?.cancel()
        lifetime?.cancel()
        if existing != nil { view.window?.title = "MnemeDock" }
        gateway.identity = nil
        existing = nil
        allowVerifiedLoad = false
        #endif
        message = notice
        paired = ""
        #if os(macOS) && !QA
        if !Mac.delegate.testing {
            view.isHidden=true
            Mac.delegate.openButton.isHidden=false
            if !notice.isEmpty { Mac.delegate.status.stringValue=notice }
            return
        }
        view.isHidden=false
        #endif
        let url = Bundle.main.url(forResource:"connect",withExtension:"html")!
        view.loadHTMLString(try! String(contentsOf:url, encoding:.utf8), baseURL:nil)
    }
    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        let url = action.request.url?.absoluteString ?? ""
        var downloadRoot = root
        #if os(macOS)
        if existing != nil {
            downloadRoot = ExistingHost.root
            if allowVerifiedLoad, action.targetFrame?.isMainFrame == true, url == paired {
                allowVerifiedLoad = false
                return decisionHandler(.allow)
            }
            if !action.shouldPerformDownload {
                decisionHandler(.cancel)
                if url == paired { home("已鎖定，請重新配對") }
                return
            }
        }
        #endif
        if action.shouldPerformDownload, !paired.isEmpty, webView.url?.absoluteString == paired,
           action.sourceFrame.isMainFrame,
           url.hasPrefix("blob:"+downloadRoot) || url.hasPrefix("data:image/png;base64,") || url.hasPrefix("data:image/jpeg;base64,") {
            return decisionHandler(.download)
        }
        if !action.shouldPerformDownload && action.targetFrame?.isMainFrame == true {
            if url == "about:blank" && paired.isEmpty { return decisionHandler(.allow) }
            if url.hasPrefix(root+"app/"),
               url.dropFirst((root+"app/").count).range(of:"^[a-f0-9]{32}$", options:.regularExpression) != nil,
               paired.isEmpty || url == paired {
                paired = url
                return decisionHandler(.allow)
            }
        }
        decisionHandler(.cancel)
        if url == root+"disconnect" { home() }
    }
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        if (error as NSError).code != NSURLErrorCancelled { home("連線失敗，請檢查 Hub 與私人隧道") }
    }
    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        if paired.isEmpty && !message.isEmpty {
            view.evaluateJavaScript("document.getElementById('status').textContent='"+message+"'")
        }
        #if os(macOS) && !QA
        if existing != nil && webView.url?.absoluteString==paired { Mac.delegate.loadWorkspace() }
        #endif
        #if QA
        #if EXISTING_TEST
        if existing != nil, webView.url?.absoluteString == paired { verifyExisting() }
        #else
        if !paired.isEmpty { verify() } else { Mac.delegate.ready = true; Mac.delegate.pair() }
        #endif
        #endif
    }
}

#if os(macOS)
@main @MainActor final class Mac: NSObject, NSApplicationDelegate {
    static let delegate = Mac()
    let window = NSWindow(contentRect:NSRect(x:0,y:0,width:1100,height:760),
                          styleMask:[.titled,.closable,.miniaturizable,.resizable],backing:.buffered,defer:false)
    let status = NSTextField(labelWithString:"")
    let login = NSTextField(labelWithString:"")
    lazy var client = Client()
    var busy = false
    let supervisor=HostSupervisor()
    var testing=false
    let openButton=NSButton(title:"開啟工作台",target:nil,action:nil)
    @objc func daily() {
        guard !busy else { return }
        testing=false
        chooseExisting()
    }
    @objc func settings(_ sender:NSMenuItem) {
        guard !busy else { return }
        switch sender.tag {
        case 0: client.gateway.phone.action(false)
        case 1: client.gateway.phone.action(true)
        case 2: testing=false;client.home();status.stringValue="已斷線，原工作仍保留"
        case 3: testing=true;client.home();run("start")
        case 4: if testing { run("stop") }
        case 6: client.gateway.phone.devices()
        default: daily()
        }
    }
    static func main() {
        #if QA
        setbuf(stdout,nil)
        print("QA starting")
        #endif
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        app.delegate = delegate
        app.run()
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender:NSApplication)->Bool { true }
    func applicationDidFinishLaunching(_ notification:Notification) {
        #if !QA
        UserDefaults.standard.set("opening",forKey:"LastConnection")
        #endif
        let menu = NSMenu()
        let edit = NSMenu(title:"編輯")
        for (name,action,key) in [("拷貝","copy:","c"),("貼上","paste:","v"),("全選","selectAll:","a"),("結束","terminate:","q")] {
            edit.addItem(withTitle:name,action:Selector(action),keyEquivalent:key)
        }
        let main = NSMenuItem()
        menu.addItem(main)
        main.submenu = edit
        NSApp.mainMenu = menu
        let content = window.contentView!
        #if QA
        window.title = "MnemeDock · QA 19435 ／ 既有 Hub 8435"
        window.minSize = NSSize(width:1030,height:550)
        for (i,title) in ["啟動隔離 Hub","主機狀態","停止隔離 Hub","斷線／配對","連線既有 Hub","配對手機","撤銷手機"].enumerated() {
            let b = NSButton(title:title,target:self,action:#selector(click(_:)))
            b.tag = i
            b.frame = NSRect(x:10+i*145,y:722,width:140,height:32)
            b.autoresizingMask = [.minYMargin]
            content.addSubview(b)
        }
        #else
        window.title="MnemeDock"
        window.minSize=NSSize(width:780,height:520)
        openButton.target=self
        openButton.action=#selector(daily)
        openButton.frame=NSRect(x:440,y:360,width:220,height:48)
        openButton.autoresizingMask=[.minXMargin,.maxXMargin,.minYMargin,.maxYMargin]
        content.addSubview(openButton)
        let options=NSMenuItem()
        let settingsMenu=NSMenu(title:"設定")
        menu.addItem(options)
        options.submenu=settingsMenu
        for (i,title) in ["配對手機","撤銷手機","斷線","啟動隔離測試","停止隔離測試","回到工作台","已配對裝置"].enumerated() {
            let item=settingsMenu.addItem(withTitle:title,action:#selector(settings(_:)),keyEquivalent:"")
            item.target=self;item.tag=i
        }
        #endif
        for (i,label) in [status,login].enumerated() {
            label.frame = NSRect(x:20,y:696-i*23,width:740,height:22)
            label.isSelectable = true
            label.autoresizingMask = [.minYMargin]
            content.addSubview(label)
        }
        client.view.frame = NSRect(x:0,y:0,width:1100,height:665)
        client.view.autoresizingMask = [.width,.height]
        #if !QA
        status.frame.origin.y=726
        login.frame.origin.y=703
        client.view.frame.size.height=698
        #endif
        content.addSubview(client.view)
        window.center()
        window.makeKeyAndOrderFront(nil)
        #if QA
        NSApp.activate(ignoringOtherApps:true)
        #if EXISTING_TEST
        Task {
            do {
                let host = try await ExistingHost.probe()
                guard host.version.hasSuffix(ProcessInfo.processInfo.environment["TEST_REV"]!) else { exit(6) }
                client.openExisting(host)
            } catch { print("preflight",error); exit(7) }
        }
        DispatchQueue.main.asyncAfter(deadline:.now()+(ProcessInfo.processInfo.environment["TEST_PHONE"]=="1" ? 360 : 55)) { exit(8) }
        #else
        print("QA window ready")
        run("start")
        #endif
        #else
        NSApp.activate(ignoringOtherApps:true)
        daily()
        #endif
    }
    @objc func click(_ button:NSButton) {
        if busy { return }
        if button.tag>=5 { client.gateway.phone.action(button.tag==6); return }
        if button.tag == 3 { client.home(); login.stringValue = ""; status.stringValue = "已斷線"; return }
        if button.tag == 4 { chooseExisting(); return }
        guard client.existing == nil else {
            status.stringValue = "既有 Hub 只能斷線，請先回到配對頁"
            return
        }
        run(["start","status","stop"][button.tag])
    }
    func run(_ action:String) {
        guard !busy else { return }
        #if QA
        print("QA host",action)
        #endif
        busy = true
        status.stringValue = "核對中…"
        var folder = FileManager.default.urls(for:.applicationSupportDirectory,in:.userDomainMask)[0]
            .appendingPathComponent("MnemeDock-InternalQA")
        #if QA
        folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        qaFolder = qaFolder ?? folder
        folder = qaFolder!
        #endif
        let path = folder.path
        let script = Bundle.main.resourceURL!.appendingPathComponent("host/host.py").path
        DispatchQueue.global().async {
            let p = Process(), pipe = Pipe()
            p.executableURL = URL(fileURLWithPath:"/usr/bin/env")
            p.arguments = ["python3","-IB",script,action]
            p.environment = ["PATH":"/Library/Frameworks/Python.framework/Versions/Current/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin",
                             "DOCK_HOME":path,"HOME":path,"DOCK_TEST_PORT":"19435","LANG":"en_US.UTF-8"]
            p.standardOutput = pipe
            p.standardError = pipe
            var text = "啟動失敗，請確認 Python 3.11+"
            do {
                try p.run()
                text = String(decoding:pipe.fileHandleForReading.availableData,as:UTF8.self)
                    .trimmingCharacters(in:.whitespacesAndNewlines)
            } catch {}
            let line = text
            DispatchQueue.main.async { self.report(action,line) }
        }
    }
    func report(_ action:String,_ line:String) {
        busy = false
        if line.hasPrefix("http://127.0.0.1:19435/  Login: ") {
            login.stringValue = String(line.dropFirst(client.root.count))
            run("status")
            return
        }
        status.stringValue = line.contains("Traceback") ? "服務啟動失敗，請檢查埠與 Python" : line
        if !line.hasPrefix("隔離 Hub ") { login.stringValue = "" }
        if action == "stop" { client.home(client.message) }
        #if QA
        validate(action,line)
        #endif
    }
    #if QA
    var qaFolder:URL?
    var ready = false
    var identity = ""
    #endif
}
#endif

extension Client {
    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
        dialog(message, nil) { completionHandler($0 != nil) }
    }
    func webView(_ webView: WKWebView, runJavaScriptTextInputPanelWithPrompt prompt: String,
                 defaultText: String?, initiatedByFrame frame: WKFrameInfo,
                 completionHandler: @escaping (String?) -> Void) {
        dialog(prompt, defaultText ?? "", completionHandler)
    }
    private func dialog(_ message: String, _ input: String?, _ done: @escaping (String?) -> Void) {
        guard !paired.isEmpty && view.url?.absoluteString == paired else { done(nil); return }
        #if os(macOS)
        guard let window = view.window else { done(nil); return }
        let alert = NSAlert()
        alert.messageText = message
        let field = NSTextField(frame:NSRect(x:0,y:0,width:300,height:26))
        if let value = input { field.stringValue = value; alert.accessoryView = field }
        alert.addButton(withTitle:"取消")
        alert.addButton(withTitle:"確認")
        alert.beginSheetModal(for:window) { done($0 == .alertSecondButtonReturn ? field.stringValue : nil) }
        #else
        guard let controller = view.window?.rootViewController else { done(nil); return }
        let alert = UIAlertController(title:"MnemeDock",message:message,preferredStyle:.alert)
        if let value = input { alert.addTextField { $0.text = value } }
        alert.addAction(UIAlertAction(title:"取消",style:.cancel) { _ in done(nil) })
        alert.addAction(UIAlertAction(title:"確認",style:.default) { [weak alert] _ in
            done(alert?.textFields?.first?.text ?? "")
        })
        controller.present(alert,animated:true)
        #endif
    }
}

extension Client: WKDownloadDelegate {
    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) {
        download.delegate = self
    }

    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse,
                  suggestedFilename name: String, completionHandler: @escaping (URL?) -> Void) {
        guard ["MnemeDock-plan.md","answer.md","table.csv","changes.txt","dock.png","dock.jpg"].contains(name)
        else { return completionHandler(nil) }
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        do {
            try FileManager.default.createDirectory(at:dir,withIntermediateDirectories:false)
            let file = dir.appendingPathComponent(name)
            exports[ObjectIdentifier(download)] = file
            completionHandler(file)
        } catch { completionHandler(nil) }
    }

    func download(_ download: WKDownload, didFailWithError error: Error, resumeData: Data?) {
        if let file = exports.removeValue(forKey:ObjectIdentifier(download)) {
            try? FileManager.default.removeItem(at:file.deletingLastPathComponent())
        }
    }

    func downloadDidFinish(_ download: WKDownload) {
        guard let file = exports.removeValue(forKey:ObjectIdentifier(download)) else { return }
        let dir = file.deletingLastPathComponent()
        #if QA
        defer { try? FileManager.default.removeItem(at:dir) }
        if (try? Data(contentsOf:file)) == Data("驗收".utf8) {
            view.evaluateJavaScript("window.exportOK=true")
        }
        #elseif os(macOS)
        guard let window = view.window else {
            try? FileManager.default.removeItem(at:dir)
            return
        }
        let panel = NSSavePanel()
        panel.nameFieldStringValue = file.lastPathComponent
        panel.beginSheetModal(for:window) { result in
            defer { try? FileManager.default.removeItem(at:dir) }
            guard result == .OK, let destination = panel.url else { return }
            do { try Data(contentsOf:file).write(to:destination,options:.atomic) }
            catch { NSApp.presentError(error) }
        }
        #elseif os(iOS)
        guard let controller = view.window?.rootViewController, controller.presentedViewController == nil else {
            try? FileManager.default.removeItem(at:dir)
            return
        }
        let share = UIActivityViewController(activityItems:[file],applicationActivities:nil)
        share.popoverPresentationController?.sourceView = view
        share.completionWithItemsHandler = { _,_,_,_ in try? FileManager.default.removeItem(at:dir) }
        controller.present(share,animated:true)
        #endif
    }
}

#if os(macOS)
extension Client {
    static let attachmentLimits = ["txt":64000, "md":64000, "csv":64000, "srt":64000, "json":64000,
                                   "png":2000000, "jpg":2000000, "jpeg":2000000]

    static func permitted(_ url: URL) -> Bool {
        guard url.isFileURL, let limit = attachmentLimits[url.pathExtension.lowercased()],
              let info = try? FileManager.default.attributesOfItem(atPath:url.path),
              info[.type] as? FileAttributeType == .typeRegular,
              let size = info[.size] as? Int else { return false }
        return size <= limit
    }

    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
        guard picker == nil, webView === view, let window = view.window, window.isVisible,
              window.attachedSheet == nil, frame.isMainFrame, frame.webView === view,
              !paired.isEmpty, frame.request.url?.absoluteString == paired,
              view.url?.absoluteString == paired, !view.isLoading,
              !parameters.allowsMultipleSelection, !parameters.allowsDirectories else {
            return completionHandler(nil)
        }
        let request = AttachmentPicker(self, window, completionHandler)
        picker = request
        request.start()
    }

    func webView(_ webView: WKWebView, didStartProvisionalNavigation navigation: WKNavigation!) {
        picker?.cancel()
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        picker?.cancel()
    }
}

@MainActor final class AttachmentPicker: NSObject {
    private weak var client: Client?
    private weak var window: NSWindow?
    private let page: String
    private var callback: (([URL]?) -> Void)?
    private let panel = NSOpenPanel()
    private var monitor: Task<Void,Never>?

    init(_ client: Client, _ window: NSWindow, _ callback: @escaping ([URL]?) -> Void) {
        self.client = client
        self.window = window
        self.page = client.paired
        self.callback = callback
        super.init()
        NotificationCenter.default.addObserver(self, selector:#selector(cancel), name:NSWindow.willCloseNotification, object:window)
    }

    private var current: Bool {
        guard let client, let window else { return false }
        return client.picker === self && window.isVisible && client.view.window === window &&
            client.paired == page && client.view.url?.absoluteString == page && !client.view.isLoading
    }

    // Read only the public instance banner. No login key or attachment data leaves the page.
    private func connected() async -> Bool {
        guard current, let client else { return false }
        if let host = client.existing {
            let valid = try? await client.view.callAsyncJavaScript(
                "return authenticated && await sameHost() && authenticated", contentWorld:.page)
            return current && kill(host.pid,0) == 0 && valid as? Bool == true
        }
        let result = try? await client.view.callAsyncJavaScript("""
            if (!host || readonly || disconnected || !navigator.onLine) return false
            const r = await fetch('/mneme-version', {cache:'no-store',redirect:'error',
                credentials:'omit',signal:AbortSignal.timeout(2500)})
            const fields = (await r.text()).trim().split(' ')
            return r.ok && fields.length===3 && fields[0]==='MnemeDock/1' &&
                location.pathname==='/app/'+fields[2] && !!host && !readonly && !disconnected
            """, arguments:[:], in:nil, contentWorld:.page)
        return current && result as? Bool == true
    }

    func start() {
        panel.allowsMultipleSelection = false
        panel.canChooseFiles = true
        panel.canChooseDirectories = false
        panel.resolvesAliases = false
        panel.allowedContentTypes = Client.attachmentLimits.keys.compactMap { UTType(filenameExtension:$0) }
        panel.message = "文字、MD、CSV、JSON、SRT ≤ 64 KB，PNG、JPEG ≤ 2 MB。選取後仍須確認傳送。"
        monitor = Task {
            guard await connected(), let window, window.attachedSheet == nil else { return cancel() }
            #if QA
            if client?.exercise(self,panel) == true { return }
            #endif
            panel.beginSheetModal(for:window) { [weak self] response in
                guard let self else { return }
                self.selected(response == .OK ? self.panel.url : nil)
            }
            while !Task.isCancelled {
                do { try await Task.sleep(nanoseconds:2_000_000_000) } catch { return }
                if !(await connected()) && !Task.isCancelled { return cancel() }
            }
        }
    }

    func selected(_ url: URL?) {
        monitor?.cancel()
        guard current, let url, Client.permitted(url) else { return cancel() }
        Task {
            guard await connected(), Client.permitted(url) else { return cancel() }
            finish([url])
        }
    }

    @objc func cancel() { finish(nil) }

    private func finish(_ urls: [URL]?) {
        guard let callback else { return }
        self.callback = nil
        monitor?.cancel()
        NotificationCenter.default.removeObserver(self)
        client?.picker = nil
        if panel.sheetParent != nil && urls == nil { panel.cancel(nil) }
        callback(urls)
        #if QA
        print("Picker callback", urls == nil ? "cancel" : "file")
        client?.view.evaluateJavaScript("window.pickerCount=(window.pickerCount||0)+1")
        #endif
    }
}
#endif
