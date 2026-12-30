"""Private Mac process adapter. No profile, shell, agent or provider inheritance."""
import os
import sys
from pathlib import Path

if sys.version_info < (3, 11):
    sys.exit('需要 Python 3.11+')
root = Path(__file__).resolve().parent
sys.path.insert(0, str(root.parent if root.name == "app" else root))
import launch
import hub


def offline(event, args):
    if event in ('socket.connect', 'socket.getaddrinfo', 'subprocess.Popen', 'os.system'):
        raise PermissionError('隔離 Hub 未開放模型、外連或執行器')


def main(action):
    os.umask(0o077)
    folder = Path(os.environ['DOCK_HOME'])
    os.environ.update(DOCK_APP='1', DOCK_OPERATOR_ADMIN='yes', DOCK_AGENT='offline', DOCK_API_BASE='http://127.0.0.1:1/v1')
    port = launch.port_number()
    state, version, instance = launch.probe(folder, port)
    if state == 'offline':
        if action == 'start':
            revision = launch.build_id()
            sys.addaudithook(offline)
            hub.serve(revision=revision)
        else:
            print('隔離 Hub 離線')
    elif state != 'ours' or version != launch.build_id():
        sys.exit('埠已占用或版本、身分不符，拒絕操作')
    elif action == 'stop':
        launch.manage(folder, True)
    else:
        print('隔離 Hub', version[:12], '配對', instance)


if __name__ == '__main__':
    main(sys.argv[1])
