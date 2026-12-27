#if os(macOS)
import AppKit
import CryptoKit
import WebKit

// R7/R8 compare Host and Origin literally. A remote SSH forward must end on
// the same loopback authority. The app never starts SSH or accepts a URL.
struct ExistingHost {
    #if EXISTING_TEST
    static let port = Int(ProcessInfo.processInfo.environment["TEST_PORT"]!)!
    #else
    static let port = 8435
    #endif
    static let root = "http://127.0.0.1:\(port)/"
    static let contracts = [
        "53241a89109b021345682673cee87a50042efef6069df325ec1dbb53f8d9870f":"R8 · 104757ca",
        "a785d2d3079ad1dc644148aed4a7a27af25aeaad801eee937169a4b9585daa52":"R7 · 1a9c9e48"
    ]
    let pid: Int32
    let transport: String
    let version: String
    let html: String

    enum Failure: Error { case listener, unsupported }
    final class Direct: NSObject, URLSessionTaskDelegate {
        func urlSession(_ session: URLSession, task: URLSessionTask,
                        willPerformHTTPRedirection response: HTTPURLResponse,
                        newRequest request: URLRequest,
                        completionHandler: @escaping (URLRequest?) -> Void) { completionHandler(nil) }
    }

    static func listener() throws -> (Int32,String) {
        let process = Process(), pipe = Pipe()
        process.executableURL = URL(fileURLWithPath:"/usr/sbin/lsof")
        process.arguments = ["-nP","-a","-u",String(getuid()),"-iTCP:\(port)","-sTCP:LISTEN","-Fpcn"]
        process.standardOutput = pipe
        process.standardError = FileHandle.nullDevice
        try process.run()
        let lines = String(decoding:pipe.fileHandleForReading.readDataToEndOfFile(),as:UTF8.self).split(separator:"\n")
        process.waitUntilExit()
        guard process.terminationStatus == 0, lines.filter({$0.first=="p"}).count == 1,
              let first = lines.first, first.first=="p", let pid = Int32(first.dropFirst()), pid > 1,
              lines.filter({$0.first=="n"}) == ["n127.0.0.1:\(port)"] else { throw Failure.listener }
        if lines.contains("cssh") { return (pid,"已由使用者核對指紋的 SSH 轉送") }
        guard lines.contains(where:{$0.lowercased().hasPrefix("cpython")}) else { throw Failure.listener }
        return (pid,"本機 Python")
    }

    static func probe() async throws -> ExistingHost {
        let owner = try listener()
        let config = URLSessionConfiguration.ephemeral
        config.connectionProxyDictionary = [:]
        config.urlCredentialStorage = nil
        config.timeoutIntervalForResource = 5
        let session = URLSession(configuration:config,delegate:Direct(),delegateQueue:nil)
        defer { session.invalidateAndCancel() }
        let (bytes,response) = try await session.bytes(from:URL(string:root)!)
        guard (response as? HTTPURLResponse)?.statusCode == 200, response.url?.absoluteString == root,
              response.mimeType == "text/html" else { throw Failure.unsupported }
        var data = Data()
        for try await byte in bytes {
            guard data.count < 150000 else { throw Failure.unsupported }
            data.append(byte)
        }
        let hash = SHA256.hash(data:data).map{String(format:"%02x",$0)}.joined()
        guard let version = contracts[hash], try listener() == owner else { throw Failure.unsupported }
        // Load the verified bytes, never navigate a second time to unverified HTML.
        let policy = """
        <meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' data:; connect-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
        """
        let guardScript = """
        <script>
        const transportFetch=window.fetch.bind(window)
        async function sameHost(){
          try{
            const r=await transportFetch('/',{redirect:'error',cache:'no-store',credentials:'omit',signal:AbortSignal.timeout(3500)})
            const digest=await crypto.subtle.digest('SHA-256',await r.arrayBuffer())
            return r.ok && Array.from(new Uint8Array(digest),x=>x.toString(16).padStart(2,'0')).join('')==='\(hash)'
          }catch{return false}
        }
        let authenticated=false
        const badge=document.querySelector('#authState')
        const resetClient=()=>{authenticated=false;badge.textContent='未驗證 · 請載入對話'}
        document.querySelector('#key').addEventListener('input',resetClient)
        window.fetch=async(path,options)=>{
          const key=document.querySelector('#key').value
          if(path!=='/api'||options?.method!=='POST'||!key||options.headers.Authorization!==key||!(await sameHost())){
            resetClient();throw Error('endpoint')
          }
          if(!authenticated && JSON.parse(options.body).op!=='models')throw Error('login required')
          try{
            if(key!==document.querySelector('#key').value)throw Error('changed session')
            const response=await transportFetch('/api',{...options,redirect:'error',credentials:'omit'})
            if(document.querySelector('#key').value!==key)throw Error('session')
            if(!authenticated && response.ok){
              const modelList=await response.clone().json()
              if(!Array.isArray(modelList.models) || document.querySelector('#key').value!==key)throw Error('contract')
            }
            authenticated=response.ok
            badge.textContent=authenticated?'Hub 已驗證':'拒絕登入 · 請重新配對'
            return response
          }catch(error){ resetClient();throw error }
        }
        </script>
        """
        let html = String(decoding:data,as:UTF8.self)
            .replacingOccurrences(of:"<meta charset=\"utf-8\">",with:"<meta charset=\"utf-8\">"+policy)
            .replacingOccurrences(of:"<script>",with:"<div id=\"authState\" role=\"status\" style=\"position:fixed;bottom:2px;left:8px;font-size:12px\">未驗證 · 請載入對話</div>"+guardScript+"<script>")
        guard html.contains(policy), html.contains(guardScript) else { throw Failure.unsupported }
        return ExistingHost(pid:owner.0,transport:owner.1,version:version,html:html)
    }
}

