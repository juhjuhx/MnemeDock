#if os(macOS)
import AppKit
import CryptoKit
import Security
import WebKit

// Legacy Hub requests are bound to a specific accepted socket by local_host.py.
struct ExistingHost {
    struct Identity: Codable, Equatable {
        let pid:Int32
        let command, cwd, started, revision:String
    }
    let identity:Identity
    var pid:Int32 { identity.pid }
    var transport:String { identity.command+"\n"+identity.cwd+"\n"+identity.started }
    let version:String
    let html:String
    enum Failure:Error { case listener, unsupported, ssh, profile, pending, startup, vault, legacy }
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

    typealias Receiver = @MainActor @Sendable (Data) throws -> Void

    static func exchange(_ input:Data, receive:Receiver? = nil) async throws -> Data {
        try await Task.detached {
            let process = Process(), pipe = Pipe(), output = Pipe()
            process.executableURL = URL(fileURLWithPath:"/Library/Frameworks/Python.framework/Versions/3.14/bin/python3.14")
            process.arguments = ["-I","-S","-B",Bundle.main.url(forResource:"local_host",withExtension:"py")!.path]
            #if EXISTING_TEST
            process.arguments! += [String(port), ProcessInfo.processInfo.environment["TEST_ROOT"]!]
            #endif
            process.environment = ["LC_ALL":"C","PATH":"/usr/bin:/bin:/opt/homebrew/bin:/usr/local/bin"]
            process.standardInput = pipe
            process.standardOutput = output
            process.standardError = FileHandle.nullDevice
            try process.run()
            try pipe.fileHandleForWriting.write(contentsOf:input)
            try pipe.fileHandleForWriting.close()
            var data = Data()
            if let receive {
                do {
                    while true {
                        let chunk = output.fileHandleForReading.availableData
                        if chunk.isEmpty { break }
                        try await receive(chunk)
                    }
                } catch {
                    try? output.fileHandleForReading.close()
                    if process.isRunning { process.terminate() }
                    process.waitUntilExit()
                    throw error
                }
            } else {
                data = output.fileHandleForReading.readDataToEndOfFile()
            }
            process.waitUntilExit()
            switch process.terminationStatus {
            case 12: throw Failure.ssh
            case 14: throw Failure.profile
            case 15: throw Failure.unsupported
            case 16: throw Failure.pending
            case 17: throw Failure.startup
            default: break
            }
            guard process.terminationStatus==0 else { throw Failure.listener }
            return data
        }.value
    }

