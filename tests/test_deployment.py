"""Exercise deployment failure/rollback without touching real services or networking."""
import os
from pathlib import Path
import subprocess
import sys

import pytest

SCRIPT=Path(__file__).resolve().parents[1]/'ops/svagent-update.sh'


@pytest.mark.skipif(sys.platform=='win32',reason='Linux server updater (bash, symlinks, systemctl); runs on Linux CI and the server')
@pytest.mark.parametrize('failure',['install','health','signal','none'])
def test_release_activation_and_rollback(tmp_path,failure):
    root=tmp_path/'root';config=tmp_path/'config';bin_dir=tmp_path/'bin'
    for p in (root/'app',root/'releases/old',config,bin_dir):p.mkdir(parents=True,exist_ok=True)
    (root/'releases/old/.revision').write_text('old\n')
    (root/'current').symlink_to(root/'releases/old')
    (config/'branch').write_text('codex/backend-ausbau\n')
    def executable(name,text):
        p=bin_dir/name;p.write_text('#!/bin/bash\nset -eu\n'+text);p.chmod(0o755)
    executable('git','''case "$*" in
 *"remote get-url origin"*) echo git@github.com:Samuelk0nrad/sv-ki-challenge.git;;
 *"fetch -q origin"*) :;;
 *"rev-parse FETCH_HEAD"*) echo new;;
 *"archive new"*) tar -cf - --files-from /dev/null;;
 *) exit 99;; esac
''')
    executable('python3',f'''if [ "$1" = -m ] && [ "$2" = venv ]; then
 mkdir -p "$3/bin"; cp "$TEST_PYTHON_STUB" "$3/bin/python"
else exec {sys.executable} "$@"; fi
''')
    stub=tmp_path/'python-stub'
    stub.write_text('#!/bin/bash\n[ "$FAILURE" != install ]\n');stub.chmod(0o755)
    executable('systemctl','echo "$*" >> "$TEST_SERVICE_LOG"')
    executable('curl','''if [ "$FAILURE" = signal ] && [ "$(cat "$SV_DEPLOY_ROOT/current/.revision")" = new ]; then kill -TERM "$(cat "$TEST_PID_FILE")"; exit 22; fi
if [ "$FAILURE" = health ] && [ "$(cat "$SV_DEPLOY_ROOT/current/.revision")" = new ]; then exit 22; fi
printf '%s' '{"status":"ok","runtime_ready":true,"knowledge_ready":true,"version":"0.2.0"}'
''')
    executable('sleep',':')
    executable('flock',':')
    executable('timeout','shift; exec \"$@\"')
    env={**os.environ,'PATH':str(bin_dir)+os.pathsep+os.environ['PATH'],
        'SV_DEPLOY_ROOT':str(root),'SV_DEPLOY_CONFIG':str(config),'SV_DEPLOY_LOCK':str(tmp_path/'lock'),
        'TEST_PID_FILE':str(tmp_path/'pid'),'FAILURE':failure,'TEST_PYTHON_STUB':str(stub),'TEST_SERVICE_LOG':str(tmp_path/'services')}
    process=subprocess.Popen(['bash',str(SCRIPT)],env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    (tmp_path/'pid').write_text(str(process.pid))
    stdout,stderr=process.communicate(timeout=20)
    result=subprocess.CompletedProcess(process.args,process.returncode,stdout,stderr)
    assert 'Preparing release' in result.stdout, result.stderr
    if failure=='none':
        assert result.returncode==0,result.stderr
        assert (root/'current/.revision').read_text(encoding='utf-8').strip()=='new'
    else:
        assert result.returncode!=0
        assert (root/'current/.revision').read_text(encoding='utf-8').strip()=='old'
        if failure=='install':assert not (tmp_path/'services').exists()
        else:assert (tmp_path/'services').read_text(encoding='utf-8').count('restart svagent')==2
