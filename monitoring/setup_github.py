"""Configure HW7 Actions from a Terminal with an existing gh login; never log keys."""
import json
import os
import subprocess
from pathlib import Path
from observability.instrument import load_env

REPO = 'shirazcse-design/cartwheel-homeworks'

def main():
    root = Path(__file__).resolve().parents[1]
    load_env()
    names = ('LANGFUSE_PUBLIC_KEY', 'LANGFUSE_SECRET_KEY', 'ANTHROPIC_API_KEY')
    missing = [name for name in names + ('LANGFUSE_HOST',) if not os.environ.get(name)]
    if missing:
        raise SystemExit('Missing required variables: ' + ', '.join(missing))
    def gh(*args, value=None):
        result = subprocess.run(['gh', *args], input=value, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if result.returncode:
            raise SystemExit('GitHub setup failed for ' + args[0] + '; check gh auth status in this Terminal. No secret values were printed.')
    gh('api', 'user')
    for name in names:
        gh('secret', 'set', name, '--repo', REPO, value=os.environ[name])
        print('Configured secret: ' + name)
    gh('variable', 'set', 'LANGFUSE_HOST', '--repo', REPO, value=os.environ['LANGFUSE_HOST'])
    config = json.loads((root / 'monitoring/config.json').read_text())
    enabled = config.get('schedule', {}).get('enabled', False)
    gh('variable', 'set', 'HW7_MONITOR_ENABLED', '--repo', REPO, value=str(enabled).lower())
    print('Configured LANGFUSE_HOST and HW7_MONITOR_ENABLED=' + str(enabled).lower())
    print('No model calls were made. Push the workflow before dispatching it.')

if __name__ == '__main__':
    main()
