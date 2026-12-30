#if QA
import AppKit
import WebKit
extension Mac {
    func validate(_ action:String,_ line:String) {
        if action == "stop" {
            guard line.hasPrefix("已停止") else { exit(2) }
            try? FileManager.default.removeItem(at:qaFolder!)
            print("Managed stop OK")
            exit(client.message == "PASS" ? 0 : 1)
        }
        guard let id = line.split(separator:" ").last, id.count == 32,
              login.stringValue.contains("Login:") else { print("Cannot verify isolated host");exit(3) }
        print("Connected",line.prefix(22))
        identity = String(id)
        pair()
        DispatchQueue.main.asyncAfter(deadline:.now()+35) { self.run("stop") }
    }
    func pair() {
        if ready && !identity.isEmpty {
            let id = identity
            identity = ""
            print("Pairing")
            self.client.view.evaluateJavaScript("document.querySelector('#pair').value='\(id)';document.querySelector('button').click()")
        }

    }
}
extension Client {
    func exercise(_ request:AttachmentPicker, _ panel:NSOpenPanel) -> Bool {
        do { return try testSelection(request,panel) }
        catch { request.cancel(); Mac.delegate.run("stop"); return true }
    }

    private func testSelection(_ request:AttachmentPicker, _ panel:NSOpenPanel) throws -> Bool {
        func check(_ valid:Bool) throws {
            if !valid { throw CocoaError(.fileReadUnknown) }
        }
        attempts += 1
        let n = attempts
        print("Attachment attempt",n)
        try check(panel.canChooseFiles && !panel.canChooseDirectories && !panel.allowsMultipleSelection)
        let folder = Mac.delegate.qaFolder!
        if n == 1 {
            for (ext,limit) in Client.attachmentLimits {
                let sample = folder.appendingPathComponent("limit."+ext.uppercased())
                try Data(count:limit).write(to:sample)
                try check(Client.permitted(sample))
                try Data(count:limit+1).write(to:sample)
                try check(!Client.permitted(sample))
            }
            try check(!Client.permitted(folder))
            try Data().write(to:folder.appendingPathComponent("limit.TXT"))
            let link = folder.appendingPathComponent("link.txt")
            try FileManager.default.createSymbolicLink(at:link,withDestinationURL:folder.appendingPathComponent("limit.TXT"))
            try check(!Client.permitted(link))
            let bad = folder.appendingPathComponent("blocked.html")
            try Data().write(to:bad)
            try check(!Client.permitted(bad))
            DispatchQueue.main.asyncAfter(deadline:.now()+0.6) {
                guard panel.sheetParent != nil else { return }
                panel.cancel(nil)
            }
            return false
        }
        let image = n == 3
        let url = folder.appendingPathComponent(image ? "sample.png" : "sample.txt")
        let png = Data(base64Encoded:"iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")!
        try (image ? png : Data("QA".utf8)).write(to:url)
        if n == 4 {
            view.evaluateJavaScript("offline()") { _,_ in request.selected(url) }
        } else {
            request.selected(url)
        }
        return true
    }

