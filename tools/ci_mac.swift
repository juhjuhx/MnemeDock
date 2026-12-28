import AppKit

// Only the app unpacked by this job may be closed. Do not address by Bundle ID.
let bundle = URL(fileURLWithPath: CommandLine.arguments[1]).resolvingSymlinksInPath()
func match() -> NSRunningApplication? {
    NSWorkspace.shared.runningApplications.first {
        $0.bundleURL?.resolvingSymlinksInPath().path == bundle.path
    }
}
let deadline = Date().addingTimeInterval(35)
while match()?.isFinishedLaunching != true && Date() < deadline {
    RunLoop.current.run(until: Date().addingTimeInterval(0.2))
}
guard let candidate = match(), candidate.isFinishedLaunching, candidate.terminate() else {
    fatalError("Installed app launch failed")
}
while !candidate.isTerminated && Date() < deadline {
    RunLoop.current.run(until: Date().addingTimeInterval(0.2))
}
guard candidate.isTerminated else { fatalError("Installed app did not stop") }
print("Installed Mac app launched and stopped")