    static func probe() async throws -> ExistingHost {
        let reply = try await exchange(Data("{}".utf8))
        guard let split = reply.firstIndex(of:10) else { throw Failure.listener }
        let owner = try JSONDecoder().decode(Identity.self,from:reply.prefix(upTo:split))
        let data = reply.dropFirst(split+1)
        let hash = SHA256.hash(data:data).map{String(format:"%02x",$0)}.joined()
        guard let version = contracts[hash], version.hasSuffix(owner.revision) else { throw Failure.unsupported }
        // Load the verified bytes, never navigate a second time to unverified HTML.
        let policy = """
        <meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' data:; connect-src mneme:; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
        """
        let guardScript = """
        <script>
        const transportFetch=window.fetch.bind(window)
        async function sameHost(){
          try{
            return (await transportFetch('mneme://local/check',{credentials:'omit',redirect:'error'})).ok
          }catch{return false}
        }
        let authenticated=false
        const badge=document.querySelector('#authState')
        const resetClient=()=>{authenticated=false;badge.textContent='未驗證 · 請載入對話'}
        document.querySelector('#key').addEventListener('input',()=>{
          resetClient()
          transportFetch('mneme://local/lock',{credentials:'omit'}).catch(()=>{})
        })
        window.fetch=async(path,options)=>{
          const key=document.querySelector('#key').value
          if(path!=='/api'||options?.method!=='POST'||!key||options.headers.Authorization!==key){
            resetClient();throw Error('endpoint')
          }
          if(!authenticated && JSON.parse(options.body).op!=='models')throw Error('login required')
          try{
            if(key!==document.querySelector('#key').value)throw Error('changed session')
            const response=await transportFetch('mneme://local/api',{method:'POST',body:JSON.stringify([key,options.body]),redirect:'error',credentials:'omit',signal:options.signal})
            if(document.querySelector('#key').value!==key)throw Error('session')
            if(response.ok && JSON.parse(options.body).op==='models'){
              const modelList=await response.clone().json()
              if(!Array.isArray(modelList.models) || typeof modelList.images!=='boolean' || !('default' in modelList) || !('repo' in modelList) || document.querySelector('#key').value!==key)throw Error('contract')
            }
            authenticated=response.ok
            badge.textContent=authenticated?'本機 Hub 已登入':'拒絕登入 · 請重新配對'
            return response
          }catch(error){ resetClient();throw error }
        }
        </script>
        """
        let desk = try String(contentsOf:Bundle.main.url(forResource:"desk",withExtension:"html")!,encoding:.utf8)
        let html = String(decoding:data,as:UTF8.self)
            .replacingOccurrences(of:"<meta charset=\"utf-8\">",with:"<meta charset=\"utf-8\">"+policy)
            .replacingOccurrences(of:"<script>",with:"<div id=\"authState\" role=\"status\" style=\"position:fixed;bottom:2px;left:8px;font-size:12px\">未驗證 · 請載入對話</div>"+guardScript+"<script>")
            .replacingOccurrences(of:"</html>",with:desk+"</html>")
        guard html.contains(desk), html.contains(policy), html.contains(guardScript) else { throw Failure.unsupported }
        return ExistingHost(identity:owner,version:version,html:html)
    }
}

// The first line frames the response. Forward NDJSON incrementally, including
// split header reads, without caching private histories or replaying a request.
@MainActor private final class LocalResponse {
    let job:WKURLSchemeTask
    let url:URL
    private var prefix = Data()
    private(set) var status = 0
    private(set) var started = false
    init(_ job:WKURLSchemeTask, _ url:URL) { self.job=job; self.url=url }

    func accept(_ bytes:Data) throws {
        if started { job.didReceive(bytes); return }
        prefix.append(bytes)
        guard let split=prefix.firstIndex(of:10) else {
            guard prefix.count<100 else { throw ExistingHost.Failure.unsupported }
            return
        }
        let parts=String(decoding:prefix.prefix(split),as:UTF8.self).split(separator:" ")
        guard parts.count==2, let code=Int(parts[0]) else { throw ExistingHost.Failure.unsupported }
        let headers=["Access-Control-Allow-Origin":String(ExistingHost.root.dropLast()),
                     "Cache-Control":"no-store","Content-Type":String(parts[1])]
        status=code
        started=true
        job.didReceive(HTTPURLResponse(url:url,statusCode:code,httpVersion:nil,headerFields:headers)!)
        if split+1<prefix.count { job.didReceive(prefix.dropFirst(split+1)) }
        prefix.removeAll()
    }
}