    func verify() {
        print("Verifying draft")
        let mac = Mac.delegate
        let token = String(mac.login.stringValue.split(separator:" ").last!)
        let clicks = Task {
            while !Task.isCancelled {
                try? await Task.sleep(nanoseconds:100_000_000)
                if !Task.isCancelled {
                    _ = try? await self.view.evaluateJavaScript("if(window.pickNext){window.pickNext=false;el('#attach').click()}")
                }
            }
        }
        view.callAsyncJavaScript("""
        const wait = async check=>{
            for(let n=0;n<180;n++){if(check())return;await new Promise(done=>setTimeout(done,50))}
            throw Error('timeout')
        }
        el('#key').value=token
        el('#resume').click()
        await wait(()=>!busy && host)
        const before=await api('conversations')
        let posts=0
        const original=window.fetch
        window.fetch=(url,opts)=>{if(opts?.method==='POST')posts++;return original(url,opts)}
        for(let n=1;n<=4;n++){
            window.pickNext=true
            await wait(()=>window.pickerCount===n)
            if(n===2 || n===3){
                await wait(()=>file.files.length===1 && !el('#remove').hidden)
                const part=await attachment(file.files[0])
                if(n===2 ? !part.suffix.endsWith('QA') : !part.image.startsWith('data:image/png;base64,')) throw Error('bytes')
                el('#remove').click()
            }
            if(file.files.length || !el('#remove').hidden) throw Error('unexpected file')
        }
        window.fetch=original
        if(posts || !disconnected) throw Error('offline or automatic POST')
        await connect()
        if(JSON.stringify(before)!==JSON.stringify(await api('conversations')))throw Error('unexpected send')
        for(const gate of ['', 'CONSUMED','WAITING','APPROVED','EXPIRED','CANCELLED']){
            for(const state of ['REQUESTED','DRAFT','RUNNING','FAILED','UNKNOWN_EXTERNAL_STATE','TURN_ENDED','REVIEW_PENDING','COMPLETED']){
                const expected=state==='REQUESTED' && gate && gate!=='CONSUMED'?gate:state
                if(displayPhase(state,gate)!==expected) throw Error('stale gate')
            }
        }
        download('answer.md','驗收')
        await wait(()=>window.exportOK)
        select(3)
        el('#repo').value='sample/project'
        el('#sha').value='a'.repeat(40)
        q.value='讀指定檔案列出三項待辦'
        btn.click()
        await wait(()=>!busy && el('#orders [data-job]'))
        const id=el('#orders [data-job]').dataset.job
        select(0)
        await resume()
        el('#orders [data-job]').click()
        await wait(()=>!busy && el('#detail').textContent.includes(id))
        const savedCid=cid
        el('#connections').click()
        await wait(()=>el('#operatorConnections .op-info'))
        el('#operatorConnections').close()
        el('#pin').click()
        await wait(()=>!busy && activeThread().pinned)
        el('#profile').click()
        await wait(()=>el('#profileDialog')?.textContent.includes('共 0 筆'))
        el('#profileDialog').close()
        el('#new').click()
        await wait(()=>!busy && cid && cid!==savedCid)
        if(file.files.length || q.value)throw Error('draft isolation')
        el('[data-thread="'+savedCid+'"]').click()
        await wait(()=>!busy && cid===savedCid && el('#orders [data-job]')?.dataset.job===id)
        return [cid,id,el('#orders').childElementCount]
        """, arguments:["token":token], in:nil, in:.page) { result in
            clicks.cancel()
            if case let .success(value) = result, let row=value as? [Any], row.count==3, row[2] as? Int == 1 {
                print("Attachment cancel/text/image/remove/offline, 48 states, download bytes, connections, pin, memory, same job PASS")
                print("Read back",row)
                self.message = "PASS"
            } else { print("Web journey failed") }
            mac.run("stop")
        }
    }
}
#endif
#if EXISTING_TEST
extension Client {
    func verifyExisting() {
        print("Loaded", existing!.version)
        Mac.delegate.qaFolder=URL(fileURLWithPath:ProcessInfo.processInfo.environment["TEST_ROOT"]!)
        let clicks = Task {
            while !Task.isCancelled {
                try? await Task.sleep(nanoseconds:100_000_000)
                _ = try? await self.view.evaluateJavaScript("if(window.pickNext){window.pickNext=false;el('#attach').click()}")
            }
        }
        view.callAsyncJavaScript("""
            if(location.origin!==expected) return 'wrong origin'
            if(!(await sameHost()))return 'version'
            el('#key').value='invalid'
            try { await api('models'); return 'accepted invalid login' }catch{}
            if(authenticated)return 'invalid pairing'
            el('#key').value='synthetic'
            try { await api('draft',{repo:'sample/project',sha:'b'.repeat(40),goal:'blocked'});return 'unauthenticated draft' }catch{}
            topic.value='test'
            await resume()
            if(!authenticated || !out.textContent.includes('synthetic'))return 'history'
            if(!phone){
                const wait=async f=>{
                    for(let n=0;n<100;n++){if(f())return;await new Promise(r=>setTimeout(r,50))}
                    throw Error('timeout')
                }
                el('#openInbox').click()
                await wait(()=>el('#qrStatus').textContent.includes('還沒有'))
                el('#qrNew').click()
                el('#qrRows textarea').value='one item'
                const send=[...document.querySelectorAll('#qrRows button')].find(b=>b.textContent==='送交主機批准')
                send.click()
                send.click()
                await wait(()=>el('#qrStatus').textContent.includes('PENDING'))
                const [item,...more]=await api('desk',{action:'list'})
                if(more.length || item.body!=='one item' || item.result)return 'inbox'
                if(!el('#qrRows').textContent.includes('批准並執行一次'))return 'approval'
                el('#qrClose').click()
                try {
                    await api('studio',{topic:' MnemeDock.QR2/Inbox ',body:'text',version:1})
                    return 'reserved inbox writable'
                }catch{}
                el('#key').value='synthetic'
                await resume()
                const [preserved]=await api('desk',{action:'list'})
                if(preserved?.id!==item.id || preserved.body!==item.body)return 'inbox changed'
                for(let i=1;i<=2;i++){
                    window.pickNext=true
                    await wait(()=>window.pickerCount===i)
                    if(i===1 && file.files.length)return 'cancel'
                }
                await wait(()=>file.files.length===1)
                if(!(await attachment(file.files[0])).suffix.endsWith('QA'))return 'bytes'
                el('#remove').click()
                download('answer.md','驗收')
                await wait(()=>window.exportOK)
            }
            const a=await api('draft',{repo:'sample/project',sha:'a'.repeat(40),goal:'synthetic only'})
            const list=await api('jobs')
            if(!a.id || list.length!==1 || list[0].id!==a.id || list[0].state!=='DRAFT')return 'draft'
            el('#key').value=''
            resetClient()
            return 'PASS'
            """,arguments:["expected":String(ExistingHost.root.dropLast()),"phone":ProcessInfo.processInfo.environment["TEST_PHONE"]=="1"],in:nil,in:.page) { result in
                clicks.cancel()
                if case let .success(value) = result, value as? String == "PASS" {
                    print("Origin, rejection, login, history, draft and readback PASS")
                    if ProcessInfo.processInfo.environment["TEST_PHONE"]=="1" {
                        self.gateway.phone.action(false)
                        let signal=Mac.delegate.qaFolder!.appendingPathComponent("revoke")
                        DispatchQueue.global(qos:.userInitiated).async {
                            for _ in 0..<1440 {
                                if FileManager.default.fileExists(atPath:signal.path) {
                                    DispatchQueue.main.async {
                                        print("Request Mac revocation")
                                        self.gateway.phone.action(true)
                                    }
                                    return
                                }
                                Thread.sleep(forTimeInterval:0.25)
                            }
                        }
                        return
                    }
                    print("Inbox double click, attachment cancel, selection and download PASS")
                    if let folder=ProcessInfo.processInfo.environment["TEST_EVIDENCE"], !folder.isEmpty {
                        let path=URL(fileURLWithPath:folder).appendingPathComponent(self.existing!.version.prefix(2)+".png")
                        self.view.takeSnapshot(with:nil) { image,_ in
                            guard let data=image?.tiffRepresentation,
                                  let png=NSBitmapImageRep(data:data)?.representation(using:.png,properties:[:])
                            else { exit(10) }
                            do { try png.write(to:path,options:.withoutOverwriting); exit(0) } catch { exit(11) }
                        }
                        return
                    }
                    exit(0)
                }
                print("Synthetic test failed",result)
                exit(9)
            }
    }
}
#endif