extension Client {
    func openExisting(_ host:ExistingHost) {
        picker?.cancel()
        lifetime?.cancel()
        view.window?.title = "MnemeDock · 既有 Hub 8435 · "+host.version
        existing = host
        paired = ExistingHost.root
        allowVerifiedLoad = true
        view.loadHTMLString(host.html,baseURL:URL(string:paired))
        lifetime = Task { [weak self] in
            while !Task.isCancelled {
                do { try await Task.sleep(nanoseconds:2_000_000_000) } catch { return }
                if kill(host.pid,0) != 0 {
                    Mac.delegate.status.stringValue = "原主機已離線"
                    self?.home("原連線已結束，請重新核對主機")
                    return
                }
            }
        }
    }
}

extension Mac {
    func chooseExisting() {
        guard !busy, client.paired.isEmpty, window.attachedSheet == nil else {
            status.stringValue = "請先斷線，再核對主機"
            return
        }
        busy = true
        login.stringValue = ""
        status.stringValue = "核對 127.0.0.1:8435 · 不讀取對話"
        Task {
            defer { busy = false }
            do {
                let host = try await ExistingHost.probe()
                guard client.paired.isEmpty, window.isVisible else { return }
                let alert = NSAlert()
                alert.messageText = "核准既有 Hub · \(host.version)"
                alert.informativeText = "127.0.0.1:8435 · \(host.transport) · PID \(host.pid)\n請從可信終端核對監聽 PID。遠端僅限已核對主機指紋的私人轉送。頁面版本無法證明遠端身分。\n將使用原主機的資料與模型權限。App 不會啟停它。"
                let input = NSTextField(frame:NSRect(x:0,y:0,width:280,height:25))
                input.placeholderString = "輸入已核准的監聽 PID"
                alert.accessoryView = input
                alert.addButton(withTitle:"取消")
                alert.addButton(withTitle:"使用既有 Hub")
                guard await alert.beginSheetModal(for:window) == .alertSecondButtonReturn,
                      input.stringValue == String(host.pid) else {
                    status.stringValue = "未核准，沒有連線"; return
                }
                let fresh = try await ExistingHost.probe()
                guard client.paired.isEmpty, fresh.pid == host.pid, fresh.transport == host.transport,
                      fresh.version == host.version else { throw ExistingHost.Failure.listener }
                client.openExisting(fresh)
                status.stringValue = "既有 Hub · \(host.version) · 8435 · 僅用戶端，請核對頁內登入狀態"
            } catch {
                status.stringValue = "拒絕連線 · 請核對本機 8435、單一監聽程序與 R7/R8 版本"
            }
        }
    }
}
#endif
