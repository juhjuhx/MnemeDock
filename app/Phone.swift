import AppKit
import CoreImage

@MainActor final class Phone {
    private var process:Process?
    private var input:FileHandle?
    private var alert:NSAlert?
    private var session:Data?
    private var discovery:NetService?
    private var folder:URL {
        #if EXISTING_TEST
        return URL(fileURLWithPath:ProcessInfo.processInfo.environment["TEST_ROOT"]!).appendingPathComponent("phone")
        #else
        return FileManager.default.urls(for:.applicationSupportDirectory,in:.userDomainMask)[0]
            .appendingPathComponent("MnemeDock-InternalQA/Phone")
        #endif
    }
    func stop() {
        session=nil
        discovery?.stop()
        discovery=nil
        if let sheet=alert?.window { sheet.sheetParent?.endSheet(sheet) }
        alert=nil
        if let owned=process, owned.isRunning { owned.terminate() }
        try? input?.close()
        input=nil
        process=nil
    }
    private func send(_ line:String) {
        do {
            guard let input else { throw CocoaError(.fileNoSuchFile) }
            try input.write(contentsOf:Data((line+"\n").utf8))
        } catch {
            Mac.delegate.status.stringValue="手機通道未啟動，請重新載入對話"
        }
    }
    func login(_ key:String, _ owner:ExistingHost.Identity) throws {
        struct Session:Encodable { let identity:ExistingHost.Identity; let login:String }
        let encoder=JSONEncoder()
        encoder.outputFormatting = .sortedKeys
        let data=try encoder.encode(Session(identity:owner,login:key))
        if data != session { stop(); session=data }
        if FileManager.default.fileExists(atPath:folder.appendingPathComponent("device").path) {
            try start()
        }
    }
    private func start() throws {
        if process?.isRunning == true { return }
        guard let session else { throw CocoaError(.fileNoSuchFile) }
        let p=Process(), pipe=Pipe(), out=Pipe()
        p.executableURL=URL(fileURLWithPath:"/Library/Frameworks/Python.framework/Versions/3.14/bin/python3.14")
        p.arguments=["-I","-S","-B",Bundle.main.url(forResource:"phone",withExtension:"py")!.path,folder.path]
        #if EXISTING_TEST
        p.arguments! += [String(ExistingHost.port),ProcessInfo.processInfo.environment["TEST_ROOT"]!]
        #endif
        p.environment=["LC_ALL":"C","PATH":"/usr/bin:/bin"]
        p.standardInput=pipe
        p.standardOutput=out
        p.standardError=FileHandle.nullDevice
        try p.run()
        process=p
        input=pipe.fileHandleForWriting
        try input?.write(contentsOf:session+Data([10]))
        // Keep blocking pipe reads off the UI and Swift cooperative executor.
        DispatchQueue.global(qos:.utility).async {
            var buffer=Data()
            while true {
                let bytes=out.fileHandleForReading.availableData
                if bytes.isEmpty { break }
                buffer.append(bytes)
                while let end=buffer.firstIndex(of:10) {
                    let line=String(decoding:buffer[..<end],as:UTF8.self)
                    buffer.removeSubrange(...end)
                    DispatchQueue.main.async { self.receive(line,from:p) }
                }
            }
            DispatchQueue.main.async {
                if self.process === p {
                    self.process=nil
                    self.stop()
                    Mac.delegate.status.stringValue="手機連線未開啟 · 請確認區域網路權限後重新配對"
                }
            }
        }
    }
    private func receive(_ line:String,from p:Process) {
        guard self.process === p else { return }
        if line.hasPrefix("lan:") {
            if discovery == nil {
                let service=NetService(domain:"local.",type:"_mnemedock._tcp.",
                                       name:"MD-"+String(line.dropFirst(4)),port:19436)
                service.publish()
                discovery=service
            }
            Mac.delegate.status.stringValue="手機連線已就緒 · 請使用相同的私人網路"
        } else if ["legacy","offline","busy"].contains(line) {
            discovery?.stop()
            discovery=nil
            if line=="legacy" { Mac.delegate.status.stringValue="舊版配對 · 重新掃碼即可改用區網直連" }
            else if line=="busy" { Mac.delegate.status.stringValue="手機連線暫時被占用，請稍後重試" }
            else { Mac.delegate.status.stringValue="手機直連未啟用 · 請連上同一個私人網路再配對" }
        }
        else if line=="paired" {
            let sheet=alert?.window
            alert=nil
            if let sheet { sheet.sheetParent?.endSheet(sheet) }
            Mac.delegate.status.stringValue="邀請已使用 · 已配對一部手機 · 可存草稿"
        } else if line.hasPrefix("MD3:") { show(line) }
    }
    func devices() {
        guard alert == nil, Mac.delegate.window.attachedSheet == nil else { return }
        let entry = try? String(contentsOf:folder.appendingPathComponent("device"),encoding:.utf8)
        let saved = entry != nil
        let scope = entry?.hasPrefix("MD3:") == true ? "可讀回及提交待批准草稿" : "舊版唯讀，請重新配對"
        let sheet = NSAlert()
        sheet.messageText = saved ? "已授權 1 部手機" : "尚未配對手機"
        sheet.informativeText = saved ? "Android · \(scope)。重新連線只會恢復本機接收服務，手機仍需原授權。" : "請先載入對話，兩端連上同一私人網路後建立邀請。"
        sheet.addButton(withTitle:"關閉")
        sheet.addButton(withTitle:saved ? "重新連線" : "建立邀請")
        if saved { sheet.addButton(withTitle:"撤銷手機") }
        sheet.beginSheetModal(for:Mac.delegate.window) { [weak self] result in
            guard let self else { return }
            if result == .alertThirdButtonReturn { self.action(true) }
            if result == .alertSecondButtonReturn {
                if !saved { self.action(false); return }
                do {
                    try self.start()
                    Mac.delegate.status.stringValue="正在核對手機連線…"
                    self.send("status")
                } catch { Mac.delegate.status.stringValue="請先在 Mac 登入並載入對話" }
            }
        }
    }
    func action(_ revoke:Bool) {
        if revoke {
            // Invalidate the device locally even when the control pipe is unavailable.
            let owned=process
            stop()
            owned?.waitUntilExit()
            do {
                let file=folder.appendingPathComponent("device")
                if FileManager.default.fileExists(atPath:file.path) { try FileManager.default.removeItem(at:file) }
                Mac.delegate.status.stringValue="此 Mac 不再記住手機，若要再配對請重新載入對話"
            } catch { Mac.delegate.status.stringValue="無法撤銷，請檢查資料夾權限" }
            return
        }
        guard alert==nil else { return }
        do { try start(); send("invite") }
        catch { Mac.delegate.status.stringValue="請先連線既有 Hub，登入並載入對話" }
    }
    static func image(_ code:String) -> NSImage? {
        guard let qr=CIFilter(name:"CIQRCodeGenerator") else { return nil }
        qr.setValue(Data(code.utf8),forKey:"inputMessage")
        qr.setValue("M",forKey:"inputCorrectionLevel")
        guard let raw=qr.outputImage else { return nil }
        let border=raw.extent.insetBy(dx:-4,dy:-4)
        let image=raw.composited(over:CIImage(color:.white).cropped(to:border))
            .transformed(by:CGAffineTransform(scaleX:6,y:6))
        guard let cg=CIContext().createCGImage(image,from:image.extent) else { return nil }
        return NSImage(cgImage:cg,size:image.extent.size)
    }
    private func show(_ code:String) {
        guard alert==nil, let image=Self.image(code) else { return }
        #if EXISTING_TEST
        if ProcessInfo.processInfo.environment["TEST_PHONE"]=="1" {
            let canvas=NSImage(size:NSSize(width:640,height:480))
            canvas.lockFocus()
            NSColor.white.setFill()
            NSRect(x:0,y:0,width:640,height:480).fill()
            image.draw(at:NSPoint(x:(640-image.size.width)/2,y:(480-image.size.height)/2),
                       from:.zero,operation:.copy,fraction:1)
            canvas.unlockFocus()
            let data=NSBitmapImageRep(data:canvas.tiffRepresentation!)!.representation(using:.png,properties:[:])!
            try! data.write(to:folder.appendingPathComponent("camera.png"),options:.atomic)
            // An unattended camera fixture must not present a live pairing
            // sheet to the desktop user or consume their Return key.
            return
        }
        #endif
        let dialog=NSAlert()
        dialog.window.sharingType = .none
        alert=dialog
        dialog.messageText="用 Android 的 MnemeDock 掃碼"
        dialog.informativeText="兩端請連上同一個私人網路。60 秒內有效，僅限一部手機。掃碼將取代舊裝置，可讀取對話、工單、收件匣及提交待批准草稿。請勿截圖分享。"
        dialog.accessoryView=NSImageView(image:image)
        dialog.addButton(withTitle:"關閉並作廢")
        dialog.beginSheetModal(for:Mac.delegate.window) { [weak self] _ in
            if self?.alert === dialog { self?.alert=nil; self?.send("cancel"); Mac.delegate.status.stringValue="邀請已取消" }
        }
        DispatchQueue.main.asyncAfter(deadline:.now()+60) { [weak self,weak dialog] in
            if let dialog, self?.alert === dialog {
                self?.alert=nil
                self?.send("cancel")
                dialog.window.sheetParent?.endSheet(dialog.window)
                Mac.delegate.status.stringValue="邀請已到期 · 請重新建立"
            }
        }
    }
}
