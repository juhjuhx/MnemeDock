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
    func verify() {
        print("Verifying draft")
        let mac = Mac.delegate
        let token = String(mac.login.stringValue.split(separator:" ").last!)
        view.callAsyncJavaScript("""
        const wait = async check=>{
            for(let n=0;n<80;n++){if(check())return;await new Promise(done=>setTimeout(done,50))}
            throw Error('timeout')
        }
        el('#key').value=token
        el('#resume').click()
        await wait(()=>!busy && host)
        for(const gate of ['EXPIRED','CANCELLED']){
            for(const state of ['RUNNING','FAILED','UNKNOWN_EXTERNAL_STATE','REVIEW_PENDING','COMPLETED']){
                if(displayPhase(state,gate)!==state) throw Error('stale gate')
            }
            if(displayPhase('REQUESTED',gate)!==gate) throw Error('missing gate')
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
        return [cid,id,el('#orders').childElementCount]
        """, arguments:["token":token], in:nil, in:.page) { result in
            if case let .success(value) = result, let row=value as? [Any], row.count==3, row[2] as? Int == 1 {
                print("Read back",row)
                self.message = "PASS"
            } else { print("Web journey failed") }
            mac.run("stop")
        }
    }
}
#endif