@MainActor final class LocalAPI:NSObject, WKURLSchemeHandler {
    let phone=Phone()
    var session:String?
    var identity:ExistingHost.Identity? {
        didSet {
            session=nil
            phone.stop()
            for task in pending.values { task.cancel() }
            pending.removeAll()
        }
    }
    private var pending = [ObjectIdentifier:Task<Void,Never>]()
    func webView(_ webView:WKWebView, stop urlSchemeTask:WKURLSchemeTask) {
        pending.removeValue(forKey:ObjectIdentifier(urlSchemeTask))?.cancel()
    }
    func webView(_ webView:WKWebView, start job:WKURLSchemeTask) {
        let id = ObjectIdentifier(job)
        let request = job.request
        guard let identity, let url = request.url, webView.url?.absoluteString == ExistingHost.root else {
            job.didFailWithError(URLError(.noPermissionsToReadFile)); return
        }
        pending[id] = Task {
            defer { if !Task.isCancelled { pending[id] = nil } }
            do {
                let response = LocalResponse(job,url)
                if url.absoluteString=="mneme://local/lock", request.httpMethod=="GET" {
                    phone.stop()
                    try response.accept(Data("200 text/plain\nok".utf8))
                } else if url.absoluteString=="mneme://local/check", request.httpMethod=="GET" {
                    guard try await ExistingHost.probe().identity==identity else { throw ExistingHost.Failure.listener }
                    try Task.checkCancellation()
                    try response.accept(Data("200 text/plain\nok".utf8))
                } else {
                    guard url.absoluteString=="mneme://local/api", request.httpMethod=="POST",
                          let raw=request.httpBody, var args=try JSONSerialization.jsonObject(with:raw) as? [String],
                          args.count==2 else { throw ExistingHost.Failure.unsupported }
                    #if !QA
                    guard let session, args[0]=="native-session" else { throw ExistingHost.Failure.listener }
                    args[0]=session
                    #endif
                    struct Packet:Encodable { let identity:ExistingHost.Identity; let request:[String] }
                    let input = try JSONEncoder().encode(Packet(identity:identity, request:args))
                    _ = try await ExistingHost.exchange(input) { chunk in
                        guard self.pending[id] != nil, self.identity==identity else { throw CancellationError() }
                        try response.accept(chunk)
                    }
                    try Task.checkCancellation()
                    if response.status==403 { phone.stop() }
                    if response.status==200, let json=try JSONSerialization.jsonObject(with:Data(args[1].utf8)) as? [String:Any],
                       json["op"] as? String=="models" {
                        do { try phone.login(args[0],identity) }
                        catch { Mac.delegate.status.stringValue="手機通道不可用" }
                    }
                }
                try Task.checkCancellation()
                guard response.started else { throw ExistingHost.Failure.listener }
                job.didFinish()
            } catch {
                if !Task.isCancelled {
                    phone.stop()
                    job.didFailWithError(URLError(.cannotConnectToHost))
                    Mac.delegate.status.stringValue = "主機驗證或連線中斷 · 請斷線重配，先讀回再操作"
                }
            }
        }
    }
}

extension Client {
    func openExisting(_ host:ExistingHost, session:String? = nil) {
        picker?.cancel()
        lifetime?.cancel()
        view.window?.title = "MnemeDock · 既有 Hub 8435 · "+host.version
        gateway.identity = host.identity
        gateway.session = session
        existing = host
        paired = ExistingHost.root
        allowVerifiedLoad = true
        view.loadHTMLString(host.html,baseURL:URL(string:paired))
        lifetime = Task { [weak self] in
            while !Task.isCancelled {
                do { try await Task.sleep(nanoseconds:2_000_000_000) } catch { return }
                if Task.isCancelled { return }
                if kill(host.pid,0) != 0 {
                    Mac.delegate.status.stringValue = "原主機已離線"
                    self?.home("原連線已結束，請重新核對主機")
                    return
                }
            }
        }
    }
}

