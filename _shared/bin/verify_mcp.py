#!/usr/bin/python3
"""Exercise the configured stdio server and launch its configured browser."""
import json
import os
from pathlib import Path
import select
import signal
import subprocess
import tempfile
import time

config=Path('/root/.gemini/config/mcp_config.json')
server=json.loads(config.read_text())['mcpServers']['chrome-devtools-headless']
with tempfile.TemporaryFile() as err:
    proc=subprocess.Popen([server['command'],*server['args']],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                          stderr=err,start_new_session=True,bufsize=0)
    buf=b''
    def send(method,params,seq=None):
        msg={'jsonrpc':'2.0','method':method,'params':params}
        if seq is not None:msg['id']=seq
        proc.stdin.write((json.dumps(msg)+'\n').encode());proc.stdin.flush()
    def receive(seq):
        global buf
        deadline=time.monotonic()+80
        while True:
            while b'\n' in buf:
                line,buf=buf.split(b'\n',1)
                msg=json.loads(line)
                if msg.get('id')==seq:
                    if 'error' in msg:raise RuntimeError(msg['error'])
                    return msg['result']
            timeout=deadline-time.monotonic()
            if timeout<=0 or not select.select([proc.stdout],[],[],timeout)[0]:raise TimeoutError('MCP response timeout')
            chunk=os.read(proc.stdout.fileno(),65536)
            if not chunk:
                err.seek(0);raise RuntimeError(err.read()[-1000:].decode(errors='replace'))
            buf+=chunk
    try:
        send('initialize',{'protocolVersion':'2025-03-26','capabilities':{},'clientInfo':{'name':'hq-verifier','version':'1'}},1)
        hello=receive(1);assert hello['protocolVersion'] and 'tools' in hello['capabilities']
        send('notifications/initialized',{})
        send('tools/list',{},2)
        listing=receive(2)['tools'];assert listing and any(t['name']=='list_pages' for t in listing)
        print('MCP initialize/initialized/tools/list:',len(listing),'tools',flush=True)
        send('tools/call',{'name':'list_pages','arguments':{}},3)
        pages=receive(3)
        if pages.get('isError') or not pages.get('content'):
            raise RuntimeError('Browser launch: '+str(pages)[:1500])
        print('Browser list_pages:',str(pages['content'])[:240])
    finally:
        proc.stdin.close()
        try:proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid,signal.SIGTERM);proc.wait(timeout=8)
