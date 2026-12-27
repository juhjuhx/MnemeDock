import WebKit
#if os(macOS)
import AppKit
#else
import UIKit
#endif

@MainActor final class Client: NSObject, WKNavigationDelegate, WKUIDelegate {
    let view: WKWebView
    let root = "http://127.0.0.1:19435/"
    var paired = ""
    var message = ""
    override init() {
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        view = WKWebView(frame: .zero, configuration: config)
        super.init()
        view.navigationDelegate = self
        view.uiDelegate = self
        home()
    }
    func home(_ notice: String = "") {
        message = notice
        paired = ""
        let url = Bundle.main.url(forResource:"connect",withExtension:"html")!
        view.loadHTMLString(try! String(contentsOf:url, encoding:.utf8), baseURL:nil)
    }
    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        let url = action.request.url?.absoluteString ?? ""
        if action.targetFrame?.isMainFrame == true {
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
        #if QA
        if !paired.isEmpty { verify() }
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
    static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        app.delegate = delegate
        app.run()
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender:NSApplication)->Bool { true }
    func applicationDidFinishLaunching(_ notification:Notification) {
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
        window.title = "MnemeDock · 19435"
        window.minSize = NSSize(width:780,height:550)
        for (i,title) in ["啟動隔離 Hub","主機狀態","停止隔離 Hub","斷線／配對"].enumerated() {
            let b = NSButton(title:title,target:self,action:#selector(click(_:)))
            b.tag = i
            b.frame = NSRect(x:10+i*145,y:722,width:140,height:32)
            b.autoresizingMask = [.minYMargin]
            content.addSubview(b)
        }
        for (i,label) in [status,login].enumerated() {
            label.frame = NSRect(x:20,y:696-i*23,width:740,height:22)
            label.isSelectable = true
            label.autoresizingMask = [.minYMargin]
            content.addSubview(label)
        }
        client.view.frame = NSRect(x:0,y:0,width:1100,height:665)
        client.view.autoresizingMask = [.width,.height]
        content.addSubview(client.view)
        window.center()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps:true)
        #if QA
        run("start")
        #else
        run("status")
        #endif
    }
    @objc func click(_ button:NSButton) {
        if button.tag == 3 { client.home(); return }
        run(["start","status","stop"][button.tag])
    }
    func run(_ action:String) {
        guard !busy else { return }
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
    #endif
}
#endif