// The current Hub issues a new bearer at each boot. Never reuse it for another listener.
@MainActor final class HostSupervisor {
    struct Session:Codable {
        let identity:ExistingHost.Identity
        let key:String
    }
    private let item:[String:Any] = [
        kSecClass as String:kSecClassGenericPassword,
        kSecAttrService as String:"io.github.juhjuhx.mnemedock.local",
        kSecAttrAccount as String:"current-hub"
    ]
    func save(_ session:Session) throws {
        let value=[kSecValueData as String:try JSONEncoder().encode(session)]
        let status=SecItemUpdate(item as CFDictionary,value as CFDictionary)
        if status==errSecItemNotFound {
            guard SecItemAdd(item.merging(value){_,new in new} as CFDictionary,nil)==errSecSuccess else {
                throw ExistingHost.Failure.vault
            }
        } else if status != errSecSuccess { throw ExistingHost.Failure.vault }
    }
    func connect() async throws -> (ExistingHost,String) {
        let reply=try await ExistingHost.exchange(Data(#"{"supervise":true}"#.utf8))
        let array=try JSONDecoder().decode(Response.self,from:reply)
        let id=array.identity
        let key:String
        if let fresh=array.key {
            key=fresh
            try save(Session(identity:id,key:key))
        } else {
            var query=item, result:CFTypeRef?
            query[kSecReturnData as String]=true
            let status=SecItemCopyMatching(query as CFDictionary,&result)
            if status==errSecItemNotFound { throw ExistingHost.Failure.legacy }
            guard status==errSecSuccess, let data=result as? Data else { throw ExistingHost.Failure.vault }
            let saved=try JSONDecoder().decode(Session.self,from:data)
            guard saved.identity==id else { throw ExistingHost.Failure.legacy }
            key=saved.key
        }
        let host=try await ExistingHost.probe()
        guard host.identity==id else { throw ExistingHost.Failure.listener }
        return (host,key)
    }
    struct Response:Decodable {
        let identity:ExistingHost.Identity
        let key:String?
        init(from decoder:Decoder) throws {
            var data=try decoder.unkeyedContainer()
            identity=try data.decode(ExistingHost.Identity.self)
            key=try data.decodeIfPresent(String.self)
        }
    }
}

extension Mac {
    func chooseExisting() {
        guard !busy, window.attachedSheet==nil else { return }
        if client.existing != nil {
            window.makeKeyAndOrderFront(nil)
            return
        }
        busy=true
        login.stringValue=""
        client.home()
        status.stringValue="正在連回工作台…"
        Task {
            defer { busy=false }
            do {
                let (host,key)=try await supervisor.connect()
                guard window.isVisible else { return }
                client.openExisting(host,session:key)
                status.stringValue="正在讀取原主機…"
            } catch {
                let reason:String
                switch error {
                case ExistingHost.Failure.profile: reason="找不到可用的本機主機設定或帳本，請檢查桌面存取權。"
                case ExistingHost.Failure.ssh: reason="此連線由遠端轉送，無法驗證本機主機。"
                case ExistingHost.Failure.unsupported: reason="部署檔無法讀取或版本不符。請確認桌面權限和原部署。"
                case ExistingHost.Failure.pending: reason="尚有使用中或待批准的工作，已保留現場。"
                case ExistingHost.Failure.startup: reason="原主機未完成啟動，請稍後重試。"
                case ExistingHost.Failure.vault: reason="請允許 MnemeDock 使用登入鑰匙圈後重試。"
                case ExistingHost.Failure.legacy: reason="此主機由舊入口獨立啟動。請先完成原工作，關閉舊主機再按開啟。"
                default: reason="無法確認本機主機的來源或連接埠，已停止登入。"
                }
                UserDefaults.standard.set(reason,forKey:"LastConnection")
                status.stringValue=reason
                window.title="MnemeDock · 連線未完成"
            }
        }
    }
    func loadWorkspace() {
        guard let current=client.existing else { return }
        client.view.callAsyncJavaScript("""
        const input=document.getElementById('key')
        input.hidden=true
        input.value='native-session'
        await resume()
        return authenticated
        """,arguments:[:],in:nil,in:.page) { result in
            guard self.client.existing?.identity==current.identity else { return }
            if case .success(let value)=result, value as? Bool==true {
                self.status.stringValue="已連線 · "+current.version
                self.window.title="MnemeDock · 工作台已就緒"
                UserDefaults.standard.set("ready-"+current.identity.revision,forKey:"LastConnection")
                UserDefaults.standard.set(Date(),forKey:"LastReadback")
                self.openButton.isHidden=true
                self.client.view.isHidden=false
            } else {
                UserDefaults.standard.set("readback-failed",forKey:"LastConnection")
                self.client.home()
                self.status.stringValue="未能讀回原工作台，請按開啟重試。"
            }
        }
    }
}
#endif
