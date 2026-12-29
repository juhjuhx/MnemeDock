import UIKit
@main final class Mobile: UIResponder, UIApplicationDelegate {
    var window: UIWindow?
    let client = Client()
    func application(_ application: UIApplication,
                     didFinishLaunchingWithOptions options: [UIApplication.LaunchOptionsKey: Any]?) -> Bool {
        let win = UIWindow(frame:UIScreen.main.bounds)
        let controller = UIViewController()
        controller.view.backgroundColor = .systemBackground
        controller.view.addSubview(client.view)
        client.view.translatesAutoresizingMaskIntoConstraints = false
        let safe = controller.view.safeAreaLayoutGuide
        NSLayoutConstraint.activate([
            client.view.topAnchor.constraint(equalTo:safe.topAnchor),
            client.view.bottomAnchor.constraint(equalTo:safe.bottomAnchor),
            client.view.leadingAnchor.constraint(equalTo:safe.leadingAnchor),
            client.view.trailingAnchor.constraint(equalTo:safe.trailingAnchor)])
        win.rootViewController = controller
        window = win
        win.makeKeyAndVisible()
        return true
    }
}
