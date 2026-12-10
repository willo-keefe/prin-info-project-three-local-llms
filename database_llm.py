import getpass
import paramiko

ILAB_HOST = "ilab.cs.rutgers.edu"   # or a specific machine, e.g. iLab1/iLab2... confirm which you use
REMOTE_SCRIPT = "python3 ~/ilab_script.py"

def connect_ilab():
    username = input("ilab username: ")
    password = getpass.getpass("ilab password: ")   # hidden input, as required
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(ILAB_HOST, username=username, password=password, timeout=15)
    return client

def run_remote_query(client, sql):
    """Send SQL over stdin to the ilab script, return its printed table as a string."""
    stdin, stdout, stderr = client.exec_command(REMOTE_SCRIPT)
    stdin.write(sql)
    stdin.channel.shutdown_write()   # signals EOF so sys.stdin.read() returns
    out = stdout.read().decode()
    err = stderr.read().decode()
    return out if out.strip() else err