"""Local alternative when Colab GPU is unavailable. Run in a private terminal."""
import getpass
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import requests

ROOT=Path(__file__).resolve().parent

def main():
    if not shutil.which('ollama'):
        raise SystemExit('Install Ollama from https://ollama.com first, then rerun this launcher.')
    try:
        requests.get('http://127.0.0.1:11434/api/tags',timeout=3).raise_for_status()
    except requests.RequestException:
        raise SystemExit('Open Ollama (or run ollama serve), then rerun this launcher.')
    subprocess.run(['ollama','pull','llama3.1:8b-instruct-q4_K_M'],check=True)
    subprocess.run(['ollama','create','leasemate-bond:8b','-f',str(ROOT/'Modelfile')],check=True)
    env=os.environ.copy()
    for name in ['ASI_ONE_API_KEY','AGENT_SEED_PHRASE']:
        if not env.get(name):env[name]=getpass.getpass(name+': ').strip().rstrip('\\')
        if not env[name]:raise SystemExit('A private credential was empty.')
    token=env.pop('AGENTVERSE_API_KEY',None) or getpass.getpass('Current AGENTVERSE_API_KEY: ').strip().rstrip('\\')
    env['BOND_MODEL']='leasemate-bond:8b'
    env['OLLAMA_URL']='http://127.0.0.1:11434'
    log=ROOT/'agent.log'
    with log.open('w') as output:
        process=subprocess.Popen([sys.executable,'-u','agent.py'],cwd=ROOT,env=env,stdout=output,stderr=subprocess.STDOUT)
        try:
            for _ in range(100):
                if process.poll() is not None:raise RuntimeError('Agent stopped. Check the private agent.log.')
                try:
                    if requests.get('http://127.0.0.1:8001/agent_info',timeout=1).ok:break
                except requests.RequestException:pass
                time.sleep(1)
            else:raise RuntimeError('Agent was not ready. Check agent.log.')
            response=requests.post('http://127.0.0.1:8001/connect',json={'user_token':token,'agent_type':'mailbox'},timeout=90)
            if not response.ok or not response.json().get('success'):raise RuntimeError('Mailbox registration failed; use a current Agentverse token.')
            token=None
            address=(ROOT/'agent_address.txt').read_text().strip()
            print('Ready: https://asi1.ai/ai/'+address)
            print('Keep this terminal and Ollama running. Ctrl-C stops the agent. Reuse your original seed to keep the identity.')
            process.wait()
        finally:
            if process.poll() is None:
                process.terminate()
                try:process.wait(timeout=15)
                except subprocess.TimeoutExpired:process.kill()

if __name__=='__main__':
    try:main()
    except KeyboardInterrupt:print('\nAgent stopped.')
