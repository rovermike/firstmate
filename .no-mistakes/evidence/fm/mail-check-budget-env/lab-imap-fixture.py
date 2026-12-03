#!/usr/bin/env python3
"""Disposable TLS IMAP fixture for driving bin/fm-mail.sh poll.

Serves just enough IMAP4rev1 for fm-mail.py: greeting, LOGIN, SELECT INBOX
with a UIDVALIDITY, UID SEARCH UNSEEN, UID FETCH BODY.PEEK[HEADER], LOGOUT.
Mailbox contents come from a text file (one uid per line) so a test turn can
make the mailbox quiet or busy between polls. --select-delay stalls the
SELECT reply, which is what an occasionally-slow Gmail read looks like.
"""
import argparse, os, socket, ssl, sys, threading, time

ap = argparse.ArgumentParser()
ap.add_argument('--cert', required=True)
ap.add_argument('--key', required=True)
ap.add_argument('--mailbox', required=True)   # file: one uid per line
ap.add_argument('--uidvalidity', default='30001')
ap.add_argument('--select-delay', type=float, default=0.0)
ap.add_argument('--log', default='')
a = ap.parse_args()

def log(msg):
    if a.log:
        with open(a.log, 'a') as f:
            f.write(msg + '\n')

ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.load_cert_chain(a.cert, a.key)

srv = socket.socket()
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(('127.0.0.1', 0))
srv.listen(8)
print(srv.getsockname()[1], flush=True)

def uids():
    try:
        with open(a.mailbox) as f:
            return [l.strip() for l in f if l.strip()]
    except OSError:
        return []

def handle(conn):
    f = conn.makefile('rwb')
    f.write(b'* OK [CAPABILITY IMAP4rev1] fm-mail-check lab fixture ready\r\n')
    f.flush()
    while True:
        line = f.readline()
        if not line:
            return
        text = line.decode('utf-8', 'replace').strip()
        log('C: ' + (text.split(' LOGIN ')[0] + ' LOGIN <redacted>' if ' LOGIN ' in text else text))
        tag, _, rest = text.partition(' ')
        up = rest.upper()
        if up.startswith('CAPABILITY'):
            f.write(b'* CAPABILITY IMAP4rev1\r\n' + tag.encode() + b' OK CAPABILITY done\r\n')
        elif up.startswith('LOGIN'):
            f.write(tag.encode() + b' OK LOGIN done\r\n')
        elif up.startswith('SELECT'):
            if a.select_delay:
                time.sleep(a.select_delay)
            n = len(uids())
            f.write(('* %d EXISTS\r\n* 0 RECENT\r\n* OK [UIDVALIDITY %s] ok\r\n%s OK [READ-WRITE] SELECT done\r\n'
                     % (n, a.uidvalidity, tag)).encode())
        elif up.startswith('UID SEARCH'):
            f.write(('* SEARCH %s\r\n%s OK UID SEARCH done\r\n' % (' '.join(uids()), tag)).encode())
        elif up.startswith('UID FETCH'):
            uid = up.split()[2]
            hdr = ('From: lab-sender@example.invalid\r\nSubject: lab message %s\r\n'
                   'Date: Thu, 03 Dec 2026 12:00:00 +0000\r\n\r\n' % uid).encode()
            f.write(('* 1 FETCH (UID %s BODY[HEADER] {%d}\r\n' % (uid, len(hdr))).encode())
            f.write(hdr)
            f.write((')\r\n%s OK UID FETCH done\r\n' % tag).encode())
        elif up.startswith('LOGOUT'):
            f.write(b'* BYE bye\r\n' + tag.encode() + b' OK LOGOUT done\r\n')
            f.flush()
            return
        elif up.startswith('NOOP'):
            f.write(tag.encode() + b' OK NOOP done\r\n')
        else:
            f.write(tag.encode() + b' BAD unsupported in fixture\r\n')
        f.flush()

def accept_loop():
    while True:
        raw, _ = srv.accept()
        try:
            conn = ctx.wrap_socket(raw, server_side=True)
        except Exception as e:
            log('TLS error: %r' % (e,))
            continue
        threading.Thread(target=handle, args=(conn,), daemon=True).start()

threading.Thread(target=accept_loop, daemon=True).start()
time.sleep(3600)
