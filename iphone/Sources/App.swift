// The window: the Resurrect queues, the switch, the warning and the last
// jobs. The app announces nothing until the switch is turned on, and quits
// when its window is closed, which ends the announcement.

import AppKit
import SwiftUI
import SystemConfiguration

func privateNames() -> [String] {
    var names: [String] = [NSUserName()]
    if let computer = SCDynamicStoreCopyComputerName(nil, nil) {
        names.append(computer as String)
    }
    if let local = SCDynamicStoreCopyLocalHostName(nil) {
        names.append(local as String)
    }
    return names.filter { !$0.isEmpty }
}

func localHostName() -> String {
    if let local = SCDynamicStoreCopyLocalHostName(nil) {
        return local as String
    }
    return ""
}

final class Model: ObservableObject {
    static let shared = Model()

    @Published var queues: [Queue] = []
    @Published var onQueue: String? = nil
    @Published var message: String? = nil
    @Published var jobs: [JobLine] = []

    private let announcer = Announcer()
    private var timer: Timer? = nil

    init() {
        announcer.onError = { [weak self] code in
            self?.onQueue = nil
            self?.jobs = []
            self?.message = Texts.registerFailed(code)
        }
    }

    func refresh() {
        queues = readQueues().filter(isResurrect)
        if let on = onQueue, !(queues.contains { $0.name == on && $0.isShared }) {
            turnOff()
        }
        if let on = onQueue {
            jobs = readJobs(on)
        }
    }

    func name(_ q: Queue) -> String {
        return serviceName(q, privateNames: privateNames())
    }

    func turnOn(_ q: Queue) {
        turnOff()
        message = nil
        var full = q
        full.uuid = readUUID(q.name)
        let host = localHostName()
        guard !host.isEmpty, let txt = try? workingTXT(full, localHostName: host) else {
            message = Texts.txtFailed
            return
        }
        let error = announcer.start(name: name(q), txt: txtRecordBytes(txt))
        if error != 0 {
            message = Texts.registerFailed(error)
            return
        }
        onQueue = q.name
        jobs = readJobs(q.name)
        timer = Timer.scheduledTimer(withTimeInterval: 5, repeats: true) { [weak self] _ in
            guard let self = self, let on = self.onQueue else { return }
            self.jobs = readJobs(on)
        }
    }

    func turnOff() {
        announcer.stop()
        timer?.invalidate()
        timer = nil
        onQueue = nil
        jobs = []
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate {
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        return true
    }

    func applicationWillTerminate(_ notification: Notification) {
        Model.shared.turnOff()
    }
}

struct QueueRow: View {
    @EnvironmentObject var model: Model
    let queue: Queue

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(model.name(queue)).font(.headline)
            if !queue.isShared {
                Text(Texts.sharingOff)
                    .fixedSize(horizontal: false, vertical: true)
            } else if model.onQueue == queue.name {
                Text(Texts.showingNow)
                Button(Texts.stopButton) { model.turnOff() }
                    .controlSize(.large)
            } else {
                Button(Texts.showButton) { model.turnOn(queue) }
                    .controlSize(.large)
                    .buttonStyle(.borderedProminent)
            }
            if model.onQueue == queue.name {
                Text(Texts.warningOn).foregroundColor(.red)
                ForEach(model.jobs) { job in
                    Text("Job \(job.id): \(job.state), \(job.time.formatted(date: .omitted, time: .shortened))")
                        .font(.system(.body, design: .monospaced))
                }
                Text(Texts.jobDoneNote).font(.footnote)
            }
        }
        .padding(.vertical, 6)
    }
}

struct ContentView: View {
    @EnvironmentObject var model: Model

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            if model.queues.isEmpty {
                Text(Texts.noQueue)
            } else {
                Text(Texts.howTo)
                ForEach(model.queues, id: \.name) { queue in
                    QueueRow(queue: queue)
                }
            }
            if let message = model.message {
                Text(message).foregroundColor(.red)
            }
            Spacer()
        }
        .padding(20)
        .frame(minWidth: 440, maxWidth: .infinity, minHeight: 260, alignment: .topLeading)
        .onAppear { model.refresh() }
        .onReceive(NotificationCenter.default.publisher(
            for: NSApplication.didBecomeActiveNotification)) { _ in model.refresh() }
    }
}

@main
struct SharingApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) var delegate
    @StateObject private var model = Model.shared

    var body: some Scene {
        WindowGroup("printagain iPhone Sharing") {
            ContentView().environmentObject(model)
        }
    }
}
